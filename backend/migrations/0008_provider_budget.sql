CREATE TABLE IF NOT EXISTS provider_budget (
    day TEXT PRIMARY KEY,
    calls INTEGER NOT NULL CHECK(calls >= 0)
);
