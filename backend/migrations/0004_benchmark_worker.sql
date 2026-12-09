ALTER TABLE benchmark_jobs ADD COLUMN actor TEXT;
ALTER TABLE benchmark_jobs ADD COLUMN cases TEXT;
ALTER TABLE benchmark_jobs ADD COLUMN lease TEXT;
ALTER TABLE benchmark_jobs ADD COLUMN lease_until BIGINT;
ALTER TABLE benchmark_jobs ADD COLUMN attempts INTEGER NOT NULL DEFAULT 0;
