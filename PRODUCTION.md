# Production guide

## Provider configuration

The default `VISION_PROVIDER=mock` is safe for development but does not read real invoices. For Qwen2.5-VL, expose the model through an OpenAI-compatible server such as vLLM, then configure:

```dotenv
VISION_PROVIDER=openai_compatible
VISION_BASE_URL=http://model-server:8001/v1
VISION_API_KEY=replace-if-required
VISION_MODEL=Qwen/Qwen2.5-VL-7B-Instruct
VISION_TIMEOUT_SECONDS=120
VISION_MAX_TOKENS=4096
```

The adapter sends one image input per rendered PDF page in a single deterministic chat-completions request. Provider responses remain untrusted and still pass through strict parsing, normalization, financial validation, and human review.

Do not commit `.env`. Supply secrets through the deployment environment or secret manager.

## Document rendering

PDFs are rendered locally to PNG before model submission. Control resource usage with:

```dotenv
MAX_PDF_PAGES=8
PDF_RENDER_SCALE=2.0
MAX_UPLOAD_SIZE_MB=20
```

Uploads exceeding the page or file-size limit fail before the model request.

## Docker

```powershell
Copy-Item .env.example .env
docker compose up --build
```

The image runs as a non-root user, exposes port 8000, includes a health check, and stores SQLite plus uploaded sources in a named volume. The container intentionally uses one application worker because local SQLite coordinates the review workflow. Scale only after moving persistence to a shared production database and object store.

## Database migrations and concurrency

SQLite migrations live in `app/repositories/migrations` and are applied once on repository startup. Applied versions are recorded in `schema_migrations`.

Review saves use optimistic concurrency. Clients must send the revision they loaded; stale edits receive HTTP 409 and cannot overwrite newer corrections. Any successful edit invalidates approval.

Back up the complete `DATA_DIR`, including `reviews.sqlite3` and `uploads`, as one unit.

## Logging and errors

Production defaults use structured JSON logs with a request ID, method, path, status, and duration. Clients receive the same ID in `X-Request-ID`. Configure:

```dotenv
LOG_LEVEL=INFO
JSON_LOGS=true
```

Unexpected exceptions are logged server-side and return a generic response. Provider response bodies and API keys are not returned to clients.

## Dependency updates

`requirements.lock` is the reproducible runtime set used by Docker. `requirements.txt` retains compatible direct dependency ranges for development. After intentionally upgrading dependencies, regenerate the lock in a clean Python 3.11 environment and run the complete tests plus the benchmark suite before deployment.

## Deployment checklist

- Set a real Vision provider and keep its credentials outside source control.
- Persist and back up `DATA_DIR`.
- Terminate TLS at the reverse proxy or platform edge.
- Restrict network access between the API and model server.
- Add authentication and role-based approval before public or multi-tenant use.
- Run verified benchmark datasets before changing model or prompt versions.
- Monitor provider latency, HTTP 5xx responses, validation failures, and review rejection rates.
