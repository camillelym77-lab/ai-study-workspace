import json
import time

from . import auth, db, evaluation

MAX_ATTEMPTS = 2
LEASE_SECONDS = 2700


def claim(conn, timestamp):
    if not db.POSTGRES:
        db.run(conn, "BEGIN IMMEDIATE")
    db.run(conn, """UPDATE benchmark_jobs SET status='failed', detail='Benchmark worker lease expired'
                   WHERE status='running' AND cases IS NOT NULL AND lease_until<=? AND attempts>=?""",
           (timestamp, MAX_ATTEMPTS))
    lock = " FOR UPDATE SKIP LOCKED" if db.POSTGRES else ""
    job = db.one(conn, """SELECT id, course_id, actor, cases, attempts FROM benchmark_jobs
                         WHERE status='running' AND cases IS NOT NULL
                         AND (lease_until IS NULL OR lease_until<=?) AND attempts<?
                         ORDER BY created LIMIT 1""" + lock, (timestamp, MAX_ATTEMPTS))
    if job:
        job["lease"] = db.uid()
        db.run(conn, "UPDATE benchmark_jobs SET lease=?, lease_until=?, attempts=attempts+1 WHERE id=?",
               (job["lease"], timestamp + LEASE_SECONDS, job["id"]))
    return job


def run_one():
    with db.connection() as conn:
        job = claim(conn, int(time.time()))
    if not job:
        return False
    try:
        with db.connection() as conn:
            auth.set_actor(conn, job["actor"])
            result = evaluation.run_benchmark(conn, job["course_id"], json.loads(job["cases"]), use_provider=True)
            benchmark_id = db.record(conn, "benchmarks", job["course_id"], result)
            updated = db.run(conn, """UPDATE benchmark_jobs SET status='complete', benchmark_id=?, lease=NULL
                                     WHERE id=? AND status='running' AND lease=?""",
                             (benchmark_id, job["id"], job["lease"]))
            if not updated.rowcount:
                conn.rollback()
    except Exception as error:
        detail = str(error) if isinstance(error, ValueError) else "Provider benchmark could not finish"
        with db.connection() as conn:
            db.run(conn, """UPDATE benchmark_jobs SET status='failed', detail=?, lease=NULL
                            WHERE id=? AND status='running' AND lease=?""",
                   (detail, job["id"], job["lease"]))
    return True
