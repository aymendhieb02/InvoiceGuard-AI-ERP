from app.core.config import Settings
from app.services.clients import (
    MockVisionLLMClient,
    OpenAICompatibleVisionClient,
    VisionLLMClient,
)
from app.services.extraction import ExtractionService
from app.services.rendering import DocumentRenderer


def build_vision_client(
    settings: Settings, *, provider: str | None = None
) -> VisionLLMClient:
    selected = (provider or settings.vision_provider).strip().lower()
    if selected == "mock":
        return MockVisionLLMClient()
    if selected == "openai_compatible":
        return OpenAICompatibleVisionClient(
            base_url=settings.vision_base_url,
            model=settings.vision_model,
            api_key=(
                settings.vision_api_key.get_secret_value()
                if settings.vision_api_key
                else None
            ),
            timeout_seconds=settings.vision_timeout_seconds,
            max_tokens=settings.vision_max_tokens,
        )
    raise ValueError(
        f"Unsupported VISION_PROVIDER '{selected}'. Use mock or openai_compatible."
    )


def build_extraction_service(
    settings: Settings, *, provider: str | None = None
) -> ExtractionService:
    return ExtractionService(
        build_vision_client(settings, provider=provider),
        renderer=DocumentRenderer(
            max_pdf_pages=settings.max_pdf_pages,
            pdf_render_scale=settings.pdf_render_scale,
        ),
    )
