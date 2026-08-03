import json
import re
from copy import deepcopy
from typing import Any

from pydantic import ValidationError

from app.schemas.invoice import (
    Amounts,
    Customer,
    InvoiceDetails,
    InvoiceDocument,
    LineItem,
    Metadata,
    Supplier,
    ValidationResult,
)


class LLMResponseError(ValueError):
    """Raised when untrusted model output cannot become a strict invoice document."""


_FENCED_JSON = re.compile(
    r"^\s*```(?:json)?\s*(?P<body>.*?)\s*```\s*$",
    flags=re.IGNORECASE | re.DOTALL,
)


def clean_json_response(response: str) -> str:
    cleaned = response.lstrip("\ufeff").strip()
    if not cleaned:
        raise LLMResponseError("The model returned an empty response.")

    fenced = _FENCED_JSON.fullmatch(cleaned)
    if fenced:
        cleaned = fenced.group("body").strip()

    return cleaned


def parse_invoice_response(
    response: str,
    *,
    source_file: str,
    model_name: str,
    model_provider: str,
    processed_at: str,
) -> InvoiceDocument:
    cleaned = clean_json_response(response)
    try:
        payload: Any = json.loads(cleaned)
    except json.JSONDecodeError as exc:
        raise LLMResponseError(
            f"Model response is not valid JSON: {exc.msg} at position {exc.pos}."
        ) from exc

    if not isinstance(payload, dict):
        raise LLMResponseError("The model response must be one JSON object.")

    safe_payload = deepcopy(payload)
    _capture_flexible_fields(safe_payload)
    safe_payload["validation"] = ValidationResult().model_dump()
    safe_payload["metadata"] = Metadata(
        model_name=model_name,
        model_provider=model_provider,
        source_file=source_file,
        processed_at=processed_at,
        confidence=None,
    ).model_dump()

    line_items = safe_payload.get("line_items")
    if isinstance(line_items, list):
        for item in line_items:
            if isinstance(item, dict):
                item["status"] = "needs_review"

    try:
        return InvoiceDocument.model_validate(safe_payload)
    except ValidationError as exc:
        raise LLMResponseError(
            "Model JSON does not match the strict invoice schema."
        ) from exc


def _capture_flexible_fields(payload: dict[str, Any]) -> None:
    """Move invoice-specific scalar labels into explicit reviewable containers."""
    _move_unknown_scalars(payload, InvoiceDocument)
    sections = (
        ("supplier", Supplier),
        ("customer", Customer),
        ("invoice", InvoiceDetails),
        ("amounts", Amounts),
    )
    for key, model in sections:
        section = payload.get(key)
        if isinstance(section, dict):
            _move_unknown_scalars(section, model)

    items = payload.get("line_items")
    if isinstance(items, list):
        for item in items:
            if isinstance(item, dict):
                _move_unknown_scalars(item, LineItem)


def _move_unknown_scalars(payload: dict[str, Any], model: type[Any]) -> None:
    known = set(model.model_fields)
    additional = payload.get("additional_fields")
    if additional is None:
        additional = {}
        payload["additional_fields"] = additional
    if not isinstance(additional, dict):
        return

    for key in list(payload):
        if key in known:
            continue
        value = payload[key]
        if value is None or isinstance(value, (str, int, float, bool)):
            additional[key] = payload.pop(key)
