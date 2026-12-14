import io
import os
import shutil
import sqlite3
from uuid import uuid4

import psycopg
import pymupdf
import pytest
from fastapi.testclient import TestClient
from PIL import Image, ImageDraw, ImageFont
from psycopg import sql
from psycopg.conninfo import make_conninfo

from study import ai, auth, db, indexing
from study.api import app, insert_course, insert_document


@pytest.fixture
def index_database(request, tmp_path, monkeypatch):
    monkeypatch.setattr(db, "DATA_DIR", tmp_path)
    monkeypatch.setattr(db, "POSTGRES", request.param == "postgres")
    if not db.POSTGRES:
        yield
        return

    postgres_url = os.getenv("STUDY_TEST_POSTGRES")
    if not postgres_url:
        pytest.skip("set STUDY_TEST_POSTGRES to exercise the PostgreSQL migration")
    schema_name = "test_document_index_" + uuid4().hex
    schema = sql.Identifier(schema_name)
    with psycopg.connect(postgres_url, autocommit=True) as admin:
        admin.execute("CREATE EXTENSION IF NOT EXISTS vector WITH SCHEMA public")
        admin.execute(sql.SQL("CREATE SCHEMA {}").format(schema))
        monkeypatch.setattr(db, "DATABASE_URL", make_conninfo(
            postgres_url, options=f"-c search_path={schema_name},public"))
        try:
            yield
        finally:
            admin.execute(sql.SQL("DROP SCHEMA {} CASCADE").format(schema))


@pytest.mark.parametrize("index_database", ["postgres", "sqlite"], indirect=True)
@pytest.mark.parametrize("legacy_version", ["0002", "0008"])
def test_index_migration_preserves_legacy_rows_and_the_status_check(index_database, legacy_version, monkeypatch):
    historical = [pair for pair in db.migrations() if pair[0].stem[:4] <= legacy_version]
    with monkeypatch.context() as legacy:
        legacy.setattr(db, "migrations", lambda: iter(historical))
        with db.connection() as conn:
            db.migrate(conn)
            user_id = db.uid()
            db.run(conn, "INSERT INTO users VALUES (?, ?, ?, ?, ?, ?)", (user_id, None, None, 1, 60, db.now()))
            course = insert_course(conn, user_id, "Legacy indexing")
            documents_by_status = {}
            for status in ("queued", "processing", "indexed", "failed"):
                document = insert_document(conn, course, f"{status}.pdf", "application/pdf", b"legacy", [])
                documents_by_status[status] = document
                indexing.enqueue(conn, document, b"legacy", "eng", 500)
                db.run(conn, """UPDATE document_index SET status=?, attempts=?, lease=?, lease_until=?,
                               available=?, error=? WHERE document_id=?""",
                       (status, int(status != "queued"), "old-lease" if status == "processing" else None,
                        123 if status == "processing" else None, 20, "Old warning" if status == "failed" else None,
                        document))
            before = db.many(conn, "SELECT * FROM document_index ORDER BY document_id")

    target = documents_by_status["processing"]
    violation = psycopg.errors.CheckViolation if db.POSTGRES else sqlite3.IntegrityError
    with pytest.raises(violation) as rejected, db.connection() as conn:
        db.run(conn, "UPDATE document_index SET status='partial' WHERE document_id=?", (target,))
    if db.POSTGRES:
        assert rejected.value.diag.constraint_name == "document_index_status_check"

    with db.connection() as conn:
        db.migrate(conn)
        assert db.many(conn, "SELECT * FROM document_index ORDER BY document_id") == before
        if db.POSTGRES:
            assert db.one(conn, "SELECT relrowsecurity, relforcerowsecurity FROM pg_class "
                          "WHERE oid='document_index'::regclass") == {"relrowsecurity": True, "relforcerowsecurity": True}
            assert db.one(conn, "SELECT to_regclass('document_index_queue') IS NOT NULL AS present")["present"]
        else:
            assert any(index["name"] == "document_index_queue" for index in db.many(conn, "PRAGMA index_list(document_index)"))
        db.run(conn, "UPDATE document_index SET status='partial' WHERE document_id=?", (target,))

    with db.connection() as conn:
        db.migrate(conn)
        assert db.one(conn, "SELECT status FROM document_index WHERE document_id=?", (target,))["status"] == "partial"
        assert db.one(conn, "SELECT COUNT(*) AS total FROM schema_migrations "
                      "WHERE version='0009_document_index_partial'")["total"] == 1
        db.run(conn, "DELETE FROM documents WHERE id=?", (target,))
        assert db.one(conn, "SELECT status FROM document_index WHERE document_id=?", (target,)) is None

    with pytest.raises(violation), db.connection() as conn:
        db.run(conn, "UPDATE document_index SET status='invalid' WHERE document_id=?",
               (documents_by_status["queued"],))


def scanned_pdf(readable_pages):
    with pymupdf.open() as pdf:
        for readable in readable_pages:
            image = Image.new("RGB", (1000, 700), "white")
            if readable:
                ImageDraw.Draw(image).text((35, 220), "Basalt formation occurs when lava cools.",
                                           fill="black", font=ImageFont.load_default(size=42))
            stream = io.BytesIO()
            image.save(stream, format="PNG")
            page = pdf.new_page(width=600, height=420)
            page.insert_image(page.rect, stream=stream.getvalue())
        return pdf.tobytes()


@pytest.mark.skipif(not shutil.which("tesseract"), reason="Tesseract is required for real OCR")
@pytest.mark.parametrize("index_database", ["postgres"], indirect=True)
@pytest.mark.parametrize(("readable_pages", "expected"), [
    pytest.param((True,), "indexed", id="complete"),
    pytest.param((False, True), "partial", id="partial"),
    pytest.param((False, False), "failed", id="unreadable"),
])
def test_fresh_postgres_worker_indexes_scanned_pdf(index_database, monkeypatch, readable_pages, expected):
    monkeypatch.setenv("STUDY_AUTO_MIGRATE", "1")
    monkeypatch.setenv("STUDY_ASYNC_INGEST", "1")
    monkeypatch.setenv("STUDY_AUTO_RESUME", "0")
    monkeypatch.setattr(auth, "SUPABASE_AUTH", False)
    monkeypatch.setattr(auth, "SUPABASE_STORAGE", False)
    monkeypatch.setattr(ai, "API_KEY", "test-embeddings-only")
    monkeypatch.setattr(ai, "EMBEDDING_DIMENSIONS", 2)
    observed = []

    def stub_provider(endpoint, body):
        assert endpoint == "embeddings"
        with db.connection() as conn:
            observed.append(db.one(conn, "SELECT status,attempts FROM document_index WHERE document_id=?", (document_id,)))
        return {"data": [{"index": i, "embedding": [1, 0]} for i, _ in enumerate(body["input"])]}

    monkeypatch.setattr(ai, "request_model", stub_provider)
    with TestClient(app) as client:
        with db.connection() as conn:
            revisions = db.many(conn, "SELECT version FROM schema_migrations ORDER BY version")
            assert [row["version"] for row in revisions] == [path.stem for path, _ in db.migrations()]
        assert client.post("/api/session/demo").status_code == 201
        course = client.post("/api/courses", json={"name": "Scanned PDF OCR"}).json()["id"]
        workspace = f"/api/courses/{course}"
        raw = scanned_pdf(readable_pages)
        response = client.post(workspace + "/documents", files={"files": ("geology.pdf", raw, "application/pdf")})
        assert response.status_code == 201
        [upload] = response.json()["documents"]
        assert upload["status"] == "queued"
        document_id = upload["id"]
        assert indexing.run_one(document_id)
        assert not indexing.run_one(document_id)

        item = workspace + "/documents/" + document_id
        assert client.get(item + "/original").content == raw
        passages = client.get(item).json()["passages"]
        view = client.get(workspace).json()["documents"][0]
        with db.connection() as conn:
            job = db.one(conn, "SELECT status,attempts,lease,lease_until,error FROM document_index WHERE document_id=?",
                         (document_id,))
        assert view["status"] == job["status"] == expected
        assert job["attempts"] == 1 and job["lease"] is None and job["lease_until"] is None

        if expected == "failed":
            assert passages == observed == []
            assert "Page 1:" in job["error"] and "Page 2:" in job["error"]
            assert client.post(item + "/retry").status_code == 202
            assert client.get(workspace).json()["documents"][0]["status"] == "queued"
            assert indexing.run_one(document_id)
            assert client.get(workspace).json()["documents"][0]["status"] == "failed"
            assert observed == []
            return

        [source] = passages
        assert observed == [{"status": "processing", "attempts": 1}]
        assert "Basalt formation" in source["text"]
        if expected == "indexed":
            assert source["location"] == "Page 1" and job["error"] is None
            return

        assert source["location"] == "Page 2" and "Page 1:" in job["error"]
        question = "When does basalt formation occur?"
        with db.connection() as conn:
            ranked, engine = ai.retrieve(conn, course, question, "dense")
        assert engine == ai.EMBEDDING_MODEL and ranked[0]["id"] == source["id"]
        reply = client.post(workspace + "/ask", json={"question": question, "strategy": "tfidf"})
        assert reply.status_code == 200
        assert reply.json()["result"]["citations"][0]["id"] == source["id"]

        assert client.post(item + "/reindex").status_code == 202
        assert client.get(workspace).json()["documents"][0]["status"] == "queued"
        assert indexing.run_one(document_id)
        assert client.get(workspace).json()["documents"][0]["status"] == "partial"
        assert client.get(item).json()["passages"] == passages
