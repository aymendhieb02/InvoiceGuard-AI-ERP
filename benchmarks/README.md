# Benchmark datasets

Each dataset is a directory containing a `manifest.json`, source invoices, and manually verified label JSON files.

```text
my_dataset/
|-- manifest.json
|-- sources/
|   `-- invoice-001.png
`-- labels/
    `-- invoice-001.json
```

Example manifest:

```json
{
  "name": "verified-invoices-v1",
  "description": "Manually verified English, French, and Arabic invoices.",
  "samples": [
    {
      "id": "invoice-001",
      "source_file": "sources/invoice-001.png",
      "label_file": "labels/invoice-001.json",
      "media_type": "image/png"
    }
  ]
}
```

Labels use the complete `InvoiceDocument` JSON schema. Do not put model predictions in the labels directory. Variable invoice fields and table columns belong in their respective `additional_fields` objects.

Run a benchmark from the project root:

```powershell
python -m app.benchmarks.cli --dataset C:\datasets\verified-invoices-v1 --output benchmark_runs\mock-v1
```

The output directory contains `predictions/<sample-id>.json` and `report.json`. The initial CLI uses the deterministic mock client. Future model adapters can use the same `BenchmarkRunner` without changing the dataset or metrics.
