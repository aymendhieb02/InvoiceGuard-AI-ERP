import json
import sqlite3
from io import BytesIO
from pathlib import Path

import httpx
import pypdfium2 as pdfium
import pytest

from app.core.config import Settings
from app.repositories.reviews import ReviewRepository
from app.services.clients import OpenAICompatibleVisionClient, VisionLLMError
from app.services.factory import build_vision_client
from app.services.rendering import DocumentRenderError, DocumentRenderer, VisionInput


@pytest.mark.anyio
async def test_openai_compatible_adapter_sends_multiple_images() -> None:
    captured = {}

    def handler(request: httpx.Request) -> httpx.Response:
        captured["authorization"] = request.headers.get("Authorization")
        captured["payload"] = json.loads(request.content)
        return httpx.Response(
            200,
            json={"choices": [{"message": {"content": '{"document_type":"invoice"}'}}]},
        )

    client = OpenAICompatibleVisionClient(
        base_url="http://vision.test/v1",
        model="Qwen/Qwen2.5-VL-7B-Instruct",
        api_key="test-key",
        transport=httpx.MockTransport(handler),
    )
    result = await client.extract(
        images=[VisionInput(b"page-1", "image/png"), VisionInput(b"page-2", "image/png")],
        prompt="Extract",
    )

    assert result == '{"document_type":"invoice"}'
    assert captured["authorization"] == "Bearer test-key"
    content = captured["payload"]["messages"][0]["content"]
    assert len([item for item in content if item["type"] == "image_url"]) == 2
    assert captured["payload"]["temperature"] == 0


@pytest.mark.anyio
async def test_openai_compatible_adapter_hides_provider_failure_details() -> None:
    client = OpenAICompatibleVisionClient(
        base_url="http://vision.test/v1",
        model="model",
        transport=httpx.MockTransport(
            lambda request: httpx.Response(500, text="sensitive provider failure")
        ),
    )

    with pytest.raises(VisionLLMError, match="Vision provider request failed"):
        await client.extract(images=[VisionInput(b"image", "image/png")], prompt="Extract")


def test_pdf_renderer_produces_one_png_per_page() -> None:
    document = pdfium.PdfDocument.new()
    document.new_page(200, 300)
    document.new_page(200, 300)
    buffer = BytesIO()
    document.save(buffer)
    document.close()

    pages = DocumentRenderer(max_pdf_pages=2, pdf_render_scale=1).render(
        buffer.getvalue(), "application/pdf"
    )

    assert len(pages) == 2
    assert all(page.media_type == "image/png" for page in pages)
    assert all(page.data.startswith(b"\x89PNG") for page in pages)


def test_pdf_page_limit_is_enforced() -> None:
    document = pdfium.PdfDocument.new()
    document.new_page(100, 100)
    document.new_page(100, 100)
    buffer = BytesIO()
    document.save(buffer)
    document.close()

    with pytest.raises(DocumentRenderError, match="configured limit"):
        DocumentRenderer(max_pdf_pages=1).render(buffer.getvalue(), "application/pdf")


def test_provider_factory_rejects_unknown_provider() -> None:
    with pytest.raises(ValueError, match="Unsupported VISION_PROVIDER"):
        build_vision_client(Settings(vision_provider="unknown"))


def test_repository_applies_versioned_migration(tmp_path: Path) -> None:
    repository = ReviewRepository(tmp_path / "data")

    with sqlite3.connect(repository.db_path) as connection:
        versions = connection.execute(
            "SELECT version FROM schema_migrations"
        ).fetchall()

    assert versions == [("001_create_reviews.sql",)]
