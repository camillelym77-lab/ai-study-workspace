import os
import subprocess
import sys
from datetime import date, timedelta
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from study import ai, auth, db, indexing
from study.api import app


@pytest.fixture
def workspace(tmp_path, monkeypatch):
    monkeypatch.setattr(db, "DATA_DIR", tmp_path)
    monkeypatch.setattr(db, "POSTGRES", False)
    monkeypatch.setattr(ai, "API_KEY", "")
    monkeypatch.setattr(auth, "SUPABASE_AUTH", False)
    monkeypatch.setattr(auth, "SUPABASE_STORAGE", False)
    with TestClient(app) as client:
        assert client.post("/api/session/demo").status_code == 201
        course = client.get("/api/courses").json()[0]["id"]
        yield client, f"/api/courses/{course}"


def plan_payload():
    start = date.today()
    return {"goal": "Review hybrid search", "start": start.isoformat(),
            "deadline": (start + timedelta(days=4)).isoformat(), "minutes_per_day": 30}


def draft(client, path, query=""):
    response = client.post(path + "/plans" + query, json=plan_payload())
    assert response.status_code == 201, response.json()
    return response.json()


@pytest.mark.parametrize(("field", "invalid"), [
    ("goal", ""), ("goal", "   "), ("minutes_per_day", 0), ("minutes_per_day", 721),
    ("deadline", "2000-01-01"), ("deadline", "2100-01-01"), ("start", "invalid"),
], ids=["missing-goal", "blank-goal", "low-budget", "high-budget", "past-deadline", "far-deadline", "invalid-start"])
def test_agent_invalid_constraints(workspace, field, invalid):
    client, path = workspace
    payload = dict(plan_payload(), **{field: invalid})
    assert client.post(path + "/plans", json=payload).status_code == 422
    assert client.get(path).json()["tasks"] == []


@pytest.mark.parametrize(("action", "count"), [("approve", 4), ("reject", 0)], ids=["accept", "decline"])
def test_agent_approval_is_explicit(workspace, action, count):
    client, path = workspace
    plan = draft(client, path)
    assert client.get(path).json()["tasks"] == []
    endpoint = f"{path}/plans/{plan['id']}/decision"
    assert client.post(endpoint, json={"action": action}).status_code == 200
    assert client.post(endpoint, json={"action": action}).status_code == 409
    assert len(client.get(path).json()["tasks"]) == count


@pytest.mark.parametrize("mutation", ["past", "after-deadline", "daily-overflow", "empty"], ids=str)
def test_agent_rejects_invalid_overrides(workspace, mutation):
    client, path = workspace
    plan = draft(client, path)
    tasks = plan["payload"]["tasks"]
    if mutation == "past":
        tasks[0]["day"] = "2000-01-01"
    elif mutation == "after-deadline":
        tasks[0]["day"] = plan_payload()["deadline"]
    elif mutation == "daily-overflow":
        tasks[1]["day"] = tasks[0]["day"]
    else:
        tasks = []
    rejected = client.post(f"{path}/plans/{plan['id']}/decision", json={"action": "approve", "tasks": tasks})
    assert rejected.status_code == 422
    assert client.get(path).json()["tasks"] == []


def test_agent_refuses_replan_without_an_approved_parent(workspace):
    client, path = workspace
    assert client.post(path + "/plans?replan=true", json=plan_payload()).status_code == 409


def test_agent_refuses_stale_replan_after_another_approval(workspace):
    client, path = workspace

    def approve(plan):
        return client.post(f"{path}/plans/{plan['id']}/decision", json={"action": "approve"})

    assert approve(draft(client, path)).status_code == 200
    first = draft(client, path, "?replan=true")
    stale = draft(client, path, "?replan=true")
    assert approve(first).status_code == 200
    assert approve(stale).status_code == 409
    assert {task["plan_id"] for task in client.get(path).json()["tasks"]} == {first["id"]}


def test_agent_resumes_in_a_fresh_python_process(workspace, tmp_path):
    client, path = workspace
    plan = draft(client, path)
    env = {**os.environ, "STUDY_DATA_DIR": str(tmp_path), "DATABASE_URL": "",
           "STUDY_REQUIRE_DEPLOYMENT_CONFIG": "0",
           "STUDY_TEST_SESSION": client.cookies.get(auth.COOKIE),
           "STUDY_TEST_DECISION_PATH": f"{path}/plans/{plan['id']}/decision",
           "PYTHONPATH": str(Path(__file__).resolve().parents[1])}
    program = """
import os
from fastapi.testclient import TestClient
from study import auth
from study.api import app
with TestClient(app) as client:
    client.cookies.set(auth.COOKIE, os.environ["STUDY_TEST_SESSION"])
    response = client.post(os.environ["STUDY_TEST_DECISION_PATH"], json={"action":"approve"})
    assert response.status_code == 200, response.json()
"""
    subprocess.run([sys.executable, "-c", program], check=True, env=env, timeout=45)
    assert len(client.get(path).json()["tasks"]) == 4


def test_readiness_requires_worker_heartbeat(workspace, monkeypatch):
    client, _ = workspace
    monkeypatch.setenv("STUDY_READINESS_WORKER", "1")
    assert client.get("/api/ready").status_code == 503
    indexing.heartbeat()
    assert client.get("/api/ready").json() == {"status": "ready"}


def test_cross_origin_write_fails_closed(workspace, monkeypatch):
    from study import api
    client, _ = workspace
    monkeypatch.setattr(api, "WEB_ORIGINS", ["https://preview.example.com"])
    assert client.post("/api/courses", json={"name": "Study"}, headers={"Origin": "https://outside.example.com"}).status_code == 403
    assert client.post("/api/courses", json={"name": "Study"}, headers={"Origin": "https://preview.example.com"}).status_code == 201


def test_hosted_model_endpoints_require_remote_tls(monkeypatch):
    monkeypatch.setattr(ai, "EMBEDDING_DIMENSIONS", 768)
    monkeypatch.setattr(ai, "API_BASE", "http://127.0.0.1:7866/v1")
    monkeypatch.setattr(ai, "EMBEDDING_API_BASE", "https://models.example.com/embed/v1")
    with pytest.raises(RuntimeError, match="HTTPS"):
        ai.validate_remote_endpoints()
    monkeypatch.setattr(ai, "API_BASE", "https://models.example.com/chat/v1")
    monkeypatch.setattr(ai, "EMBEDDING_API_KEY", None)
    with pytest.raises(RuntimeError, match="own secret"):
        ai.validate_remote_endpoints()
    monkeypatch.setattr(ai, "EMBEDDING_API_KEY", "example-only")
    ai.validate_remote_endpoints()


def test_render_origin_cannot_bypass_preview_gateway(workspace, monkeypatch):
    from study import api
    client, _ = workspace
    monkeypatch.setattr(api, "PREVIEW_PROXY_KEY", "preview-gateway-fixture-value-example-only")
    assert client.get("/api/ready").status_code == 200
    assert client.get("/api/courses").status_code == 403
    assert client.get("/api/courses", headers={
        "X-Study-Preview-Key": "preview-gateway-fixture-value-example-only",
    }).status_code == 200


@pytest.mark.parametrize(("text", "expected"), [
    ("Review retrieval for the exam on 2026-12-17. I can study 30 minutes per day.",
     (None, "2026-12-17", "2026-12-17", 30, "UTC")),
    ("Start December 10; exam December 18; task due December 17; 1 hour 15 minutes each day; UTC+08:00",
     ("2026-12-10", "2026-12-18", "2026-12-17", 75, "UTC+08:00")),
    ("从2026年12月10日开始，12月18日考试，每天一个半小时，北京时间",
     ("2026-12-10", "2026-12-18", "2026-12-18", 90, "Asia/Shanghai")),
    ("12月18日前完成，明天开始，每天30分钟", ("2026-12-11", None, "2026-12-18", 30, "UTC")),
    ("Exam next Friday; 25 minutes daily.", (None, "2026-12-18", "2026-12-18", 25, "UTC")),
    ("下周一考试，每天半小时", (None, "2026-12-14", "2026-12-14", 30, "UTC")),
])
def test_planning_intent_dates_are_grounded(workspace, text, expected):
    client, path = workspace
    result = client.post(path + "/planning-intent", json={
        "goal": text, "start": "2026-12-10", "timezone": "UTC",
    }).json()
    assert not result["conflicts"] and not result["missing"]
    assert tuple(result[key] for key in ("start", "exam_date", "deadline", "minutes_per_day", "timezone")) == expected
    assert result["fields"]["deadline"]["evidence"] in text


@pytest.mark.parametrize("text", [
    "Exam December 16; deadline December 19; 30 minutes daily",
    "Deadline December 18 or December 19; 30 minutes daily",
    "任务截止到12月32日，每天半小时",
    "Deadline 12/11; 30 minutes daily",
    "Start December 19; exam December 18; 30 minutes daily",
])
def test_planning_intent_flags_conflicts(workspace, text):
    client, path = workspace
    result = client.post(path + "/planning-intent", json={"goal": text, "start": "2026-12-10"}).json()
    assert result["conflicts"]


def test_agent_run_request_and_approval_idempotency(workspace):
    client, path = workspace
    request_key = {"Idempotency-Key": "request-fixture-001"}
    first = client.post(path + "/plans", headers=request_key, json=plan_payload())
    assert first.status_code == 201
    plan_id = first.json()["id"]
    assert client.post(path + "/plans", headers=request_key, json=plan_payload()).json()["id"] == plan_id
    changed = dict(plan_payload(), goal="Review a different topic")
    assert client.post(path + "/plans", headers=request_key, json=changed).status_code == 409
    decision = f"{path}/plans/{plan_id}/decision"
    approval_key = {"Idempotency-Key": "decision-fixture-001"}
    for _ in range(2):
        assert client.post(decision, headers=approval_key, json={"action": "approve"}).status_code == 200
    view = client.get(path).json()
    assert len(view["tasks"]) == len(first.json()["payload"]["tasks"])
    assert [event["status"] for event in view["agent_runs"][0]["events"]] == [
        "queued", "running", "awaiting_approval", "deciding", "approved",
    ]
    assert client.post(decision, headers=approval_key, json={"action": "reject"}).status_code == 409


def test_erasure_removes_scoped_checkpoints_and_forbids_other_user(workspace):
    from study import checkpoints

    client, path = workspace
    course = path.rsplit("/", 1)[1]
    assert client.put(path + "/profile", json={"goal": "Owner history fixture"}).status_code == 200
    approved = draft(client, path)
    assert client.post(f"{path}/plans/{approved['id']}/decision", json={"action": "approve"}).status_code == 200
    pending = draft(client, path)
    with checkpoints.open_saver() as saver:
        assert any(saver.list({"configurable": {"thread_id": pending["id"]}}))
    with TestClient(app) as outsider:
        assert outsider.post("/api/session/demo").status_code == 201
        other = outsider.get("/api/courses").json()[0]["id"]
        other_plan = draft(outsider, f"/api/courses/{other}")
        assert outsider.delete(path + "/memory?scope=profile").status_code == 404
        assert outsider.post(f"{path}/plan-runs/{pending['id']}/resume").status_code == 404
    assert client.delete(path + "/memory?scope=profile").status_code == 204
    state = client.get(path).json()
    assert state["profile"] == {} and not state["agent_runs"]
    assert [row["id"] for row in state["plans"]] == [approved["id"]]
    assert len(state["tasks"]) == len(approved["payload"]["tasks"])
    assert "Owner history fixture" not in str(state)
    assert not any(row["kind"] in {"Learning plan", "Plan approval"} for row in client.get(path + "/traces").json())
    with checkpoints.open_saver() as saver:
        for prior in (pending, approved):
            assert not list(saver.list({"configurable": {"thread_id": prior["id"]}}))
        assert any(saver.list({"configurable": {"thread_id": other_plan["id"]}}))
    assert client.delete(f"/api/courses/{course}/memory?scope=planning").status_code == 204
    assert client.get(path).json()["tasks"] == []


def test_delete_conversation_turn_removes_its_dependent_history(workspace):
    client, path = workspace
    ids = []
    for question in ("What is hybrid search?", "How do citations work?", "Why does it matter?"):
        reply = client.post(path + "/ask", json={"question": question}).json()
        ids.append((reply["id"], reply["result"]["trace_id"]))
    assert client.delete(f"{path}/memory/messages/{ids[1][0]}").status_code == 204
    assert [row["id"] for row in client.get(path).json()["messages"]] == [ids[0][0]]
    assert [row["id"] for row in client.get(path + "/traces").json()] == [ids[0][1]]


def test_failed_plan_can_resume_the_same_run(workspace, monkeypatch):
    from study import learning

    client, path = workspace

    def unavailable(*args, **kwargs):
        raise RuntimeError("Synthetic transient failure")

    with monkeypatch.context() as scope:
        scope.setattr(learning, "build_plan", unavailable)
        assert client.post(path + "/plans", json=plan_payload()).status_code == 503
    state = client.get(path).json()
    [run] = state["agent_runs"]
    assert run["status"] == "failed" and not state["tasks"] and not state["plans"]
    recovered = client.post(f"{path}/plan-runs/{run['id']}/resume")
    assert recovered.status_code == 200
    assert recovered.json()["id"] == run["id"]
    assert client.get(path).json()["agent_runs"][0]["attempts"] == 2


def test_explicit_priorities_and_invalid_calendar_entries(workspace):
    from study import learning

    client, path = workspace
    intent = client.post(path + "/planning-intent", json={
        "goal": "每天30分钟，优先复习混合检索；12月18日考试。", "start": "2026-12-10",
    }).json()
    assert intent["priorities"] == [{"value": "混合检索", "source": "explicit", "evidence": "优先复习混合检索"}]
    bad = {"day": "2026-12-1a", "topic": "RAG", "minutes": 30, "title": "Review retrieval"}
    assert not learning.validate_constraints([bad], "2026-12-10", "2026-12-19", 30)["valid"]


def test_adaptive_recommendation_deduplicates_events_and_requires_approval(workspace):
    client, path = workspace
    initial = draft(client, path)
    assert client.post(f"{path}/plans/{initial['id']}/decision", json={"action": "approve"}).status_code == 200
    state = client.get(path).json()
    task = state["tasks"][0]["id"]
    assert client.patch(f"{path}/tasks/{task}", json={"done": True}).status_code == 200
    assert client.get(path).json()["recommendation"] is None
    assert client.put(path + "/profile", json={"goal": "Review retrieval for the updated exam",
                      "minutes_per_day": 20, "exam_date": plan_payload()["deadline"]}).status_code == 200
    first = client.get(path).json()["recommendation"]
    assert "Your available study time changed." in first["reasons"]
    assert client.post(path + "/documents", files={
        "files": ("Retrieval supplement.txt", b"Additional course material covering the retrieval workflow.")}).status_code == 201
    changed = client.get(path).json()["recommendation"]
    assert changed["key"] != first["key"]
    assert "1 new sources finished indexing." in changed["reasons"]
    payload = dict(plan_payload(), goal=changed["goal"], minutes_per_day=changed["minutes_per_day"])
    endpoint = path + "/plans?replan=true&recommendation=" + changed["key"]
    proposal = client.post(endpoint, json=payload)
    assert proposal.status_code == 201
    plan = proposal.json()
    assert plan["payload"]["replan_reasons"] == changed["reasons"]
    assert plan["payload"]["replaces"]
    assert client.post(endpoint, json=payload).json()["id"] == plan["id"]
    assert {item["plan_id"] for item in client.get(path).json()["tasks"]} == {initial["id"]}
    assert client.post(f"{path}/plans/{plan['id']}/decision", json={"action": "approve"}).status_code == 200
    assert next(item for item in client.get(path).json()["tasks"] if item["id"] == task)["done"] == 1


def test_recovery_queue_reopens_work_under_the_owner_scope(workspace, monkeypatch):
    from study import agent_runs, learning

    client, path = workspace
    with monkeypatch.context() as scope:
        scope.setattr(learning, "build_plan", lambda *args, **kwargs: (_ for _ in ()).throw(RuntimeError("interruption")))
        assert client.post(path + "/plans", json=plan_payload()).status_code == 503
    with db.connection() as conn:
        db.run(conn, "UPDATE agent_recovery SET available=0")
    assert agent_runs.recover_one(lambda *args: None)
    state = client.get(path).json()
    assert state["plans"][0]["status"] == "pending"
    assert state["tasks"] == []
    with db.connection() as conn:
        assert db.many(conn, "SELECT * FROM agent_recovery") == []
