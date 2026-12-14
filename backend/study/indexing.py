import hashlib
import os
import logging
from threading import Thread, Event
import time

from . import ai, auth, benchmark_worker, db, documents

MAX_ATTEMPTS = 3
LEASE_SECONDS = 300


def enabled():
    return os.getenv("STUDY_ASYNC_INGEST", "1" if db.POSTGRES else "0") == "1"


def enqueue(conn, document_id, data, language, passage_limit):
    db.run(conn, """INSERT INTO document_index
                   (document_id,language,sha256,passage_limit,status)
                   VALUES (?,?,?,?,'queued')""",
           (document_id, language, hashlib.sha256(data).hexdigest(), passage_limit))


def requeue(conn, document, language, passage_limit):
    if document["sha256"]:
        return db.run(conn, """UPDATE document_index SET status='queued', attempts=0, available=0, error=NULL,
                              language=COALESCE(?, language) WHERE document_id=?
                              AND status IN ('indexed','failed','partial')""", (language, document["id"])).rowcount
    original = (auth.read_file(document["storage_key"]) if document["storage_key"]
                else bytes(document["original"]))
    return db.run(conn, """INSERT INTO document_index (document_id,language,sha256,passage_limit,status)
                          VALUES (?,?,?,?,'queued') ON CONFLICT(document_id) DO NOTHING""",
                  (document["id"], language or "eng", hashlib.sha256(original).hexdigest(), passage_limit)).rowcount


def claim(conn, timestamp, document_id=None):
    if not db.POSTGRES:
        db.run(conn, "BEGIN IMMEDIATE")
    db.run(conn, """UPDATE document_index SET status='failed', lease=NULL, lease_until=NULL,
                   error='Indexing worker stopped before finishing'
                   WHERE status='processing' AND lease_until<=? AND attempts>=?""",
           (timestamp, MAX_ATTEMPTS))
    lock = " FOR UPDATE SKIP LOCKED" if db.POSTGRES else ""
    scope = " AND document_id=?" if document_id else ""
    parameters = (MAX_ATTEMPTS, timestamp, timestamp, document_id) if document_id else (MAX_ATTEMPTS, timestamp, timestamp)
    job = db.one(conn, """SELECT document_id,language,sha256,passage_limit,attempts FROM document_index
                         WHERE attempts<? AND ((status='queued' AND available<=?)
                             OR (status='processing' AND lease_until<=?))
                         """ + scope + " ORDER BY available,document_id LIMIT 1" + lock, parameters)
    if not job:
        return None
    job.update(lease=db.uid(), attempts=job["attempts"] + 1)
    db.run(conn, """UPDATE document_index SET status='processing', attempts=?, lease=?,
                   lease_until=?, error=NULL WHERE document_id=?""",
           (job["attempts"], job["lease"], timestamp + LEASE_SECONDS, job["document_id"]))
    return job


def finish(conn, job, document, passages, vectors, warnings=()):
    touched = db.run(conn, """UPDATE document_index SET status=?, lease=NULL, lease_until=NULL, error=?
                             WHERE document_id=? AND lease=? AND status='processing'""",
                     ("partial" if warnings else "indexed", " ".join(warnings[:3]) or None, job["document_id"], job["lease"]))
    if not touched.rowcount:
        return
    if db.POSTGRES:
        db.run(conn, "SELECT pg_advisory_xact_lock(hashtextextended(?, 6241))", (document["course_id"],))
    count = db.one(conn, """SELECT COUNT(*) AS passages FROM chunks c JOIN documents d ON d.id=c.document_id
                            WHERE d.course_id=? AND d.id<>?""",
                   (document["course_id"], job["document_id"]))
    if count["passages"] + len(passages) > job["passage_limit"]:
        raise ValueError("This file would exceed the course passage limit")
    existing = {(row["location"], row["text"]): row["id"] for row in db.many(
        conn, "SELECT id,location,text FROM chunks WHERE document_id=? ORDER BY position DESC", (job["document_id"],))}
    db.run(conn, "DELETE FROM chunks WHERE document_id=?", (job["document_id"],))
    for position, (location, text) in enumerate(passages, 1):
        chunk_id = existing.pop((location, text), None) or db.uid()
        embedding = db.encode(vectors[position - 1]) if vectors is not None else None
        db.run(conn, """INSERT INTO chunks (id,document_id,location,position,text,embedding_json,embedding_model)
                        VALUES (?,?,?,?,?,?,?)""",
               (chunk_id, job["document_id"], location, position, text, embedding,
                ai.EMBEDDING_MODEL if embedding is not None else None))
        if db.POSTGRES and embedding is not None:
            db.run(conn, "UPDATE chunks SET embedding=?::vector WHERE id=?", (embedding, chunk_id))


def fail(conn, job, error):
    retry = isinstance(error, ai.ModelError) and job["attempts"] < MAX_ATTEMPTS
    if isinstance(error, ai.ModelError):
        message = "Embedding provider unavailable"
    else:
        message = str(error) if isinstance(error, ValueError) else "Document indexing failed"
    db.run(conn, """UPDATE document_index SET status=?, error=?, available=?, lease=NULL, lease_until=NULL
                    WHERE document_id=? AND lease=?""",
           ("queued" if retry else "failed", message, int(time.time()) + 2 ** job["attempts"],
            job["document_id"], job["lease"]))


def run_one(document_id=None):
    with db.connection() as conn:
        job = claim(conn, int(time.time()), document_id)
    if job is None:
        return False
    try:
        with db.connection() as conn:
            document = db.one(conn, "SELECT * FROM documents WHERE id=?", (job["document_id"],))
        if document is None:
            return True
        data = (auth.read_file(document["storage_key"]) if document["storage_key"]
                else bytes(document["original"]))
        if hashlib.sha256(data).hexdigest() != job["sha256"]:
            raise ValueError("Stored file failed the integrity check")
        _, passages, warnings = documents.extract_detailed(document["name"], data, job["language"])
        vectors = ai.embeddings([text for _, text in passages]) if ai.API_KEY else None
        if db.POSTGRES and vectors is None:
            raise ai.ModelError("An embedding provider is required for PostgreSQL indexing")
        with db.connection() as conn:
            finish(conn, job, document, passages, vectors, warnings)
    except Exception as error:
        with db.connection() as conn:
            fail(conn, job, error)
    return True


def heartbeat():
    with db.connection() as conn:
        db.run(conn, """INSERT INTO worker_readiness (name,heartbeat) VALUES ('ingestion',?)
                        ON CONFLICT(name) DO UPDATE SET heartbeat=excluded.heartbeat""", (int(time.time()),))


def run_heartbeat(stop):
    while not stop.is_set():
        try:
            heartbeat()
        except Exception:
            logging.warning("Worker readiness heartbeat failed")
        stop.wait(10)


def run_benchmarks(stop):
    while not stop.is_set():
        try:
            if benchmark_worker.run_one():
                continue
        except Exception:
            logging.warning("Benchmark queue polling failed")
        stop.wait(1)


def main():
    if os.getenv("STUDY_WORKER_DATABASE_URL"):
        db.DATABASE_URL = os.environ["STUDY_WORKER_DATABASE_URL"]
        db.POSTGRES = True
    db.open_pool()
    stop = Event()
    monitor = None
    evaluator = None
    try:
        db.assert_runtime_role("studypilot_worker")
        db.initialize()
        if os.getenv("STUDY_REQUIRE_DEPLOYMENT_CONFIG") == "1":
            if not (ai.API_KEY and auth.SUPABASE_STORAGE):
                raise RuntimeError("Configure hosted models and private Storage access for the worker")
            ai.validate_remote_endpoints()
        heartbeat()
        monitor = Thread(target=run_heartbeat, args=(stop,), daemon=True)
        monitor.start()
        evaluator = Thread(target=run_benchmarks, args=(stop,), daemon=True)
        evaluator.start()
        while True:
            if not run_one():
                time.sleep(1)
    finally:
        stop.set()
        if monitor is not None:
            monitor.join(timeout=10)
        if evaluator is not None:
            evaluator.join(timeout=10)
        db.close_pool()


if __name__ == "__main__":
    main()
