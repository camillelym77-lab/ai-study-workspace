# ML-101 PDF regression and hosted Preview readiness

The reported question was reproduced with an author-created seven-page PDF. The original upload was not available. The synthetic evidence is on page 4. Its running footer contains `ML-101` on six other pages. The baseline already found the answer sentence in this particular fixture, but each strategy returned four contaminated passages in its first five candidates and appended two repeated footer excerpts to the answer. The reported original may have a different page layout or evidence rank.

The PDF extractor now uses physical line positions to remove matching running text in the same margin on multiple pages. Text and OCR PDFs retain their original page numbers. Unique footnotes and repeated sentences in the page body remain searchable. Reindexing updates existing uploads in place and keeps the original file. Retrieval removes duplicate passages, and exact course codes in source names can narrow the search. The citation validator treats an identifier such as `ML-101` separately from numeric claims such as `70%`.

| Retrieval strategy | Baseline footer passages in top 5 | After fix, evidence rank / footer passages | Answer with local inference service configured |
|---|---:|---:|---|
| V1 TF-IDF | 4 | 1 / 0 | Verbatim extract, page 4 |
| Dense | 4 | 1 / 0 | Qwen answer from Nomic retrieval, page 4 |
| Hybrid (RRF) | 4 | 1 / 0 | Qwen answer from Nomic retrieval, page 4 |
| Hybrid + Reranking | 4 | 1 / 0 | Qwen answer from Nomic retrieval, page 4 |

All four strategies also returned the evidence in offline extractive mode. With Nomic Embed Text v1.5 at 768 dimensions and Qwen3 0.6B Q4, the live model answered `The prescribed data split in ML-101 is 70% training, 15% validation, and 15% test. [1]`. One intermediate run refused after the numeric guard interpreted `101` from the course identifier as a claim. The corrected run passed both the numeric check and groundedness verification. The provider-enabled Evaluation Lab completed a small job with the ML-101 question and one unrelated question. All four strategies answered the first correctly and refused the second. This is a regression check on two labeled questions. The labels and term coverage are not independent human review. [Captured evidence](../evaluation/ml101-pdf-regression.json)

The real-model Learning Agent requested the retrieval tool and executed it. Approval wrote the plan tasks and repeat approval returned HTTP 409. The feedback probe tested a wrong answer, a changed time budget, new material, and model-generated replanning. It preserved completed tasks and waited for human approval. The local Next.js proxy run verified anonymous isolation, scoped Memory deletion, recommendation generation, four local benchmarks, and token-bearing execution traces. A fresh Docker image also ran API and Worker together, passed readiness, and indexed the synthetic PDF asynchronously. Its local container did not enforce a 512 MiB limit, so Starter memory headroom and hosted latency remain open. [Captured evidence](../evaluation/ml101-pdf-regression.json)

All 71 backend tests passed with local PostgreSQL, pgvector, and Chinese OCR enabled. Five Chromium checks passed, including a focused browser run that rebuilt the synthetic PDF and highlighted page 4 in the citation dialog. The remote repository's standard CI also passed for the code change. [GitHub Actions run](https://github.com/camillelym77-lab/ai-study-workspace/actions/runs/49200305458)

## Consolidated deployment handoff

| Operator action | Values and credentials |
|---|---|
| Authorize the repository in Vercel and Render | Repository `camillelym77-lab/ai-study-workspace`, branch `feat/agentic-learning-workspace-v2`. Vercel project `studypilot-web`, root `web`, protected Preview first. Render project `studypilot`, Blueprint `render.low-cost.yaml` only after plan approval. |
| Create or grant access to the dedicated Supabase project | `studypilot-v2`. Store the migration DSN as `STUDY_MIGRATION_DATABASE_URL` in the deployment executor. Bind `DATABASE_URL`, `STUDY_WORKER_DATABASE_URL`, `SUPABASE_URL`, `SUPABASE_ANON_KEY`, and `SUPABASE_SERVICE_ROLE_KEY` to Render. Inspect the migration and private bucket changes before applying them. |
| Select an existing inference endpoint or approve a capped metered account | Render needs `STUDY_MODEL_BASE_URL`, `STUDY_CHAT_MODEL`, `OPENAI_API_KEY`, `STUDY_EMBEDDING_BASE_URL`, `STUDY_EMBEDDING_MODEL`, and `STUDY_EMBEDDING_DIMENSIONS`. A separate endpoint also needs `STUDY_EMBEDDING_API_KEY`. Confirm spend limits, live JSON Schema and Tool Calling support, and vector dimensions before enabling public traffic. Run fresh evaluations for a changed provider or model. |
| Bind the Preview origins and gateway secret | Vercel needs `STUDY_API_ORIGIN` and the same server-only `STUDY_PREVIEW_PROXY_KEY` as Render. Render needs `STUDY_WEB_ORIGINS`, `STUDY_AUTH_REDIRECT_URL`, and the deployed `STUDY_RELEASE_SHA`. Use the exact HTTPS origin in Supabase Auth. |

Use platform secret settings or a dedicated vault binding for credentials. When executing cloud changes through Codex, enable the Vercel, Render, Supabase, and selected provider endpoints in the execution environment. No hosted resources or paid inference were provisioned for this regression. Vercel protection, Supabase role connections and Storage, hosted provider compatibility, Starter memory, and the anonymous public HTTPS URL are still pending. [Protected Preview steps](cloud-preview.md) · [Cost and rollout options](portfolio-deployment.md)
