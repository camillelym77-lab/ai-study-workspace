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
