CREATE TABLE IF NOT EXISTS agent_recovery (
    run_id TEXT PRIMARY KEY REFERENCES agent_runs(id) ON DELETE CASCADE,
    course_id TEXT NOT NULL REFERENCES courses(id) ON DELETE CASCADE,
    owner_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    available BIGINT NOT NULL
);
CREATE INDEX IF NOT EXISTS agent_recovery_due ON agent_recovery(available);
