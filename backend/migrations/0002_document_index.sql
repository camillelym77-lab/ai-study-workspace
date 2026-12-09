CREATE TABLE IF NOT EXISTS document_index (
    document_id TEXT PRIMARY KEY REFERENCES documents(id) ON DELETE CASCADE,
    language TEXT NOT NULL,
    sha256 TEXT NOT NULL,
    passage_limit INTEGER NOT NULL,
    status TEXT NOT NULL CHECK (status IN ('queued', 'processing', 'indexed', 'failed')),
    attempts INTEGER NOT NULL DEFAULT 0,
    lease TEXT,
    lease_until BIGINT,
    available BIGINT NOT NULL DEFAULT 0,
    error TEXT
);
CREATE INDEX IF NOT EXISTS document_index_queue ON document_index(status, available, lease_until);
