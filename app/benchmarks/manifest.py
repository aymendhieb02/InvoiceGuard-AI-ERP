import json
from pathlib import Path

from pydantic import BaseModel, ConfigDict, Field, field_validator


class BenchmarkSample(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str = Field(min_length=1, pattern=r"^[A-Za-z0-9._-]+$")
    source_file: str = Field(min_length=1)
    label_file: str = Field(min_length=1)
    media_type: str | None = None

    @field_validator("source_file", "label_file")
    @classmethod
    def relative_paths_only(cls, value: str) -> str:
        if Path(value).is_absolute():
            raise ValueError("Benchmark paths must be relative to the dataset directory.")
        return value


class BenchmarkManifest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str = Field(min_length=1)
    description: str | None = None
    samples: list[BenchmarkSample] = Field(min_length=1)

    @field_validator("samples")
    @classmethod
    def unique_sample_ids(cls, samples: list[BenchmarkSample]) -> list[BenchmarkSample]:
        ids = [sample.id for sample in samples]
        if len(ids) != len(set(ids)):
            raise ValueError("Benchmark sample ids must be unique.")
        return samples


def load_manifest(dataset_dir: Path) -> BenchmarkManifest:
    dataset_dir = dataset_dir.resolve()
    manifest_path = dataset_dir / "manifest.json"
    if not manifest_path.is_file():
        raise FileNotFoundError(f"Benchmark manifest not found: {manifest_path}")
    return BenchmarkManifest.model_validate_json(manifest_path.read_text(encoding="utf-8"))


def resolve_dataset_file(dataset_dir: Path, relative_path: str) -> Path:
    root = dataset_dir.resolve()
    resolved = (root / relative_path).resolve()
    if resolved != root and root not in resolved.parents:
        raise ValueError(f"Dataset path escapes its root: {relative_path}")
    if not resolved.is_file():
        raise FileNotFoundError(f"Dataset file not found: {relative_path}")
    return resolved

