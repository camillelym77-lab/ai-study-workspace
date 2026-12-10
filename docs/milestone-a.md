# Milestone A · Planning, recovery and memory

## Constraint extraction and confirmation

Enter a study goal in Chinese or English in **Learning agent**. The form shows the exam date, task deadline, study start, daily minutes and time zone separately. Expand **Where the details came from** to see the source text, relative date resolution, dates derived from the exam, and the browser time zone. Review the date and time inputs before generating a draft. Ambiguous numeric dates and competing deadlines need confirmation. Relative dates are resolved against the reference day shown in the form.

The goal text and explicitly stated priorities are retained. Qwen adds editable priority suggestions. Date parsing does not depend on a model response. The planning workflow independently checks real calendar dates, the exclusive deadline and total minutes on each scheduled day.

## Recovery and idempotency

```mermaid
flowchart LR
    Form["Confirmed goal and dates"] --> Admission["Persist run and request key"]
    Admission --> Tools["Load context and execute course tools"]
    Tools --> Draft["Persist tool output and validate draft"]
    Draft --> Review["Pause for human approval"]
    Review --> Saved["Persist expressed decision"]
    Saved --> Apply["Resume graph and save tasks once"]
    Tools -. "Restart and resume" .-> Tools
    Saved -. "Restart and replay saved decision" .-> Apply
```

After a disconnect or API restart, open **Learning agent** and choose **Resume planning** or **Resume saved decision** for that Run ID. The owner can safely retry a failed run. LangGraph writes each completed node synchronously. A persisted tool result is reused on resume. If termination happens before a node result is recorded, the uncommitted node may run again. A remote model request itself cannot be committed together with the local checkpoint.

API callers can set `Idempotency-Key` on draft and decision requests. Retry the same payload with the same key. Changed payloads using an existing key return 409. A pending approval never writes tasks. The approved decision and task writes can be recovered after a restart. **Planning runs** shows state, attempts and attempt IDs. **Execution traces** links model and approval steps to the Run ID.

## Course memory

In **Practice & progress → Memory controls**, choose the records to remove. Clearing profile or practice data also removes recoverable planning checkpoints, duplicated planning history and pending drafts. Approved tasks remain unless **Plan history and approved tasks** is selected. In chat, **Delete from here** clears the chosen turn and subsequent turns that may refer to it, along with their recorded traces. Logical deletion applies to the active application and does not rewrite old exports, database backups, or provider retention.

## Reproduction and verification

- 58 SQLite and PostgreSQL/pgvector backend checks cover date extraction, constraints, approvals, retries, tenant isolation and scoped checkpoint erasure. Four browser checks passed against a built frontend with the protected gateway configuration.
- The [real-model process probe](../evaluation/agent-milestone-a.json) records Qwen and Nomic calls. It sends SIGKILL after a completed retrieval checkpoint and after a persisted approval checkpoint, before tasks are written. New API processes resume both requests. The probe verifies one recorded retrieval, one task write per approved item, request replay, and erasure of the saved run.
- For a new Supabase environment, apply migration `0006_agent_runs` and refresh runtime grants and Data API revocations in the order documented in the [cloud checklist](cloud-preview.md). The local PostgreSQL result covers the application and RLS. Supabase Auth, hosted Storage and Render runtime recovery still need protected Preview verification.
