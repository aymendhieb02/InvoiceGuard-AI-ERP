import base64
from abc import ABC, abstractmethod
from typing import Any

import httpx

from app.services.rendering import VisionInput


class VisionLLMError(RuntimeError):
    pass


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
    async def extract(self, *, images: list[VisionInput], prompt: str) -> str:
        """Return the model response as untrusted text."""


class OpenAICompatibleVisionClient(VisionLLMClient):
    """Vision adapter for OpenAI-compatible APIs, including vLLM Qwen servers."""

    def __init__(
        self,
        *,
        base_url: str,
        model: str,
        api_key: str | None = None,
        timeout_seconds: float = 120,
        max_tokens: int = 4096,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self.base_url = base_url.rstrip("/")
        self._model = model
        self.api_key = api_key
        self.timeout_seconds = timeout_seconds
        self.max_tokens = max_tokens
        self.transport = transport

    @property
    def model_name(self) -> str:
        return self._model

    @property
    def provider_name(self) -> str:
        return "openai_compatible"

    async def extract(self, *, images: list[VisionInput], prompt: str) -> str:
        if not images:
            raise VisionLLMError("At least one rendered document image is required.")
        content: list[dict[str, Any]] = [{"type": "text", "text": prompt}]
        for image in images:
            encoded = base64.b64encode(image.data).decode("ascii")
            content.append(
                {
                    "type": "image_url",
                    "image_url": {
                        "url": f"data:{image.media_type};base64,{encoded}",
                    },
                }
            )
        headers = {"Content-Type": "application/json"}
        if self.api_key:
            headers["Authorization"] = f"Bearer {self.api_key}"
        payload = {
            "model": self.model_name,
            "messages": [{"role": "user", "content": content}],
            "temperature": 0,
            "max_tokens": self.max_tokens,
        }
        try:
            async with httpx.AsyncClient(
                timeout=self.timeout_seconds, transport=self.transport
            ) as client:
                response = await client.post(
                    f"{self.base_url}/chat/completions",
                    headers=headers,
                    json=payload,
                )
                response.raise_for_status()
                body = response.json()
            result = body["choices"][0]["message"]["content"]
            if not isinstance(result, str) or not result.strip():
                raise VisionLLMError("Vision provider returned no textual result.")
            return result
        except VisionLLMError:
            raise
        except (httpx.HTTPError, KeyError, IndexError, TypeError, ValueError) as exc:
            raise VisionLLMError("Vision provider request failed or returned an invalid response.") from exc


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

    async def extract(self, *, images: list[VisionInput], prompt: str) -> str:
        if not images or any(not image.data for image in images):
            raise ValueError("Cannot extract an empty document.")
        if not prompt:
            raise ValueError("Extraction prompt is required.")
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
