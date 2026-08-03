import json

import pytest

from app.services.clients import MockVisionLLMClient
from app.services.extraction import ExtractionService
from app.services.parser import LLMResponseError, clean_json_response, parse_invoice_response
from app.services.prompt import build_invoice_extraction_prompt


def test_prompt_requires_nulls_and_strict_json() -> None:
    prompt = build_invoice_extraction_prompt()

    assert "Return exactly one JSON object" in prompt
    assert "Use null" in prompt
    assert '"bank_iban"' in prompt


def test_cleaner_removes_one_json_fence() -> None:
    assert clean_json_response("```json\n{\"document_type\": \"invoice\"}\n```") == (
        '{"document_type": "invoice"}'
    )


def test_parser_rejects_commentary_around_json() -> None:
    with pytest.raises(LLMResponseError):
        parse_invoice_response(
            'Here is the result: {"document_type": "invoice"}',
            source_file="invoice.png",
            model_name="test",
            model_provider="test",
            processed_at="2026-01-01T00:00:00+00:00",
        )


def test_parser_preserves_invoice_specific_scalar_fields() -> None:
    result = parse_invoice_response(
        '{"document_type":"invoice","supplier":{"matricule_fiscal":"123"},'
        '"line_items":[{"description":"Item","pack_size":"12x1L"}]}',
        source_file="invoice.png",
        model_name="test",
        model_provider="test",
        processed_at="2026-01-01T00:00:00+00:00",
    )

    assert result.supplier.additional_fields == {"matricule_fiscal": "123"}
    assert result.line_items[0].additional_fields == {"pack_size": "12x1L"}


@pytest.mark.anyio
async def test_mock_extraction_is_deterministic_and_safe() -> None:
    unsafe_response = json.dumps(
        {
            "document_type": "invoice",
            "supplier": {"name": "Supplier A"},
            "line_items": [{"description": "Service", "status": "approved"}],
            "validation": {"is_valid": True, "erp_export_allowed": True},
            "metadata": {"model_name": "spoofed", "confidence": 1},
        }
    )
    service = ExtractionService(MockVisionLLMClient(unsafe_response))

    result = await service.extract(
        file_bytes=b"image",
        media_type="image/png",
        source_file="invoice.png",
    )

    assert result.supplier.name == "Supplier A"
    assert result.line_items[0].status == "needs_review"
    assert result.validation.is_valid is False
    assert result.validation.erp_export_allowed is False
    assert result.metadata.model_provider == "mock"
    assert result.metadata.model_name == "deterministic-invoice-mock-v1"
    assert result.metadata.confidence is None
