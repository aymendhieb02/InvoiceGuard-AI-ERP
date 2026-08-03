# InvoiceGuard AI ERP

Phase 6 production foundation for a Vision-LLM-to-ERP invoice extraction platform.

The system is designed around one safety rule: the LLM extracts, the backend verifies, a human reviewer approves, and the ERP receives only validated data. Phase 6 adds a real configurable Vision provider, PDF rendering, deployment packaging, observability, migrations, and concurrency protection.

## Included

- FastAPI application with versioned API routes
- Health endpoint
- Invoice upload placeholder with extension, empty-file, and size checks
- Strict Pydantic ERP invoice schema with safe validation defaults
- Responsive human review workspace
- French review labels and canonical table headings
- Animated document/rendering/Vision extraction progress overlay
- Visible mock-versus-real provider status in the review header
- Environment-based configuration
- Basic API and schema tests
- Provider-independent asynchronous Vision LLM client interface
- Extraction prompt generated from the strict invoice schema
- Strict JSON fence cleaner, parser, and schema enforcement
- Deterministic mock Vision LLM client
- Mock extraction endpoint for integration testing
- Backend ownership of validation, review status, and extraction metadata
- Flexible `additional_fields` containers for invoice-specific sections and table columns
- Required-field, invoice-total, line-item, and tax-rate validation
- Configurable financial rounding tolerance
- Warning versus blocking-error classification
- Export gate requiring both successful validation and explicit human approval
- Persistent review records and original source files
- Image and inline PDF preview
- Editable canonical fields and invoice-specific fields
- Editable variable-column line-item table
- Save-and-revalidate correction workflow
- Explicit human approval with edit invalidation
- Guarded copy/download of corrected ERP JSON
- Manifest-based benchmark datasets with verified labels
- Repeatable provider-independent extraction runs
- Saved prediction JSON for every successful sample
- Overall and per-field extraction accuracy
- Line-item field accuracy and row-count matching
- Missing, spurious, and exact-document metrics
- Validation error, warning, and valid-document statistics
- Failure isolation so one bad sample does not stop a dataset run
- OpenAI-compatible Vision adapter for Qwen2.5-VL/vLLM and compatible services
- Multi-page PDF rendering to PNG model inputs
- Configurable provider, model, timeouts, token, upload, and rendering limits
- Structured JSON request logging and request IDs
- Centralized safe API error responses
- Versioned SQLite migrations and WAL mode
- Optimistic review revisions that reject stale edits
- Reproducible runtime dependency lock
- Non-root Docker image, Compose setup, health check, and persistent volume

The upload placeholder reads a file only to validate its size. It does not persist the file or perform extraction.

## Project structure

```text
invoice_llm_erp/
|-- app/
|   |-- api/routes.py
|   |-- benchmarks/
|   |   |-- cli.py
|   |   |-- manifest.py
|   |   |-- metrics.py
|   |   `-- runner.py
|   |-- core/config.py
|   |-- repositories/reviews.py
|   |-- repositories/migrations/
|   |-- schemas/invoice.py
|   |-- schemas/review.py
|   |-- services/
|   |   |-- clients.py
|   |   |-- extraction.py
|   |   |-- parser.py
|   |   |-- prompt.py
|   |   `-- validation.py
|   |-- static/
|   |   |-- index.html
|   |   |-- review.js
|   |   `-- styles.css
|   `-- main.py
|-- tests/
|-- benchmarks/README.md
|-- Dockerfile
|-- docker-compose.yml
|-- requirements.lock
|-- PRODUCTION.md
|-- .env.example
|-- requirements.txt
|-- requirements-dev.txt
`-- README.md
```

## Run locally

Requires Python 3.11 or newer.

```powershell
cd D:\Stage_udgroup\invoice_llm_erp
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements-dev.txt
Copy-Item .env.example .env
python -m uvicorn app.main:app --reload
```

Open:

- Review workspace: http://127.0.0.1:8000/
- OpenAPI docs: http://127.0.0.1:8000/docs
- Health: http://127.0.0.1:8000/api/v1/health

Example upload:

```powershell
curl.exe -X POST http://127.0.0.1:8000/api/v1/invoices/upload -F "file=@C:\path\to\invoice.pdf"
```

Run deterministic mock extraction:

```powershell
curl.exe -X POST http://127.0.0.1:8000/api/v1/invoices/extract/mock -F "file=@C:\path\to\invoice.pdf"
```

Validate corrected invoice JSON:

```powershell
curl.exe -X POST http://127.0.0.1:8000/api/v1/invoices/validate -H "Content-Type: application/json" --data-binary "@C:\path\to\invoice.json"
```

The public validation endpoint always uses `human_approved=false`. Approval is available only through a stored review record after the latest saved revision passes validation.

## Review workflow

1. Open http://127.0.0.1:8000/ and upload an image or PDF.
2. Compare the persisted source preview with the extracted fields.
3. Edit canonical fields, custom fields, and variable line-item columns.
4. Select **Save & validate**. Saving always clears any earlier approval.
5. Correct blocking errors, then select **Approve**.
6. Copy or download ERP JSON. Both actions call the guarded backend export endpoint.

Review data is stored under the configured `DATA_DIR` (default: `data`). SQLite stores review state and the upload directory stores source files. The directory is excluded from Git.

The configured `VISION_PROVIDER` controls review extraction. It defaults to `mock`; set it to `openai_compatible` for a real model endpoint.

## Flexible invoice formats

The visual layout and source labels are not fixed. The extractor maps English, French, Arabic, and vendor-specific labels to canonical ERP fields when their meaning is clear. Unusual scalar fields and line-item columns are retained in the closest `additional_fields` object for review. This keeps ERP-critical fields stable without discarding invoice-specific information.

Unknown nested objects are not silently accepted. They must be normalized by a provider adapter or reviewed explicitly.

## Run tests

```powershell
python -m pytest
```

## Run benchmarks

Create a dataset using the contract in [benchmarks/README.md](benchmarks/README.md), then run:

```powershell
python -m app.benchmarks.cli `
  --dataset C:\datasets\verified-invoices-v1 `
  --output benchmark_runs\qwen-v1 `
  --provider openai_compatible
```

Every run writes:

- `predictions/<sample-id>.json`: normalized and backend-validated predictions
- `report.json`: dataset metadata, model identity, aggregate metrics, per-field accuracy, line-item metrics, validation statistics, and per-sample failures

String comparison ignores capitalization and repeated whitespace. Numeric comparison uses a configurable tolerance, defaulting to `0.02`. Line items are compared by row position in Phase 5, so verified labels should preserve invoice row order.

## Safety status

Extraction always begins with `validation.is_valid=false` and `validation.erp_export_allowed=false`. The parser resets every model-produced line item to `needs_review` and replaces model-provided metadata with trusted backend metadata. Saving corrections revalidates and clears approval. Approval records a fingerprint of the reviewed document. Export checks both the fingerprint and the ERP gate, preventing stale or edited data from being exported.

## Production deployment

See [PRODUCTION.md](PRODUCTION.md) for Qwen/vLLM configuration, rendering limits, Docker, migrations, structured logs, backups, security boundaries, and the deployment checklist.

```powershell
Copy-Item .env.example .env
docker compose up --build
```

## Next phase

The next step should connect and benchmark the actual Qwen2.5-VL deployment on representative English, French, and Arabic invoices. Authentication and role-based approval should be added before exposing the review workflow to multiple users or the public internet.
