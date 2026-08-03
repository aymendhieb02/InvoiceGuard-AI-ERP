# InvoiceGuard AI ERP

Phase 4 foundation for a Vision-LLM-to-ERP invoice extraction platform.

The system is designed around one safety rule: the LLM extracts, the backend verifies, a human reviewer approves, and the ERP receives only validated data. Phase 4 adds a persistent human review workspace and guarded corrected-JSON export.

## Included

- FastAPI application with versioned API routes
- Health endpoint
- Invoice upload placeholder with extension, empty-file, and size checks
- Strict Pydantic ERP invoice schema with safe validation defaults
- Responsive human review workspace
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

The upload placeholder reads a file only to validate its size. It does not persist the file or perform extraction.

## Project structure

```text
invoice_llm_erp/
|-- app/
|   |-- api/routes.py
|   |-- core/config.py
|   |-- repositories/reviews.py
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

Current Phase 4 uploads use the deterministic mock extractor. The review workflow is ready for a real Vision LLM adapter in a later phase.

## Flexible invoice formats

The visual layout and source labels are not fixed. The extractor maps English, French, Arabic, and vendor-specific labels to canonical ERP fields when their meaning is clear. Unusual scalar fields and line-item columns are retained in the closest `additional_fields` object for review. This keeps ERP-critical fields stable without discarding invoice-specific information.

Unknown nested objects are not silently accepted. They must be normalized by a provider adapter or reviewed explicitly.

## Run tests

```powershell
python -m pytest
```

## Safety status

Extraction always begins with `validation.is_valid=false` and `validation.erp_export_allowed=false`. The parser resets every model-produced line item to `needs_review` and replaces model-provided metadata with trusted backend metadata. Saving corrections revalidates and clears approval. Approval records a fingerprint of the reviewed document. Export checks both the fingerprint and the ERP gate, preventing stale or edited data from being exported.

## Next phase

Phase 5 should add benchmark dataset support: sample/label manifests, repeatable extraction runs, saved predictions, field and line-item comparison, validation statistics, and an accuracy report. A real Vision LLM adapter can be introduced separately without coupling evaluation to one provider.
