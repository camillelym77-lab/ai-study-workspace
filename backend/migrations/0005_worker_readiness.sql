CREATE TABLE IF NOT EXISTS worker_readiness (
    name TEXT PRIMARY KEY,
    heartbeat BIGINT NOT NULL
);
