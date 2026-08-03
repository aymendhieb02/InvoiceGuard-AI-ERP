import json
from decimal import Decimal
from pathlib import Path

import pytest
from pydantic import ValidationError

from app.benchmarks.manifest import BenchmarkManifest, load_manifest, resolve_dataset_file
from app.benchmarks.metrics import evaluate_documents
from app.benchmarks.runner import BenchmarkRunner
from app.schemas.invoice import InvoiceDocument
from app.services.clients import MockVisionLLMClient


def mock_label() -> InvoiceDocument:
    return InvoiceDocument.model_validate(
        {
            "supplier": {"name": "Mock Supplier"},
            "invoice": {"number": "MOCK-001", "currency": "EUR"},
            "amounts": {
                "subtotal_ht": 100,
                "vat_amount": 20,
                "total_ttc": 120,
            },
            "line_items": [
                {
                    "description": "Mock service",
                    "quantity": 1,
                    "unit_price": 100,
                    "total_ht": 100,
                }
            ],
        }
    )


def create_dataset(root: Path) -> Path:
    (root / "sources").mkdir(parents=True)
    (root / "labels").mkdir()
    (root / "sources" / "invoice.png").write_bytes(b"image-data")
    (root / "labels" / "invoice.json").write_text(
        mock_label().model_dump_json(indent=2), encoding="utf-8"
    )
    (root / "manifest.json").write_text(
        json.dumps(
            {
                "name": "test-dataset",
                "samples": [
                    {
                        "id": "invoice-001",
                        "source_file": "sources/invoice.png",
                        "label_file": "labels/invoice.json",
                        "media_type": "image/png",
                    }
                ],
            }
        ),
        encoding="utf-8",
    )
    return root


def test_manifest_requires_unique_safe_sample_ids() -> None:
    with pytest.raises(ValidationError):
        BenchmarkManifest.model_validate(
            {
                "name": "bad",
                "samples": [
                    {"id": "same", "source_file": "a.png", "label_file": "a.json"},
                    {"id": "same", "source_file": "b.png", "label_file": "b.json"},
                ],
            }
        )


def test_dataset_file_cannot_escape_root(tmp_path: Path) -> None:
    dataset = tmp_path / "dataset"
    dataset.mkdir()
    outside = tmp_path / "outside.json"
    outside.write_text("{}", encoding="utf-8")

    with pytest.raises(ValueError):
        resolve_dataset_file(dataset, "../outside.json")


def test_metrics_normalize_text_and_numeric_rounding() -> None:
    label = mock_label()
    prediction = mock_label()
    prediction.supplier.name = "  MOCK   SUPPLIER "
    prediction.amounts.total_ttc = 120.01

    result = evaluate_documents(
        prediction, label, numeric_tolerance=Decimal("0.02")
    )

    assert result["fields"]["accuracy"] == 1.0
    assert result["fields"]["per_field"]["supplier.name"]["accuracy"] == 1.0
    assert result["exact_match"] is True


def test_metrics_report_missing_spurious_and_line_count() -> None:
    label = mock_label()
    prediction = mock_label()
    prediction.supplier.name = None
    prediction.customer.additional_fields["vendor_code"] = "unexpected"
    prediction.line_items = []

    result = evaluate_documents(prediction, label)

    assert result["fields"]["missing"] == 1
    assert result["fields"]["spurious"] == 1
    assert result["line_items"]["count_match"] is False
    assert result["exact_match"] is False


@pytest.mark.anyio
async def test_runner_saves_predictions_and_report(tmp_path: Path) -> None:
    dataset = create_dataset(tmp_path / "dataset")
    output = tmp_path / "run"

    report = await BenchmarkRunner(MockVisionLLMClient()).run(dataset, output)

    assert load_manifest(dataset).name == "test-dataset"
    assert report["summary"]["sample_count"] == 1
    assert report["summary"]["completed_count"] == 1
    assert report["summary"]["document_exact_match_rate"] == 1.0
    assert report["summary"]["validation"]["valid_document_count"] == 0
    assert (output / "predictions" / "invoice-001.json").is_file()
    assert (output / "report.json").is_file()


@pytest.mark.anyio
async def test_runner_records_sample_failure_and_continues(tmp_path: Path) -> None:
    dataset = create_dataset(tmp_path / "dataset")
    manifest = json.loads((dataset / "manifest.json").read_text(encoding="utf-8"))
    manifest["samples"].append(
        {
            "id": "missing-source",
            "source_file": "sources/missing.png",
            "label_file": "labels/invoice.json",
        }
    )
    (dataset / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")

    report = await BenchmarkRunner(MockVisionLLMClient()).run(dataset, tmp_path / "run")

    assert report["summary"]["completed_count"] == 1
    assert report["summary"]["failed_count"] == 1
    assert report["samples"][1]["status"] == "failed"
