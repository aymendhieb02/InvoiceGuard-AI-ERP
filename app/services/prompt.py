import json

from app.schemas.invoice import InvoiceDocument


def build_invoice_extraction_prompt() -> str:
    schema = InvoiceDocument.model_json_schema()
    return (
        "Read the invoice directly from the supplied image or rendered PDF page. "
        "Return exactly one JSON object and no explanation or markdown. "
        "Use null when a value is missing, illegible, or uncertain; never guess. "
        "Preserve text in its source language (English, French, or Arabic). "
        "Use JSON numbers without currency symbols for numeric values. "
        "Invoice layouts and table column names vary. Map recognized labels into "
        "the canonical fields regardless of their English, French, Arabic, or "
        "vendor-specific wording. Preserve useful unmapped labels and values in "
        "the nearest additional_fields object, including unusual line-item columns. "
        "Dates should be YYYY-MM-DD only when unambiguous; otherwise preserve the "
        "visible date string. Every extracted line item must have status "
        "'needs_review'. The validation and metadata sections are backend-owned; "
        "leave their values at the schema defaults. Follow this JSON Schema: "
        + json.dumps(schema, ensure_ascii=False, separators=(",", ":"))
    )
