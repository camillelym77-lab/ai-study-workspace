# StudyPilot delivery and verification

| Milestone | Evidence |
| --- | --- |
| 0 | Candidate source snapshot on `backup/v2-candidate-20261209` at `19c6cb5`. Feature work starts from that snapshot. Remote `main` resolved to `e63769a`. |
| 0 | Versioned SQL migrations. PostgreSQL app startup checks migration versions. Migration tooling accepts a separate connection using `STUDY_MIGRATION_DATABASE_URL`. |
| 0 | `PYTHONPATH=backend python -m pytest backend/tests -q` returned 9 passed and 1 skipped. The skipped test requires the separate pgvector integration database. |

## Preview prerequisites

1. Identify the existing Vercel project, Python API/worker host, and dedicated StudyPilot Supabase project. Verify the intended Preview environment and spending limits.
2. Through the corresponding secret managers, bind the Preview model key, the runtime database URL, a separate migration URL, and the Supabase service credentials. Set the API endpoint on Vercel. Keep the V1 deployment mounted on its existing source.
3. Review the pending SQL, then separately authorize applying it to a staging database. Confirm protected Preview deployment before configuring production secrets or publishing a public URL.

An approved staging rollout starts with a fresh Preview migration and a private smoke test. The public release requires a separate approval. Roll back by reactivating the previous frontend/API image and stopping the new worker. Retain migration records and take a database backup before a schema rollout.
