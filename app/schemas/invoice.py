from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

FlexibleValue = str | int | float | bool | None


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Supplier(StrictModel):
    name: str | None = None
    tax_id: str | None = None
    address: str | None = None
    email: str | None = None
    phone: str | None = None
    bank_iban: str | None = None
    bank_rib: str | None = None
    bank_swift: str | None = None
    website: str | None = None
    additional_fields: dict[str, FlexibleValue] = Field(default_factory=dict)


class Customer(StrictModel):
    name: str | None = None
    tax_id: str | None = None
    address: str | None = None
    email: str | None = None
    phone: str | None = None
    additional_fields: dict[str, FlexibleValue] = Field(default_factory=dict)


class InvoiceDetails(StrictModel):
    number: str | None = None
    date: str | None = None
    due_date: str | None = None
    currency: str | None = None
    purchase_order_number: str | None = None
    payment_terms: str | None = None
    additional_fields: dict[str, FlexibleValue] = Field(default_factory=dict)


class Amounts(StrictModel):
    subtotal_ht: float | None = None
    discount: float | None = None
    shipping: float | None = None
    stamp_tax: float | None = None
    vat_amount: float | None = None
    total_ttc: float | None = None
    net_payable: float | None = None
    tax_rate: float | None = None
    additional_fields: dict[str, FlexibleValue] = Field(default_factory=dict)


class LineItem(StrictModel):
    description: str | None = None
    reference: str | None = None
    quantity: float | None = None
    unit: str | None = None
    unit_price: float | None = None
    discount: float | None = None
    tax_rate: float | None = None
    total_ht: float | None = None
    total_ttc: float | None = None
    status: Literal["needs_review", "approved", "rejected"] = "needs_review"
    additional_fields: dict[str, FlexibleValue] = Field(default_factory=dict)


class ValidationChecks(StrictModel):
    subtotal_plus_vat_matches_total: bool | None = None
    line_items_sum_matches_total: bool | None = None
    required_fields_present: bool | None = None
    tax_rates_valid: bool | None = None
    line_items_valid: bool | None = None
    human_review_approved: bool = False


class ValidationResult(StrictModel):
    is_valid: bool = False
    erp_export_allowed: bool = False
    errors: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    checks: ValidationChecks = Field(default_factory=ValidationChecks)


class Metadata(StrictModel):
    model_name: str | None = None
    model_provider: str | None = None
    source_file: str | None = None
    processed_at: str | None = None
    confidence: float | None = Field(default=None, ge=0, le=1)


class InvoiceDocument(StrictModel):
    document_type: Literal["invoice"] = "invoice"
    supplier: Supplier = Field(default_factory=Supplier)
    customer: Customer = Field(default_factory=Customer)
    invoice: InvoiceDetails = Field(default_factory=InvoiceDetails)
    amounts: Amounts = Field(default_factory=Amounts)
    line_items: list[LineItem] = Field(default_factory=list)
    validation: ValidationResult = Field(default_factory=ValidationResult)
    metadata: Metadata = Field(default_factory=Metadata)
    additional_fields: dict[str, FlexibleValue] = Field(default_factory=dict)
