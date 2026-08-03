from datetime import datetime

from pydantic import Field

from app.schemas.invoice import InvoiceDocument, StrictModel


class ReviewRecord(StrictModel):
    id: str
    filename: str
    content_type: str
    revision: int
    approved: bool
    created_at: datetime
    updated_at: datetime
    document: InvoiceDocument


class ReviewUpdate(StrictModel):
    expected_revision: int = Field(ge=1)
    document: InvoiceDocument
