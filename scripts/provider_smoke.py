"""Run an isolated, real provider smoke test against the configured API endpoint."""
import argparse
import json
from datetime import date, timedelta
from pathlib import Path

from fastapi.testclient import TestClient

from study import ai, db, indexing
from study.api import app


def checked(response):
    response.raise_for_status()
    return response.json() if response.content else None


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--embedding-only", action="store_true")
    parser.add_argument("--require-llm", action="store_true",
                        help="fail unless grounded LLM output, an LLM draft, and a validated model tool call were observed")
    options = parser.parse_args()
    if options.embedding_only and options.require_llm:
        parser.error("Choose either an embedding-only check or a full LLM acceptance check")
    if not ai.API_KEY or not indexing.enabled():
        parser.error("Configure the model adapter and set STUDY_ASYNC_INGEST=1 before running")
    with TestClient(app) as client:
        checked(client.post("/api/session/demo"))
        course = checked(client.get("/api/courses"))[0]["id"]
        path = f"/api/courses/{course}"
        for _ in range(4):
            assert indexing.run_one(), "No queued sample document"
        indexed = checked(client.get(path))["documents"]
        assert len(indexed) == 4 and all(row["status"] == "indexed" for row in indexed), indexed
        with db.connection() as conn:
            rows = db.many(conn, """SELECT embedding_json, embedding_model FROM chunks c JOIN documents d
                                     ON d.id = c.document_id WHERE d.course_id = ?""", (course,))
        assert rows and all(row["embedding_model"] == ai.EMBEDDING_MODEL for row in rows)
        result = {"embedding_model": ai.EMBEDDING_MODEL, "indexed_documents": len(indexed),
                  "embedded_passages": len(rows), "embedding_dimensions": len(json.loads(rows[0]["embedding_json"]))}
        if not options.embedding_only:
            question = "Quote the source sentence that explains what hybrid search combines."
            message = checked(client.post(path + "/ask", json={"question": question, "strategy": "hybrid"}))
            answer = message["result"]
            result.update(chat_model=ai.CHAT_MODEL, reply_mode=answer["mode"], answer=answer["answer"],
                          citations=[{"document": item["document"], "location": item["location"]}
                                     for item in answer["citations"]])
            start = date.today()
            draft = checked(client.post(path + "/plans", json={
                "goal": "Look up hybrid search in my course sources, then plan two review sessions", "start": start.isoformat(),
                "deadline": (start + timedelta(days=2)).isoformat(), "minutes_per_day": 30,
            }))
            before = len(checked(client.get(path))["tasks"])
            endpoint = path + f"/plans/{draft['id']}/decision"
            checked(client.post(endpoint, json={"action": "approve"}))
            after = len(checked(client.get(path))["tasks"])
            duplicate = client.post(endpoint, json={"action": "approve"}).status_code
            assert before == 0 and after > 0 and duplicate == 409
            traces = checked(client.get(path + "/traces"))
            result.update(plan_mode=draft["payload"]["mode"], tasks_before_approval=before,
                          tasks_after_approval=after, duplicate_approval_status=duplicate,
                          model_calls=[step for trace in traces for step in trace["payload"]["steps"]
                                       if step["name"] in {"Model call", "Model tool request",
                                                           "Groundedness verification", "retrieve_documents",
                                                           "Resume approval checkpoint", "save_tasks"}])
        options.output.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n")
        print(json.dumps(result, ensure_ascii=False))
        if options.require_llm and (
            result["reply_mode"] != "llm" or not result["citations"] or result["plan_mode"] != "llm"
            or not any(step["name"] == "Model tool request" and step["status"] == "validated"
                       for step in result["model_calls"])
            or not any(step["name"] == "retrieve_documents" and step["status"] == "completed"
                       for step in result["model_calls"])
            or not any(step["name"] == "Groundedness verification" and step["status"] == "completed"
                       for step in result["model_calls"])
        ):
            raise SystemExit("The run did not meet the live LLM acceptance criteria; see its captured evidence")


if __name__ == "__main__":
    main()
