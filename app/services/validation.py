from dataclasses import dataclass
from decimal import Decimal

from app.schemas.invoice import InvoiceDocument, ValidationChecks, ValidationResult


def _decimal(value: float | int) -> Decimal:
    return Decimal(str(value))


def _present(value: object) -> bool:
    return value is not None and (not isinstance(value, str) or bool(value.strip()))


@dataclass(frozen=True)
class ValidationPolicy:
    tolerance: Decimal = Decimal("0.02")

    def __post_init__(self) -> None:
        if self.tolerance < 0:
            raise ValueError("Financial tolerance cannot be negative.")


class InvoiceValidator:
    """Deterministic backend validation; it never alters extracted invoice data."""

    def __init__(self, policy: ValidationPolicy | None = None) -> None:
        self.policy = policy or ValidationPolicy()

    def validate(
        self, document: InvoiceDocument, *, human_approved: bool = False
    ) -> InvoiceDocument:
        result = document.model_copy(deep=True)
        errors: list[str] = []
        warnings: list[str] = []

        required_ok = self._validate_required(result, errors)
        total_ok = self._validate_invoice_total(result, errors, warnings)
        line_sum_ok, line_items_ok = self._validate_line_items(
            result, errors, warnings
        )
        tax_ok = self._validate_tax_rates(result, errors, warnings)

        is_valid = not errors
        result.validation = ValidationResult(
            is_valid=is_valid,
            erp_export_allowed=is_valid and human_approved,
            errors=errors,
            warnings=warnings,
            checks=ValidationChecks(
                subtotal_plus_vat_matches_total=total_ok,
                line_items_sum_matches_total=line_sum_ok,
                required_fields_present=required_ok,
                tax_rates_valid=tax_ok,
                line_items_valid=line_items_ok,
                human_review_approved=human_approved,
            ),
        )
        return result

    @staticmethod
    def _validate_required(document: InvoiceDocument, errors: list[str]) -> bool:
        required = {
            "supplier.name": document.supplier.name,
            "invoice.number": document.invoice.number,
            "invoice.date": document.invoice.date,
            "invoice.currency": document.invoice.currency,
            "amounts.total_ttc": document.amounts.total_ttc,
        }
        missing = [name for name, value in required.items() if not _present(value)]
        if missing:
            errors.append("Missing required fields: " + ", ".join(missing) + ".")
        return not missing

    def _validate_invoice_total(
        self,
        document: InvoiceDocument,
        errors: list[str],
        warnings: list[str],
    ) -> bool | None:
        amounts = document.amounts
        required = (amounts.subtotal_ht, amounts.vat_amount, amounts.total_ttc)
        if any(value is None for value in required):
            warnings.append(
                "Invoice total reconciliation was skipped because subtotal, VAT, or total is missing."
            )
            return None

        expected = (
            _decimal(amounts.subtotal_ht)
            - _decimal(amounts.discount or 0)
            + _decimal(amounts.shipping or 0)
            + _decimal(amounts.stamp_tax or 0)
            + _decimal(amounts.vat_amount)
        )
        actual = _decimal(amounts.total_ttc)
        if abs(expected - actual) > self.policy.tolerance:
            errors.append(
                f"Invoice total mismatch: calculated {expected} but total_ttc is {actual}."
            )
            return False
        return True

    def _validate_line_items(
        self,
        document: InvoiceDocument,
        errors: list[str],
        warnings: list[str],
    ) -> tuple[bool | None, bool | None]:
        if not document.line_items:
            warnings.append("No line items were extracted.")
            return None, None

        items_ok = True
        for index, item in enumerate(document.line_items, start=1):
            if not _present(item.description):
                errors.append(f"Line item {index} is missing a description.")
                items_ok = False
            if item.quantity is not None and item.quantity <= 0:
                errors.append(f"Line item {index} quantity must be greater than zero.")
                items_ok = False
            arithmetic = (item.quantity, item.unit_price, item.total_ht)
            if all(value is not None for value in arithmetic):
                expected = (
                    _decimal(item.quantity)
                    * _decimal(item.unit_price)
                    - _decimal(item.discount or 0)
                )
                if abs(expected - _decimal(item.total_ht)) > self.policy.tolerance:
                    errors.append(f"Line item {index} total_ht does not match quantity × unit price minus discount.")
                    items_ok = False

        subtotal = document.amounts.subtotal_ht
        if subtotal is None or any(item.total_ht is None for item in document.line_items):
            warnings.append(
                "Line-item sum reconciliation was skipped because one or more totals are missing."
            )
            return None, items_ok

        line_sum = sum((_decimal(item.total_ht) for item in document.line_items), Decimal(0))
        actual = _decimal(subtotal)
        if abs(line_sum - actual) > self.policy.tolerance:
            errors.append(
                f"Line-item total mismatch: lines sum to {line_sum} but subtotal_ht is {actual}."
            )
            return False, items_ok
        return True, items_ok

    def _validate_tax_rates(
        self,
        document: InvoiceDocument,
        errors: list[str],
        warnings: list[str],
    ) -> bool | None:
        rates = [("invoice", document.amounts.tax_rate)] + [
            (f"line item {index}", item.tax_rate)
            for index, item in enumerate(document.line_items, start=1)
        ]
        supplied = [(label, rate) for label, rate in rates if rate is not None]
        if not supplied:
            warnings.append("No tax rate was extracted; tax-rate validation was skipped.")
            return None

        invalid = [label for label, rate in supplied if rate < 0 or rate > 100]
        if invalid:
            errors.append("Tax rate must be between 0 and 100 for: " + ", ".join(invalid) + ".")
            return False

        amounts = document.amounts
        if (
            amounts.tax_rate is not None
            and amounts.subtotal_ht is not None
            and amounts.vat_amount is not None
        ):
            taxable_base = _decimal(amounts.subtotal_ht) - _decimal(amounts.discount or 0)
            expected_vat = taxable_base * _decimal(amounts.tax_rate) / Decimal(100)
            if abs(expected_vat - _decimal(amounts.vat_amount)) > self.policy.tolerance:
                errors.append(
                    f"VAT mismatch: tax rate implies {expected_vat} but vat_amount is {_decimal(amounts.vat_amount)}."
                )
                return False
        return True
