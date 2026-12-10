import os
from datetime import date, timedelta
from uuid import uuid4

import psycopg
import pytest
from fastapi.testclient import TestClient
from psycopg import sql
from psycopg.conninfo import make_conninfo

from study import ai, auth, checkpoints, db, indexing
from study.api import app

POSTGRES_URL = os.getenv("STUDY_TEST_POSTGRES")


@pytest.mark.skipif(not POSTGRES_URL, reason="set STUDY_TEST_POSTGRES to exercise PostgreSQL and pgvector")
def test_pgvector_query_and_tenant_isolation(monkeypatch):
    schema = "test_study_" + uuid4().hex
    role = "runtime_" + uuid4().hex
    with psycopg.connect(POSTGRES_URL, autocommit=True) as admin:
        admin.execute("CREATE EXTENSION IF NOT EXISTS vector WITH SCHEMA public")
        admin.execute(sql.SQL("CREATE SCHEMA {}").format(sql.Identifier(schema)))
        admin.execute(sql.SQL("CREATE ROLE {} NOLOGIN NOBYPASSRLS").format(sql.Identifier(role)))
        try:
            monkeypatch.setattr(db, "DATABASE_URL",
                                make_conninfo(POSTGRES_URL, options=f"-c search_path={schema},public"))
            monkeypatch.setattr(db, "POSTGRES", True)
            monkeypatch.setenv("STUDY_AUTO_MIGRATE", "1")
            monkeypatch.setenv("STUDY_ASYNC_INGEST", "1")
            monkeypatch.setattr(ai, "API_KEY", "mock-adapter-test-only")
            monkeypatch.setattr(auth, "SUPABASE_STORAGE", False)

            def stub_model(endpoint, body):
                assert endpoint == "embeddings"
                return {"data": [
                    {"index": index, "embedding": [1, 0] if "hybrid" in item.lower() else [0, 1]}
                    for index, item in enumerate(body["input"])
                ], "usage": {"prompt_tokens": len(body["input"])}}

            monkeypatch.setattr(ai, "request_model", stub_model)
            with TestClient(app) as client:
                assert client.get("/api/health").json()["database"] == "postgres+pgvector"
                assert client.post("/api/session/demo").status_code == 201
                course = client.get("/api/courses").json()[0]["id"]
                for _ in range(4):
                    assert indexing.run_one()
                with db.connection() as conn:
                    citations, engine = ai.retrieve(conn, course, "How does hybrid search work?", "dense")
                    assert engine == ai.EMBEDDING_MODEL
                    assert citations[0]["document"] == "Retrieval & Grounding.txt"
                    assert citations[0]["score"] == pytest.approx(1.0)
                    count = db.one(conn, "SELECT COUNT(*) AS count FROM chunks WHERE embedding IS NOT NULL")
                    assert count["count"] == 4
                with TestClient(app) as other:
                    assert other.post("/api/session/demo").status_code == 201
                    assert other.get(f"/api/courses/{course}").status_code == 404
                with db.connection() as conn:
                    table_names = sql.SQL(", ").join(
                        sql.Identifier(schema, table) for table in ("courses", "documents", "chunks", "agent_runs")
                    )
                    conn.execute(sql.SQL("GRANT USAGE ON SCHEMA {} TO {}").format(
                        sql.Identifier(schema), sql.Identifier(role)))
                    conn.execute(sql.SQL("GRANT SELECT ON {} TO {}").format(table_names, sql.Identifier(role)))
                    actor = db.one(conn, "SELECT user_id FROM courses WHERE id=?", (course,))["user_id"]
                    conn.execute(sql.SQL("SET LOCAL ROLE {}").format(sql.Identifier(role)))
                    assert db.many(conn, "SELECT id FROM chunks") == []
                    auth.set_actor(conn, actor)
                    assert db.one(conn, "SELECT COUNT(*) AS count FROM chunks")["count"] == 4
                    auth.set_actor(conn, "non-owner")
                    assert db.many(conn, "SELECT id FROM documents") == []
                monkeypatch.setattr(ai, "API_KEY", "")
                path = f"/api/courses/{course}"
                start = date.today()
                plan = client.post(path + "/plans", json={
                    "goal": "Review retrieval", "start": start.isoformat(),
                    "deadline": (start + timedelta(days=2)).isoformat(), "minutes_per_day": 25,
                })
                assert plan.status_code == 201
                assert plan.json()["payload"]["checkpoint"]
                assert client.get(path).json()["tasks"] == []
                plan_id = plan.json()["id"]
                decision = path + f"/plans/{plan_id}/decision"
                assert client.post(decision, json={"action": "approve"}).status_code == 200
                assert len(client.get(path).json()["tasks"]) == 2
                assert client.post(decision, json={"action": "approve"}).status_code == 409
                with db.connection() as conn:
                    conn.execute(sql.SQL("SET LOCAL ROLE {}").format(sql.Identifier(role)))
                    assert db.many(conn, "SELECT id FROM agent_runs") == []
                    auth.set_actor(conn, actor)
                    assert db.one(conn, "SELECT id FROM agent_runs")["id"] == plan_id
                    auth.set_actor(conn, "non-owner")
                    assert db.many(conn, "SELECT id FROM agent_runs") == []
                assert client.delete(path + "/memory?scope=planning").status_code == 204
                with checkpoints.open_saver() as saver:
                    assert not list(saver.list({"configurable": {"thread_id": plan_id}}))
                monkeypatch.setenv("STUDY_PROVIDER_DAILY_CALLS", "2")
                ai.reserve_provider_call()
                ai.reserve_provider_call()
                with pytest.raises(ai.ModelError, match="daily inference limit"):
                    ai.reserve_provider_call()
                with db.connection() as conn:
                    assert db.one(conn, "SELECT calls FROM provider_budget")["calls"] == 2

        finally:
            admin.execute(sql.SQL("DROP SCHEMA {} CASCADE").format(sql.Identifier(schema)))
            admin.execute(sql.SQL("DROP ROLE {}").format(sql.Identifier(role)))
