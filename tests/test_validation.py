from decimal import Decimal

from app.schemas.invoice import InvoiceDocument
from app.services.validation import InvoiceValidator, ValidationPolicy


def valid_invoice() -> InvoiceDocument:
    return InvoiceDocument.model_validate(
        {
            "supplier": {"name": "Supplier"},
            "invoice": {
                "number": "INV-1",
                "date": "2026-08-03",
                "currency": "EUR",
            },
            "amounts": {
                "subtotal_ht": 100,
                "vat_amount": 20,
                "total_ttc": 120,
                "tax_rate": 20,
            },
            "line_items": [
                {
                    "description": "Consulting",
                    "quantity": 2,
                    "unit_price": 50,
                    "total_ht": 100,
                    "tax_rate": 20,
                }
            ],
        }
    )


def test_valid_financials_are_ready_but_not_exportable_without_review() -> None:
    result = InvoiceValidator().validate(valid_invoice())

    assert result.validation.is_valid is True
    assert result.validation.erp_export_allowed is False
    assert result.validation.checks.subtotal_plus_vat_matches_total is True
    assert result.validation.checks.line_items_sum_matches_total is True
    assert result.validation.checks.human_review_approved is False


def test_human_approval_and_valid_result_enable_export() -> None:
    result = InvoiceValidator().validate(valid_invoice(), human_approved=True)

    assert result.validation.is_valid is True
    assert result.validation.erp_export_allowed is True


def test_missing_required_fields_are_errors() -> None:
    result = InvoiceValidator().validate(InvoiceDocument())

    assert result.validation.is_valid is False
    assert result.validation.checks.required_fields_present is False
    assert "supplier.name" in result.validation.errors[0]


def test_invoice_total_mismatch_blocks_export_even_if_approved() -> None:
    invoice = valid_invoice()
    invoice.amounts.total_ttc = 150

    result = InvoiceValidator().validate(invoice, human_approved=True)

    assert result.validation.checks.subtotal_plus_vat_matches_total is False
    assert result.validation.is_valid is False
    assert result.validation.erp_export_allowed is False


def test_line_arithmetic_and_sum_are_validated() -> None:
    invoice = valid_invoice()
    invoice.line_items[0].total_ht = 90

    result = InvoiceValidator().validate(invoice)

    assert result.validation.checks.line_items_valid is False
    assert result.validation.checks.line_items_sum_matches_total is False


def test_rounding_tolerance_is_configurable() -> None:
    invoice = valid_invoice()
    invoice.amounts.total_ttc = 120.03

    strict = InvoiceValidator(ValidationPolicy(Decimal("0.02"))).validate(invoice)
    relaxed = InvoiceValidator(ValidationPolicy(Decimal("0.05"))).validate(invoice)

    assert strict.validation.is_valid is False
    assert relaxed.validation.is_valid is True


def test_invalid_tax_rate_is_an_error() -> None:
    invoice = valid_invoice()
    invoice.line_items[0].tax_rate = 120

    result = InvoiceValidator().validate(invoice)

    assert result.validation.checks.tax_rates_valid is False
    assert result.validation.is_valid is False
