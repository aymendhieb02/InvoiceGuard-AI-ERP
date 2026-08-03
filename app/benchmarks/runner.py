import json
import mimetypes
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path
from typing import Any

from app.benchmarks.manifest import load_manifest, resolve_dataset_file
from app.benchmarks.metrics import aggregate_sample_metrics, evaluate_documents
from app.schemas.invoice import InvoiceDocument
from app.services.clients import VisionLLMClient
from app.services.extraction import ExtractionService
from app.services.validation import InvoiceValidator


class BenchmarkRunner:
    def __init__(
        self,
        client: VisionLLMClient,
        *,
        validator: InvoiceValidator | None = None,
        numeric_tolerance: Decimal = Decimal("0.02"),
    ) -> None:
        self.client = client
        self.extractor = ExtractionService(client)
        self.validator = validator or InvoiceValidator()
        self.numeric_tolerance = numeric_tolerance

    async def run(self, dataset_dir: Path, output_dir: Path) -> dict[str, Any]:
        dataset_dir = dataset_dir.resolve()
        output_dir = output_dir.resolve()
        predictions_dir = output_dir / "predictions"
        predictions_dir.mkdir(parents=True, exist_ok=True)
        manifest = load_manifest(dataset_dir)
        sample_results: list[dict[str, Any]] = []

        for sample in manifest.samples:
            try:
                source_path = resolve_dataset_file(dataset_dir, sample.source_file)
                label_path = resolve_dataset_file(dataset_dir, sample.label_file)
                label = InvoiceDocument.model_validate_json(
                    label_path.read_text(encoding="utf-8")
                )
                media_type = sample.media_type or mimetypes.guess_type(source_path.name)[0]
                if not media_type:
                    raise ValueError(f"Cannot determine media type for {source_path.name}.")
                prediction = await self.extractor.extract(
                    file_bytes=source_path.read_bytes(),
                    media_type=media_type,
                    source_file=source_path.name,
                )
                prediction = self.validator.validate(prediction, human_approved=False)
                prediction_path = predictions_dir / f"{sample.id}.json"
                prediction_path.write_text(
                    prediction.model_dump_json(indent=2), encoding="utf-8"
                )
                metrics = evaluate_documents(
                    prediction,
                    label,
                    numeric_tolerance=self.numeric_tolerance,
                )
                sample_results.append(
                    {
                        "id": sample.id,
                        "status": "completed",
                        "source_file": sample.source_file,
                        "label_file": sample.label_file,
                        "prediction_file": str(prediction_path.relative_to(output_dir)),
                        "metrics": metrics,
                        "validation": {
                            "is_valid": prediction.validation.is_valid,
                            "error_count": len(prediction.validation.errors),
                            "warning_count": len(prediction.validation.warnings),
                            "errors": prediction.validation.errors,
                            "warnings": prediction.validation.warnings,
                        },
                    }
                )
            except Exception as exc:
                sample_results.append(
                    {
                        "id": sample.id,
                        "status": "failed",
                        "source_file": sample.source_file,
                        "label_file": sample.label_file,
                        "error_type": type(exc).__name__,
                        "error": str(exc),
                    }
                )

        report = {
            "dataset": {
                "name": manifest.name,
                "description": manifest.description,
                "path": str(dataset_dir),
            },
            "run": {
                "generated_at": datetime.now(timezone.utc).isoformat(),
                "model_name": self.client.model_name,
                "model_provider": self.client.provider_name,
                "numeric_tolerance": str(self.numeric_tolerance),
            },
            "summary": aggregate_sample_metrics(sample_results),
            "samples": sample_results,
        }
        output_dir.mkdir(parents=True, exist_ok=True)
        (output_dir / "report.json").write_text(
            json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8"
        )
        return report

