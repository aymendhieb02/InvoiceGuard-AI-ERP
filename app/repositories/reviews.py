import hashlib
import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from threading import Lock
from uuid import uuid4

from app.schemas.invoice import InvoiceDocument
from app.schemas.review import ReviewRecord


class ReviewNotFoundError(LookupError):
    pass


class ReviewConflictError(RuntimeError):
    pass


class ReviewRepository:
    def __init__(self, data_dir: Path) -> None:
        self.data_dir = data_dir.resolve()
        self.upload_dir = self.data_dir / "uploads"
        self.db_path = self.data_dir / "reviews.sqlite3"
        self.upload_dir.mkdir(parents=True, exist_ok=True)
        self._lock = Lock()
        self._initialize()

    def _connect(self) -> sqlite3.Connection:
        connection = sqlite3.connect(self.db_path, timeout=10)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA busy_timeout = 10000")
        return connection

    def _initialize(self) -> None:
        migration_dir = Path(__file__).resolve().parent / "migrations"
        with self._lock, self._connect() as connection:
            connection.execute("PRAGMA journal_mode = WAL")
            connection.execute(
                "CREATE TABLE IF NOT EXISTS schema_migrations (version TEXT PRIMARY KEY, applied_at TEXT NOT NULL)"
            )
            applied = {
                row[0]
                for row in connection.execute(
                    "SELECT version FROM schema_migrations"
                ).fetchall()
            }
            for migration in sorted(migration_dir.glob("*.sql")):
                if migration.name in applied:
                    continue
                connection.execute(migration.read_text(encoding="utf-8"))
                connection.execute(
                    "INSERT INTO schema_migrations (version, applied_at) VALUES (?, ?)",
                    (migration.name, datetime.now(timezone.utc).isoformat()),
                )

    def create(
        self,
        *,
        filename: str,
        content_type: str,
        source_bytes: bytes,
        document: InvoiceDocument,
    ) -> ReviewRecord:
        review_id = str(uuid4())
        suffix = Path(filename).suffix.lower()
        source_path = self.upload_dir / f"{review_id}{suffix}"
        source_path.write_bytes(source_bytes)
        now = datetime.now(timezone.utc).isoformat()
        serialized = self._serialize(document)
        try:
            with self._lock, self._connect() as connection:
                connection.execute(
                    """
                    INSERT INTO reviews (
                        id, filename, content_type, source_path, document_json,
                        revision, approved_hash, created_at, updated_at
                    ) VALUES (?, ?, ?, ?, ?, 1, NULL, ?, ?)
                    """,
                    (
                        review_id,
                        filename,
                        content_type,
                        str(source_path),
                        serialized,
                        now,
                        now,
                    ),
                )
        except Exception:
            source_path.unlink(missing_ok=True)
            raise
        return self.get(review_id)

    def get(self, review_id: str) -> ReviewRecord:
        row = self._get_row(review_id)
        document = InvoiceDocument.model_validate_json(row["document_json"])
        approved = row["approved_hash"] == self.document_fingerprint(document)
        return ReviewRecord(
            id=row["id"],
            filename=row["filename"],
            content_type=row["content_type"],
            revision=row["revision"],
            approved=approved,
            created_at=datetime.fromisoformat(row["created_at"]),
            updated_at=datetime.fromisoformat(row["updated_at"]),
            document=document,
        )

    def source(self, review_id: str) -> tuple[Path, str, str]:
        row = self._get_row(review_id)
        path = Path(row["source_path"]).resolve()
        if self.upload_dir not in path.parents or not path.is_file():
            raise ReviewNotFoundError(review_id)
        return path, row["content_type"], row["filename"]

    def save(
        self, review_id: str, document: InvoiceDocument, *, expected_revision: int
    ) -> ReviewRecord:
        now = datetime.now(timezone.utc).isoformat()
        with self._lock, self._connect() as connection:
            cursor = connection.execute(
                """
                UPDATE reviews
                SET document_json = ?, revision = revision + 1,
                    approved_hash = NULL, updated_at = ?
                WHERE id = ? AND revision = ?
                """,
                (self._serialize(document), now, review_id, expected_revision),
            )
            if cursor.rowcount == 0:
                self._raise_missing_or_conflict(connection, review_id)
        return self.get(review_id)

    def approve(
        self, review_id: str, document: InvoiceDocument, *, expected_revision: int
    ) -> ReviewRecord:
        fingerprint = self.document_fingerprint(document)
        now = datetime.now(timezone.utc).isoformat()
        with self._lock, self._connect() as connection:
            cursor = connection.execute(
                """
                UPDATE reviews
                SET document_json = ?, revision = revision + 1,
                    approved_hash = ?, updated_at = ?
                WHERE id = ? AND revision = ?
                """,
                (self._serialize(document), fingerprint, now, review_id, expected_revision),
            )
            if cursor.rowcount == 0:
                self._raise_missing_or_conflict(connection, review_id)
        return self.get(review_id)

    def _get_row(self, review_id: str) -> sqlite3.Row:
        with self._connect() as connection:
            row = connection.execute(
                "SELECT * FROM reviews WHERE id = ?", (review_id,)
            ).fetchone()
        if row is None:
            raise ReviewNotFoundError(review_id)
        return row

    @staticmethod
    def _raise_missing_or_conflict(
        connection: sqlite3.Connection, review_id: str
    ) -> None:
        exists = connection.execute(
            "SELECT 1 FROM reviews WHERE id = ?", (review_id,)
        ).fetchone()
        if exists is None:
            raise ReviewNotFoundError(review_id)
        raise ReviewConflictError(
            "The review changed after it was loaded. Reload before saving again."
        )

    @staticmethod
    def _serialize(document: InvoiceDocument) -> str:
        return document.model_dump_json(exclude_none=False)

    @staticmethod
    def document_fingerprint(document: InvoiceDocument) -> str:
        payload = document.model_dump(mode="json", exclude={"validation"})
        canonical = json.dumps(payload, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
        return hashlib.sha256(canonical.encode("utf-8")).hexdigest()
