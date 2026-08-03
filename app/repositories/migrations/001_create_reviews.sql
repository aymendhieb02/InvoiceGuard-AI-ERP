CREATE TABLE IF NOT EXISTS reviews (
    id TEXT PRIMARY KEY,
    filename TEXT NOT NULL,
    content_type TEXT NOT NULL,
    source_path TEXT NOT NULL,
    document_json TEXT NOT NULL,
    revision INTEGER NOT NULL,
    approved_hash TEXT,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
