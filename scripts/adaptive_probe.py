"""Exercise real model planning and feedback-driven replanning in a disposable course."""
from datetime import date, timedelta
import json
from pathlib import Path
import sys

from fastapi.testclient import TestClient

from study import ai, db
from study.api import app

assert ai.API_KEY and ai.CHAT_MODEL == "qwen3-0.6b-q4"


def checked(response):
    response.raise_for_status()
    return response.json() if response.content else None


with TestClient(app) as client:
    checked(client.post("/api/session/demo"))
    course_id = checked(client.get("/api/courses"))[0]["id"]
    path = f"/api/courses/{course_id}"
    today = date.today()
    deadline = (today + timedelta(days=7)).isoformat()
    draft_input = {"goal": "Review hybrid search and source citations", "start": today.isoformat(),
                   "deadline": deadline, "minutes_per_day": 30}
    initial = checked(client.post(path + "/plans", json=draft_input))
    assert not checked(client.get(path))["tasks"]
    checked(client.post(f"{path}/plans/{initial['id']}/decision", json={"action": "approve"}))
    task = checked(client.get(path))["tasks"][0]["id"]
    checked(client.patch(f"{path}/tasks/{task}", json={"done": True}))
    quiz = checked(client.post(path + "/quizzes", json={"topic": "Hybrid search"}))
    with db.connection() as conn:
        raw_quiz = db.one(conn, "SELECT payload FROM quizzes WHERE course_id=? AND id=?", (course_id, quiz["id"]))
    correct = json.loads(raw_quiz["payload"])["answer"]
    incorrect = next(option for option in quiz["options"] if option != correct)
    assert not checked(client.post(f"{path}/quizzes/{quiz['id']}/answer", json={"choice": incorrect}))["correct"]
    checked(client.put(path + "/profile", json={"goal": "Reinforce retrieval after the quiz",
                                               "minutes_per_day": 20, "exam_date": deadline}))
    checked(client.post(path + "/documents", files={
        "files": ("New lesson.txt", "Hybrid search combines keyword evidence and dense vectors. 混合检索结合词项与向量。".encode()),
    }))
    state = checked(client.get(path))
    suggestion = state["recommendation"]
    assert suggestion and len(suggestion["reasons"]) >= 3
    payload = {key: suggestion[key] for key in ("goal", "start", "deadline", "minutes_per_day", "priorities")}
    propose_url = path + "/plans?replan=true&recommendation=" + suggestion["key"]
    proposal = checked(client.post(propose_url, json=payload))
    assert checked(client.post(propose_url, json=payload))["id"] == proposal["id"]
    assert all(item["plan_id"] == initial["id"] for item in checked(client.get(path))["tasks"])
    checked(client.post(f"{path}/plans/{proposal['id']}/decision", json={"action": "approve"}))
    final = checked(client.get(path))
    assert next(item for item in final["tasks"] if item["id"] == task)["done"]
    assert final["recommendation"] is None
    trace = next(item["payload"] for item in checked(client.get(path + "/traces"))
                 if item["id"] == proposal["payload"]["trace_id"])
    output = {
        "model": ai.CHAT_MODEL, "embeddings": ai.EMBEDDING_MODEL, "initial_mode": initial["payload"]["mode"],
        "replan_mode": proposal["payload"]["mode"], "reasons": suggestion["reasons"],
        "measured_mastery": final["mastery"], "review_schedule": final["practice"]["schedule"],
        "completed_task_preserved": True, "duplicate_draft_reused": True, "approved_only": True,
        "replan_run_id": trace["run_id"], "replan_trace_tokens": trace["tokens"],
        "replaced_unfinished": len(proposal["payload"]["replaces"]),
    }
Path(sys.argv[1]).write_text(json.dumps(output, ensure_ascii=False, indent=2) + "\n")
