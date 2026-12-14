-- SQLite requires a table rebuild to change an existing CHECK constraint.
CREATE TABLE document_index_new (
    document_id TEXT PRIMARY KEY REFERENCES documents(id) ON DELETE CASCADE,
    language TEXT NOT NULL,
    sha256 TEXT NOT NULL,
    passage_limit INTEGER NOT NULL,
    status TEXT NOT NULL CHECK (status IN ('queued', 'processing', 'indexed', 'failed', 'partial')),
    attempts INTEGER NOT NULL DEFAULT 0,
    lease TEXT,
    lease_until BIGINT,
    available BIGINT NOT NULL DEFAULT 0,
    error TEXT
);

INSERT INTO document_index_new (
    document_id, language, sha256, passage_limit, status, attempts, lease, lease_until, available, error
)
SELECT document_id, language, sha256, passage_limit, status, attempts, lease, lease_until, available, error
FROM document_index;

DROP TABLE document_index;
ALTER TABLE document_index_new RENAME TO document_index;
CREATE INDEX document_index_queue ON document_index(status, available, lease_until);
