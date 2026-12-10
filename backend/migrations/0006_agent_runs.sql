CREATE TABLE IF NOT EXISTS agent_runs (
    id TEXT PRIMARY KEY,
    course_id TEXT NOT NULL REFERENCES courses(id) ON DELETE CASCADE,
    request_key TEXT,
    request TEXT NOT NULL,
    status TEXT NOT NULL,
    attempts INTEGER NOT NULL DEFAULT 0,
    created TEXT NOT NULL,
    updated TEXT NOT NULL,
    events TEXT NOT NULL,
    decision_key TEXT,
    decision_hash TEXT,
    decision_request TEXT,
    UNIQUE (course_id, request_key)
);
CREATE INDEX IF NOT EXISTS agent_runs_course_updated ON agent_runs(course_id, updated);
