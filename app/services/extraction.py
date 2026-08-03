from datetime import datetime, timezone

from app.schemas.invoice import InvoiceDocument
from app.services.clients import VisionLLMClient
from app.services.parser import parse_invoice_response
from app.services.prompt import build_invoice_extraction_prompt


class ExtractionService:
    def __init__(self, client: VisionLLMClient) -> None:
        self._client = client

    async def extract(
        self,
        *,
        file_bytes: bytes,
        media_type: str,
        source_file: str,
    ) -> InvoiceDocument:
        prompt = build_invoice_extraction_prompt()
        response = await self._client.extract(
            file_bytes=file_bytes,
            media_type=media_type,
            prompt=prompt,
        )
        return parse_invoice_response(
            response,
            source_file=source_file,
            model_name=self._client.model_name,
            model_provider=self._client.provider_name,
            processed_at=datetime.now(timezone.utc).isoformat(),
        )
