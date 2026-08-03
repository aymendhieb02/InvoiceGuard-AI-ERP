from datetime import datetime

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

