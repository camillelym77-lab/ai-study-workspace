# StudyPilot portfolio

## Product introduction

**中文** · StudyPilot 是一个面向课程学习的工作台。学生上传资料后，可追溯问答引用、审核有时间约束的学习计划，并用测验与学习记录决定下一步复习内容。技术展示入口提供检索对照、可下载评测结果和执行轨迹，便于核实功能如何运行。

**English** · StudyPilot turns course materials into cited answers, reviewable study plans and evidence-based practice. Its technical showcase presents a reproducible retrieval comparison, the approval boundary for storing tasks, and the course-scoped execution history.

## Architecture

```mermaid
flowchart LR
    Learner --> Web[Next.js learner workspace]
    Reviewer --> Showcase[Next.js technical showcase]
    Web --> API[FastAPI]
    API --> Auth[Supabase Auth]
    API --> Agent[LangGraph planning and approval]
    Agent --> Checkpoint[(Approval checkpoint)]
    API --> DB[(PostgreSQL and pgvector)]
    API --> Storage[Private Supabase bucket]
    DB --> Worker[Python indexing and evaluation worker]
    Worker --> DB
    Worker --> Models[Configured model provider]
    API --> Models
    Showcase --> Report[Local benchmark artifact]
```

## Data model

```mermaid
erDiagram
    USERS ||--o{ COURSES : owns
    COURSES ||--o{ DOCUMENTS : contains
    DOCUMENTS ||--o{ CHUNKS : contains
    DOCUMENTS ||--o| DOCUMENT_INDEX : tracks
    COURSES ||--o{ MESSAGES : records
    COURSES ||--o{ PLANS : proposes
    PLANS ||--o{ TASKS : creates
    COURSES ||--o{ ATTEMPTS : measures
    COURSES ||--o{ PRACTICE_REVIEWS : records
    COURSES ||--o{ TRACES : records
    COURSES ||--o{ BENCHMARKS : evaluates
    BENCHMARKS ||--o{ BENCHMARK_GRADES : reviews
```

## Agent workflow

```mermaid
flowchart TD
    Goal[Goal, deadline, daily budget] --> Context[Read profile and practice outcomes]
    Context --> Selection[Select course tools]
    Selection --> Retrieval[Retrieve evidence and optionally prepare practice]
    Retrieval --> Draft[Draft tasks]
    Draft --> Validate[Validate date range and time budget]
    Validate --> Interrupt[Persist approval interrupt]
    Interrupt -->|Reject| Rejected[Record rejection]
    Interrupt -->|Edit or approve| Revalidate[Revalidate the reviewed tasks]
    Revalidate --> Resume[Resume the LangGraph checkpoint]
    Resume --> Write[Write approved tasks in one database transaction]
    Write --> Practice[Practice and completion events]
    Practice --> Replan[Propose scoped replacements]
    Replan --> Interrupt
```

## Test evidence and walkthrough

- [Local evaluation export](local-evaluation.json) contains per-case results for 30 authored demo questions against four retrieval strategies. The dataset uses document-level labels. The recorded local run used the lexical and latent-vector pipelines, not a hosted model.
- [Workspace entry](screenshots/01-entry.png), [overview](screenshots/02-overview.png), [knowledge hub](screenshots/03-knowledge.png), [source citation](screenshots/04-citation.png), [approval queue](screenshots/05-approval.png), [practice](screenshots/06-practice.png), [evaluation](screenshots/07-evaluation.png), [execution log](screenshots/08-traces.png), and [showcase](screenshots/09-showcase.png) come from a real local browser session using the demo corpus.
- The local walkthrough shows source import, click-through evidence, an explicitly labeled local-rule plan, a persisted approval interrupt, practice and the measured benchmark. Use a live provider and approved Preview before recording the final public demonstration. [Delivery evidence](delivery.md) · [Preview runbook](deployment.md)

- [Real model acceptance record](local-provider-smoke.json) demonstrates a single local PostgreSQL/pgvector flow using actual Embeddings, a grounded LLM answer, model-requested retrieval, and checkpointed approval. A [three-case local provider evaluation](local-provider-evaluation.json) reports both the corrected refusal and a remaining false refusal. A larger hosted-provider benchmark is pending.

## Résumé descriptions

**中文** · 开发 StudyPilot 课程学习工作台，将多格式入库、可定位引用与 LangGraph 人工审批接入可测试的学习流程。以 30 道人工标注样例对照 4 种检索策略，并通过 PostgreSQL/pgvector 集成测试验证数据隔离和任务审批。

**English** · Built StudyPilot, a course workspace with cited retrieval, persistent LangGraph approval checkpoints, and source-grounded practice. Ran a 30-question, four-strategy local retrieval benchmark and validated PostgreSQL tenant isolation and approval behavior with integration tests.
