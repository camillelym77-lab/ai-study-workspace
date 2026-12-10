-- Apply after application and checkpoint migrations. This revokes default Supabase
-- Data API permissions for StudyPilot tables only. Do not apply in a shared database.
BEGIN;
REVOKE ALL ON users, sessions, auth_limits, courses, documents, chunks, document_index,
    messages, plans, tasks, attempts, practice_reviews, quizzes, traces, benchmarks, benchmark_jobs,
    benchmark_grades, feedback, schema_migrations, worker_readiness, agent_runs, agent_recovery, provider_budget,
    checkpoints, checkpoint_blobs,
    checkpoint_writes, checkpoint_migrations FROM PUBLIC, anon, authenticated;
INSERT INTO storage.buckets (id, name, public, file_size_limit)
VALUES ('study-assets', 'study-assets', false, 12582912)
ON CONFLICT (id) DO NOTHING;
DO $$
BEGIN
    IF (SELECT public FROM storage.buckets WHERE id = 'study-assets')
        OR EXISTS (SELECT 1 FROM pg_policies WHERE schemaname='storage' AND tablename='objects')
    THEN
        RAISE EXCEPTION 'Review public bucket and pre-existing object RLS policies before enabling Storage';
    END IF;
END $$;
COMMIT;
