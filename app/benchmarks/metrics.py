import re
from dataclasses import dataclass, field
from decimal import Decimal
from typing import Any

from app.schemas.invoice import InvoiceDocument


@dataclass
class FieldMetrics:
    correct: int = 0
    total: int = 0
    missing: int = 0
    spurious: int = 0
    results: dict[str, list[bool]] = field(default_factory=dict)

    @property
    def accuracy(self) -> float | None:
        return round(self.correct / self.total, 6) if self.total else None

    def to_dict(self) -> dict[str, Any]:
        per_field = {
            path: {
                "correct": sum(outcomes),
                "total": len(outcomes),
                "accuracy": round(sum(outcomes) / len(outcomes), 6),
            }
            for path, outcomes in sorted(self.results.items())
            if outcomes
        }
        return {
            "correct": self.correct,
            "total": self.total,
            "missing": self.missing,
            "spurious": self.spurious,
            "accuracy": self.accuracy,
            "per_field": per_field,
        }


def evaluate_documents(
    prediction: InvoiceDocument,
    label: InvoiceDocument,
    *,
    numeric_tolerance: Decimal = Decimal("0.02"),
) -> dict[str, Any]:
    predicted_payload = prediction.model_dump(mode="json")
    label_payload = label.model_dump(mode="json")
    predicted_lines = predicted_payload.pop("line_items")
    label_lines = label_payload.pop("line_items")
    for payload in (predicted_payload, label_payload):
        payload.pop("validation", None)
        payload.pop("metadata", None)

    fields = _compare_flattened(
        _flatten(label_payload),
        _flatten(predicted_payload),
        numeric_tolerance=numeric_tolerance,
    )
    line_fields = FieldMetrics()
    for index, expected_item in enumerate(label_lines):
        predicted_item = predicted_lines[index] if index < len(predicted_lines) else {}
        expected_item = dict(expected_item)
        predicted_item = dict(predicted_item)
        expected_item.pop("status", None)
        predicted_item.pop("status", None)
        item_metrics = _compare_flattened(
            _flatten(expected_item),
            _flatten(predicted_item),
            numeric_tolerance=numeric_tolerance,
        )
        _merge(line_fields, item_metrics)

    if len(predicted_lines) > len(label_lines):
        for extra_item in predicted_lines[len(label_lines):]:
            extra_item = dict(extra_item)
            extra_item.pop("status", None)
            line_fields.spurious += sum(
                value is not None for value in _flatten(extra_item).values()
            )

    line_count_match = len(predicted_lines) == len(label_lines)
    exact_match = (
        fields.correct == fields.total
        and fields.spurious == 0
        and line_fields.correct == line_fields.total
        and line_fields.spurious == 0
        and line_count_match
    )
    return {
        "fields": fields.to_dict(),
        "line_items": {
            **line_fields.to_dict(),
            "expected_count": len(label_lines),
            "predicted_count": len(predicted_lines),
            "count_match": line_count_match,
        },
        "exact_match": exact_match,
    }


def aggregate_sample_metrics(samples: list[dict[str, Any]]) -> dict[str, Any]:
    fields = FieldMetrics()
    lines = FieldMetrics()
    exact = 0
    successful = 0
    valid = 0
    errors = 0
    warnings = 0
    for sample in samples:
        if sample.get("status") != "completed":
            continue
        successful += 1
        metrics = sample["metrics"]
        _merge_from_dict(fields, metrics["fields"])
        _merge_from_dict(lines, metrics["line_items"])
        exact += int(metrics["exact_match"])
        validation = sample["validation"]
        valid += int(validation["is_valid"])
        errors += validation["error_count"]
        warnings += validation["warning_count"]
    return {
        "sample_count": len(samples),
        "completed_count": successful,
        "failed_count": len(samples) - successful,
        "exact_match_count": exact,
        "document_exact_match_rate": round(exact / successful, 6) if successful else None,
        "fields": fields.to_dict(),
        "line_items": lines.to_dict(),
        "validation": {
            "valid_document_count": valid,
            "valid_document_rate": round(valid / successful, 6) if successful else None,
            "error_count": errors,
            "warning_count": warnings,
        },
    }


def _compare_flattened(
    expected: dict[str, Any],
    predicted: dict[str, Any],
    *,
    numeric_tolerance: Decimal,
) -> FieldMetrics:
    result = FieldMetrics(total=len(expected))
    for path, expected_value in expected.items():
        predicted_value = predicted.get(path)
        correct = _equal(expected_value, predicted_value, numeric_tolerance)
        result.results.setdefault(path, []).append(correct)
        if correct:
            result.correct += 1
        elif expected_value is not None and predicted_value is None:
            result.missing += 1
        elif expected_value is None and predicted_value is not None:
            result.spurious += 1
    for path, value in predicted.items():
        if path not in expected and value is not None:
            result.spurious += 1
    return result


def _flatten(value: Any, prefix: str = "") -> dict[str, Any]:
    if not isinstance(value, dict):
        return {prefix: value}
    result: dict[str, Any] = {}
    for key, child in value.items():
        path = f"{prefix}.{key}" if prefix else key
        if isinstance(child, dict):
            result.update(_flatten(child, path))
        else:
            result[path] = child
    return result


def _equal(expected: Any, predicted: Any, tolerance: Decimal) -> bool:
    if expected is None or predicted is None:
        return expected is predicted
    if isinstance(expected, (int, float)) and not isinstance(expected, bool):
        if not isinstance(predicted, (int, float)) or isinstance(predicted, bool):
            return False
        return abs(Decimal(str(expected)) - Decimal(str(predicted))) <= tolerance
    if isinstance(expected, str) and isinstance(predicted, str):
        normalize = lambda text: re.sub(r"\s+", " ", text.strip()).casefold()
        return normalize(expected) == normalize(predicted)
    return expected == predicted


def _merge(target: FieldMetrics, source: FieldMetrics) -> None:
    target.correct += source.correct
    target.total += source.total
    target.missing += source.missing
    target.spurious += source.spurious
    for path, outcomes in source.results.items():
        target.results.setdefault(path, []).extend(outcomes)


def _merge_from_dict(target: FieldMetrics, source: dict[str, Any]) -> None:
    target.correct += source["correct"]
    target.total += source["total"]
    target.missing += source["missing"]
    target.spurious += source["spurious"]
    for path, values in source.get("per_field", {}).items():
        target.results.setdefault(path, []).extend(
            [True] * values["correct"]
            + [False] * (values["total"] - values["correct"])
        )
