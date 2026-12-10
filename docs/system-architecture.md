# StudyPilot architecture

Next.js proxies browser requests to FastAPI. The deployable configuration validates an administrator-approved origin and a server-side Preview key. Supabase Auth can authenticate accounts, while the anonymous demo issues an isolated course session. Runtime app and worker identities use separate Postgres credentials. Course data is protected by authenticated ownership and RLS; originals for registered users are private provider objects downloaded through an authorized endpoint.

```mermaid
flowchart LR
  U["Learner or interviewer"] --> W["Next.js / Vercel"]
  W --> API["FastAPI / API DB role"]
  API --> AUTH["Supabase Auth"]
  API --> PG["PostgreSQL / RLS / pgvector"]
  API --> STORAGE["Private object storage"]
  API --> LLM["Compatible HTTPS chat + embedding"]
  API --> G["LangGraph checkpoint + recovery dispatcher"]
  G --> PG
  PG --> Q["Durable indexing and benchmark jobs"]
  Q --> WORK["Separate Worker DB role"]
  WORK --> PG
  WORK --> STORAGE
  WORK --> LLM
```

SQLite and local account sessions support a self-contained development run. PostgreSQL, durable workers and runtime role permissions are exercised locally. Hosted service acceptance is tracked independently.

## Retrieval

```mermaid
flowchart LR
  F["Course sources"] --> OCR["Parse or OCR"]
  OCR --> P["Bounded passages + page locations"]
  P --> X["Language tokens and vector index"]
  U["Question and turn history"] --> R["Rewrite follow-up"]
  R --> H["V1 TF-IDF / Dense / Hybrid fusion / Reranking"]
  X --> H
  H --> C["Select numbered context"]
  C --> A["Generate from evidence"]
  A --> V["Validate references, numbers and claims"]
  V --> Q["Answer with sources or refuse"]
```

## Learning workflow

```mermaid
flowchart LR
  A["Confirm goal, schedule and time zone"] --> B["Persist run"]
  B --> C["Call retrieval and learning tools"]
  C --> D["Validate and checkpoint draft"]
  D --> E{"Human decision"}
  E -->|Approve| F["Save tasks"]
  E -->|Reject| R["Record decision"]
  F --> G["Practice, progress and preferences"]
  G --> H["Suggest replan from changed signals"]
  H --> B
  K["Restart"] --> J["Recover persisted run / decision"]
  J --> D
  J --> F
```

The recovery service can replay a previously recorded approval. A new or changed plan still requires an explicit decision. A process may retry a model request when termination happens before its result is checkpointed.

## Database

```mermaid
erDiagram
  USERS ||--o{ SESSIONS : authenticates
  USERS ||--o{ COURSES : owns
  COURSES ||--o{ DOCUMENTS : contains
  DOCUMENTS ||--o{ CHUNKS : splits
  DOCUMENTS ||--o| DOCUMENT_INDEX : indexes
  COURSES ||--o{ MESSAGES : stores
  COURSES ||--o{ AGENT_RUNS : admits
  AGENT_RUNS ||--o| AGENT_RECOVERY : schedules
  COURSES ||--o{ PLANS : reviews
  PLANS ||--o{ TASKS : writes
  COURSES ||--o{ ATTEMPTS : measures
  COURSES ||--o{ PRACTICE_REVIEWS : explains
  COURSES ||--o{ TRACES : records
  COURSES ||--o{ BENCHMARKS : evaluates
  BENCHMARKS ||--o{ BENCHMARK_GRADES : reviewed_by
```

LangGraph stores checkpoint state in its own saver tables. Agent run identifiers join execution history and approval records at the application layer. Deleting selected memory removes associated recoverable state from the active application. Provider call quotas count requests in PostgreSQL across the API and worker.
