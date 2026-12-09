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

## Milestone 1 local acceptance

The API queues document parsing and embedding for PostgreSQL. The worker claims jobs with leases, retries provider failures, and publishes chunks only under a valid lease. The Knowledge Hub shows status and allows authorized retries. Hybrid uses RRF and exposes a separate reranking strategy. Provider-backed answers can require a second, cited-evidence groundedness check.

The local PostgreSQL/pgvector suite returned 11 passed, including the queue publication, synthetic vector adapter, and tenant isolation checks. Provider integration requires a securely bound key. Local tests use real parsing, local retrieval or test doubles for the provider boundary. No Preview has been deployed.

## Milestone 2 local checkpoint acceptance

Plan drafts now open a native LangGraph approval interrupt backed by SQLite locally and PostgreSQL in a deployed environment. The decision endpoint resumes the durable interrupt after validating the draft or edited tasks. The database transaction guards the pending-to-decided transition and writes approved tasks. Replanning previews only the unfinished tasks from the previous approved plan and scopes replacement to that plan. Local-rule drafts are labeled.

The PostgreSQL-inclusive suite returned 11 passed, and the TypeScript check passed. The test reads an approval checkpoint from a separate request, confirms zero approved tasks before approval, and checks that duplicate approval cannot add tasks. This does not establish a live model-driven workflow or full resumption of failed LLM steps.

## Milestone 3 local evaluation and memory acceptance

Course memory can be cleared independently of documents and plans. Evaluation runs use 30 labeled sample questions, include nDCG@5, record dataset/corpus hashes, and export a JSON report with actual per-case outputs and human grades. The PostgreSQL-inclusive suite returned 12 passed, and the Next.js production build passed. The current agent benchmark remains a scripted constraint check, rather than a measured live-model success rate.

## Milestone 4 local security and operations acceptance

PostgreSQL migration policies constrain tenant data using transaction-scoped user identity. The test switches to a real non-owner role and checks that unbound and foreign users see no rows while the owner can see their own. The dedicated worker can reclaim expired document and benchmark leases. Model-call traces retain status, token counts, duration and rate-based estimates while replacing free-text inputs with summaries. Production worker/API commands and the approval-dependent rollout are in the Preview runbook.

The PostgreSQL-inclusive suite returned 13 passed and the desktop/mobile browser suite returned 2 passed on the local configuration. Live Supabase Auth/Storage, real provider results, and hosting remain external acceptance gates.

## Milestone 5 local portfolio acceptance

The standalone `/showcase` route can be viewed without a course account. It shows the measured four-strategy comparison and its run ID, separate from the learning workspace. The portfolio includes bilingual introductions and résumé language, Mermaid architecture/ER/workflow diagrams, browser screenshots, and a case-level local report. A separately delivered 3-minute-18-second narrated walkthrough uses captures from the same local workflow.

Final local tests returned 14 passed in Pytest with PostgreSQL enabled, 3 passed in Playwright, and no broken Python requirements. The production Next.js build succeeded. A public Demo and an end-to-end hosted-provider validation remain pending. The existing hosted project identifiers and protected deployment credentials have not been supplied in this session.

## Real model validation after the milestone commits

The [provider acceptance record](local-provider-smoke.json) comes from an isolated local PostgreSQL/pgvector schema using the original, authored sample documents. A local llama.cpp chat service ran Qwen3 0.6B and a separate embedding service ran Nomic Embed Text v1.5. The run persisted four 768-dimensional embeddings, returned a cited LLM answer that passed grounding review, executed the model-requested retrieval tool, and generated an LLM plan. It stored zero formal tasks before approval, two afterward, and returned 409 on duplicate approval.

The small local model first exposed false refusals with a broader prompt. The accepted single-case run used one retrieved passage and zero-temperature sampling. Treat it as an end-to-end integration check. The 30-case comparison is a separate local retrieval experiment. Full live generation and Agent benchmarks, hosted Supabase, protected Preview, and the public launch remain distinct gates.

| Milestone | Commit | Main changes |
| --- | --- | --- |
| 0 | `bd33e75` | Database bootstrap, migrations, environment template and delivery runbook. |
| 1 | `c0a2aec` | Document index queue, retrieval strategies, source usage and index status UI. |
| 2 | `ca6c891` | LangGraph approval checkpoint, prior-plan replacement and guarded task writes. |
| 3 | `8947dc0` | Learner memory management, 30-case retrieval comparison, nDCG and JSON export. |
| 4 | `c916cc6` | PostgreSQL RLS, worker recovery, token logs, rate limits and hosting configuration. |
| 5 | `76ae445` | Standalone showcase, measured report, screenshots and bilingual portfolio. |
| Follow-up | `2597143` | Native planning checkpoints, validated tool traces, separate inference endpoints and deterministic provider test settings. |

To repeat the provider boundary test, configure the approved local or Preview model endpoints, enable `STUDY_ASYNC_INGEST=1` and `STUDY_VERIFY_GROUNDING=1`, and use a disposable database. Run `PYTHONPATH=backend python scripts/provider_smoke.py --require-llm --output /tmp/studypilot-provider.json`. This command indexes a fresh demo workspace and performs live model calls, so use it only with an approved model configuration.

## Follow-up live three-case evaluation

The [three-case local provider report](local-provider-evaluation.json) ran through the actual benchmark job and worker. An initial run exposed a fabricated answer and citation for the out-of-course FIFA question. The evidence guard now checks explicit entities against the retrieved passages and rejects generated claims with no matching content terms in their citations. The regression test and rerun refused the FIFA question for all four strategies. The three model-enabled strategies answered the approval-checkpoint question and falsely refused the hybrid-search quote request. This is a small diagnostic dataset and does not establish model readiness for a public release.

Final independent checks returned 15 PostgreSQL-inclusive Pytest passes and 3 Playwright passes. The Next.js production build and local Docker health check passed. The Docker smoke test confirmed that all four SQL migrations are readable under the runtime UID and that English and Simplified Chinese Tesseract language data are installed.
