from abc import ABC, abstractmethod


class VisionLLMClient(ABC):
    """Provider-independent interface for a vision-language model."""

    @property
    @abstractmethod
    def model_name(self) -> str:
        """Return the provider's model identifier."""

    @property
    @abstractmethod
    def provider_name(self) -> str:
        """Return the provider name."""

    @abstractmethod
    async def extract(
        self,
        *,
        file_bytes: bytes,
        media_type: str,
        prompt: str,
    ) -> str:
        """Return the model response as untrusted text."""


class MockVisionLLMClient(VisionLLMClient):
    """Deterministic client used for local development and tests."""

    def __init__(self, response: str | None = None) -> None:
        self._response = response or self._default_response()

    @property
    def model_name(self) -> str:
        return "deterministic-invoice-mock-v1"

    @property
    def provider_name(self) -> str:
        return "mock"

    async def extract(
        self,
        *,
        file_bytes: bytes,
        media_type: str,
        prompt: str,
    ) -> str:
        if not file_bytes:
            raise ValueError("Cannot extract an empty file.")
        if not media_type or not prompt:
            raise ValueError("Media type and extraction prompt are required.")
        return self._response

    @staticmethod
    def _default_response() -> str:
        return """```json
{
  "document_type": "invoice",
  "supplier": {"name": "Mock Supplier"},
  "customer": {},
  "invoice": {"number": "MOCK-001", "currency": "EUR"},
  "amounts": {"subtotal_ht": 100.0, "vat_amount": 20.0, "total_ttc": 120.0},
  "line_items": [
    {"description": "Mock service", "quantity": 1, "unit_price": 100.0, "total_ht": 100.0}
  ],
  "validation": {"is_valid": true, "erp_export_allowed": true},
  "metadata": {"model_name": "untrusted-model", "confidence": 0.99}
}
```"""

