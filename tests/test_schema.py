import pytest
from pydantic import ValidationError

from app.schemas.invoice import InvoiceDocument


def test_invoice_schema_has_safe_defaults() -> None:
    document = InvoiceDocument()

    assert document.document_type == "invoice"
    assert document.supplier.name is None
    assert document.line_items == []
    assert document.validation.is_valid is False
    assert document.validation.erp_export_allowed is False


def test_invoice_schema_rejects_unknown_fields() -> None:
    with pytest.raises(ValidationError):
        InvoiceDocument.model_validate({"unexpected": "hallucinated"})


def test_confidence_must_be_normalized() -> None:
    with pytest.raises(ValidationError):
        InvoiceDocument.model_validate({"metadata": {"confidence": 1.2}})

