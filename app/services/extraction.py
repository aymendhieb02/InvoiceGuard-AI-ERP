from datetime import datetime, timezone

from app.schemas.invoice import InvoiceDocument
from app.services.clients import VisionLLMClient
from app.services.parser import parse_invoice_response
from app.services.prompt import build_invoice_extraction_prompt
from app.services.rendering import DocumentRenderer


class ExtractionService:
    def __init__(
        self, client: VisionLLMClient, renderer: DocumentRenderer | None = None
    ) -> None:
        self._client = client
        self._renderer = renderer or DocumentRenderer()

    async def extract(
        self,
        *,
        file_bytes: bytes,
        media_type: str,
        source_file: str,
    ) -> InvoiceDocument:
        prompt = build_invoice_extraction_prompt()
        images = self._renderer.render(file_bytes, media_type)
        response = await self._client.extract(
            images=images,
            prompt=prompt,
        )
        return parse_invoice_response(
            response,
            source_file=source_file,
            model_name=self._client.model_name,
            model_provider=self._client.provider_name,
            processed_at=datetime.now(timezone.utc).isoformat(),
        )
