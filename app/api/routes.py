from pathlib import Path
from decimal import Decimal

from fastapi import APIRouter, File, HTTPException, Response, UploadFile, status
from fastapi.responses import FileResponse
from pydantic import BaseModel

from app.core.config import get_settings
from app.repositories.reviews import (
    ReviewConflictError,
    ReviewNotFoundError,
    ReviewRepository,
)
from app.schemas.invoice import InvoiceDocument
from app.schemas.review import ReviewRecord, ReviewUpdate
from app.services.clients import MockVisionLLMClient, VisionLLMError
from app.services.extraction import ExtractionService
from app.services.factory import build_extraction_service
from app.services.parser import LLMResponseError
from app.services.rendering import DocumentRenderError
from app.services.validation import InvoiceValidator, ValidationPolicy

router = APIRouter()
ALLOWED_EXTENSIONS = {".pdf", ".png", ".jpg", ".jpeg", ".webp"}
_review_repository: ReviewRepository | None = None


class HealthResponse(BaseModel):
    status: str
    app: str
    environment: str
    vision_provider: str


class UploadPlaceholderResponse(BaseModel):
    status: str
    filename: str
    content_type: str | None
    size_bytes: int
    message: str


@router.get("/health", response_model=HealthResponse)
async def health() -> HealthResponse:
    settings = get_settings()
    return HealthResponse(
        status="ok",
        app=settings.app_name,
        environment=settings.app_env,
        vision_provider=settings.vision_provider,
    )


@router.post(
    "/invoices/upload",
    response_model=UploadPlaceholderResponse,
    status_code=status.HTTP_202_ACCEPTED,
)
async def upload_invoice(file: UploadFile = File(...)) -> UploadPlaceholderResponse:
    filename, content = await _read_invoice_upload(file)

    return UploadPlaceholderResponse(
        status="accepted",
        filename=filename,
        content_type=file.content_type,
        size_bytes=len(content),
        message="Phase 1 placeholder: file validated but not stored or extracted.",
    )


@router.post("/invoices/extract/mock", response_model=InvoiceDocument)
async def extract_invoice_with_mock(file: UploadFile = File(...)) -> InvoiceDocument:
    filename, content = await _read_invoice_upload(file)
    service = ExtractionService(MockVisionLLMClient())
    try:
        return await service.extract(
            file_bytes=content,
            media_type=file.content_type or "application/octet-stream",
            source_file=filename,
        )
    except LLMResponseError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@router.post("/invoices/extract", response_model=InvoiceDocument)
async def extract_invoice(file: UploadFile = File(...)) -> InvoiceDocument:
    filename, content = await _read_invoice_upload(file)
    try:
        return await build_extraction_service(get_settings()).extract(
            file_bytes=content,
            media_type=file.content_type or "application/octet-stream",
            source_file=filename,
        )
    except (LLMResponseError, DocumentRenderError) as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except VisionLLMError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


@router.post("/invoices/validate", response_model=InvoiceDocument)
async def validate_invoice(document: InvoiceDocument) -> InvoiceDocument:
    settings = get_settings()
    validator = InvoiceValidator(
        ValidationPolicy(tolerance=Decimal(str(settings.financial_tolerance)))
    )
    # Phase 3 has no review workflow, so API validation can never approve export.
    return validator.validate(document, human_approved=False)


@router.post(
    "/reviews",
    response_model=ReviewRecord,
    status_code=status.HTTP_201_CREATED,
)
async def create_review(file: UploadFile = File(...)) -> ReviewRecord:
    filename, content = await _read_invoice_upload(file)
    media_type = file.content_type or "application/octet-stream"
    service = build_extraction_service(get_settings())
    try:
        document = await service.extract(
            file_bytes=content,
            media_type=media_type,
            source_file=filename,
        )
        return _reviews().create(
            filename=filename,
            content_type=media_type,
            source_bytes=content,
            document=document,
        )
    except (LLMResponseError, DocumentRenderError) as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except VisionLLMError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


@router.get("/reviews/{review_id}", response_model=ReviewRecord)
async def get_review(review_id: str) -> ReviewRecord:
    try:
        return _reviews().get(review_id)
    except ReviewNotFoundError as exc:
        raise HTTPException(status_code=404, detail="Review not found.") from exc


@router.get("/reviews/{review_id}/source", response_class=FileResponse)
async def get_review_source(review_id: str) -> FileResponse:
    try:
        path, content_type, filename = _reviews().source(review_id)
        return FileResponse(
            path,
            media_type=content_type,
            filename=filename,
            content_disposition_type="inline",
        )
    except ReviewNotFoundError as exc:
        raise HTTPException(status_code=404, detail="Review source not found.") from exc


@router.put("/reviews/{review_id}", response_model=ReviewRecord)
async def save_review(review_id: str, update: ReviewUpdate) -> ReviewRecord:
    validated = _validator().validate(update.document, human_approved=False)
    try:
        return _reviews().save(
            review_id, validated, expected_revision=update.expected_revision
        )
    except ReviewNotFoundError as exc:
        raise HTTPException(status_code=404, detail="Review not found.") from exc
    except ReviewConflictError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc


@router.post("/reviews/{review_id}/approve", response_model=ReviewRecord)
async def approve_review(review_id: str) -> ReviewRecord:
    try:
        current = _reviews().get(review_id)
        validated = _validator().validate(current.document, human_approved=True)
        if not validated.validation.is_valid:
            raise HTTPException(
                status_code=409,
                detail={
                    "message": "Validation errors must be corrected before approval.",
                    "errors": validated.validation.errors,
                    "warnings": validated.validation.warnings,
                },
            )
        return _reviews().approve(
            review_id, validated, expected_revision=current.revision
        )
    except ReviewNotFoundError as exc:
        raise HTTPException(status_code=404, detail="Review not found.") from exc
    except ReviewConflictError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc


@router.get("/reviews/{review_id}/export")
async def export_review(review_id: str) -> Response:
    try:
        review = _reviews().get(review_id)
    except ReviewNotFoundError as exc:
        raise HTTPException(status_code=404, detail="Review not found.") from exc
    if not review.approved or not review.document.validation.erp_export_allowed:
        raise HTTPException(
            status_code=409,
            detail="ERP export requires a current, valid human approval.",
        )
    export_name = f"{Path(review.filename).stem}_erp.json"
    return Response(
        content=review.document.model_dump_json(indent=2),
        media_type="application/json",
        headers={"Content-Disposition": f'attachment; filename="{export_name}"'},
    )


def _reviews() -> ReviewRepository:
    global _review_repository
    if _review_repository is None:
        _review_repository = ReviewRepository(get_settings().data_dir)
    return _review_repository


def _validator() -> InvoiceValidator:
    settings = get_settings()
    return InvoiceValidator(
        ValidationPolicy(tolerance=Decimal(str(settings.financial_tolerance)))
    )


async def _read_invoice_upload(file: UploadFile) -> tuple[str, bytes]:
    filename = Path(file.filename or "").name
    extension = Path(filename).suffix.lower()
    if not filename or extension not in ALLOWED_EXTENSIONS:
        raise HTTPException(
            status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
            detail="Supported file types: PDF, PNG, JPG, JPEG, and WEBP.",
        )

    settings = get_settings()
    max_bytes = settings.max_upload_size_mb * 1024 * 1024
    content = await file.read(max_bytes + 1)
    await file.close()

    if not content:
        raise HTTPException(status_code=400, detail="The uploaded file is empty.")
    if len(content) > max_bytes:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail=f"File exceeds the {settings.max_upload_size_mb} MB upload limit.",
        )

    return filename, content
