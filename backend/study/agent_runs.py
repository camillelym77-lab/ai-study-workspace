import hashlib
import json
import logging
from contextlib import contextmanager
from fcntl import LOCK_EX, LOCK_NB, flock
from time import perf_counter, time

from fastapi import HTTPException

from . import ai, auth, checkpoints, db, learning


def schedule(conn, run, owner_id, delay=5):
    db.run(conn, """INSERT INTO agent_recovery (run_id,course_id,owner_id,available) VALUES (?,?,?,?)
                    ON CONFLICT(run_id) DO UPDATE SET available=excluded.available""",
           (run["id"], run["course_id"], owner_id, int(time()) + delay))


def recover_one(decide):
    with db.connection() as conn:
        jobs = db.many(conn, """SELECT r.run_id,r.course_id,u.id,u.demo,u.remaining
                               FROM agent_recovery r JOIN users u ON u.id=r.owner_id
                               WHERE r.available<=? ORDER BY r.available LIMIT 12""", (int(time()),))
    for job in jobs:
        try:
            with db.connection() as conn:
                auth.owned_course(conn, job["course_id"], job)
                run = lookup(conn, job["course_id"], job["run_id"])
            if not run:
                continue
            if run["status"] == "deciding":
                decide(run, job)
            elif run["status"] in {"queued", "running", "resuming", "failed"} and run["attempts"] < 5:
                with guard(job["course_id"], job):
                    execute(job["course_id"], job, job["run_id"])
            else:
                with db.connection() as conn:
                    db.run(conn, "DELETE FROM agent_recovery WHERE run_id=?", (job["run_id"],))
            return True
        except HTTPException:
            # A request may still own the lock. Move its candidate behind other ready jobs.
            with db.connection() as conn:
                db.run(conn, "UPDATE agent_recovery SET available=? WHERE run_id=? AND available<=?",
                       (int(time()) + 5, job["run_id"], int(time())))
            continue
        except Exception:
            logging.warning("Agent recovery encountered a database or checkpoint error")
    return False


@contextmanager
def guard(course_id, user):
    """Serialize checkpoint and memory writes for one course across processes."""
    if db.POSTGRES:
        with db.connection() as conn:
            auth.owned_course(conn, course_id, user)
            result = db.one(conn, "SELECT pg_try_advisory_xact_lock(hashtextextended(?, 664102)) AS acquired",
                            (course_id,))
            if not result["acquired"]:
                raise HTTPException(409, "A learning action is running. Try again shortly.")
            yield
        return
    with db.connection() as conn:
        auth.owned_course(conn, course_id, user)
    locks = db.DATA_DIR / "course-locks"
    locks.mkdir(exist_ok=True)
    filename = hashlib.sha256(course_id.encode()).hexdigest()
    with (locks / filename).open("a") as handle:
        try:
            flock(handle, LOCK_EX | LOCK_NB)
        except BlockingIOError as exc:
            raise HTTPException(409, "A learning action is running. Try again shortly.") from exc
        yield


def make_event(status, **fields):
    return {"status": status, "at": db.now(), **fields}


def transition(conn, run, status, *, attempt_id=None, trace_id=None, increment=False, event_status=None):
    event = make_event(event_status or status, **{key: value for key, value in
                                  (("attempt_id", attempt_id), ("trace_id", trace_id)) if value})
    run.update(events=db.encode([*json.loads(run["events"]), event]), status=status,
               attempts=run["attempts"] + int(increment), updated=event["at"])
    db.run(conn, """UPDATE agent_runs SET status=?, events=?, attempts=?, updated=?
                    WHERE id=? AND course_id=?""",
           (status, run["events"], run["attempts"], run["updated"], run["id"], run["course_id"]))
    if status in {"awaiting_approval", "approved", "rejected"}:
        db.run(conn, "DELETE FROM agent_recovery WHERE run_id=?", (run["id"],))


def lookup(conn, course_id, run_id):
    return db.one(conn, "SELECT * FROM agent_runs WHERE course_id=? AND id=?", (course_id, run_id))


def public_run(row):
    values = {key: row[key] for key in ("id", "status", "created", "updated", "attempts")}
    return {**values, "events": json.loads(row["events"])}


def reserve(conn, course_id, user, request, request_key):
    if request_key:
        existing = db.one(conn, "SELECT * FROM agent_runs WHERE course_id=? AND request_key=?",
                          (course_id, request_key))
        if existing:
            if json.loads(existing["request"])["input"] != request:
                raise HTTPException(409, "This request key was used for a different plan.")
            return existing
    parent = None
    if request["replan"]:
        row = db.one(conn, """SELECT id FROM plans WHERE course_id=? AND status='approved'
                             ORDER BY created DESC, id DESC LIMIT 1""", (course_id,))
        if not row:
            raise HTTPException(409, "Approve an initial plan before replanning")
        parent = row["id"]
    auth.charge(conn, user, 2)
    event = make_event("queued")
    run = {"id": db.uid(), "course_id": course_id, "request_key": request_key,
           "request": db.encode({"input": request, "parent": parent}), "status": "queued",
           "attempts": 0, "created": event["at"], "updated": event["at"], "events": db.encode([event])}
    db.run(conn, """INSERT INTO agent_runs (id,course_id,request_key,request,status,attempts,created,updated,events)
                    VALUES (?,?,?,?,?,?,?,?,?)""", tuple(run.values()))
    schedule(conn, run, user["id"])
    return run


def execute(course_id, user, run_id):
    """The caller holds the course guard. Commit admission before invoking the graph."""
    with db.connection() as conn:
        auth.owned_course(conn, course_id, user)
        run = lookup(conn, course_id, run_id)
        if not run:
            raise HTTPException(404, "Plan run not found")
        if run["status"] in {"awaiting_approval", "approved", "rejected"}:
            plan = db.one(conn, "SELECT id,payload,status FROM plans WHERE id=? AND course_id=?", (run_id, course_id))
            return {**plan, "payload": json.loads(plan["payload"])}
        if run["status"] == "deciding":
            raise HTTPException(409, "This run has a saved decision to resume.")
        if run["attempts"] >= 5:
            raise HTTPException(409, "This plan reached its recovery limit. Start a new draft.")
        attempt_id = db.uid()
        transition(conn, run, "resuming" if run["attempts"] else "running", attempt_id=attempt_id, increment=True)
        schedule(conn, run, user["id"], min(45, 5 * run["attempts"]))

    saved = json.loads(run["request"])
    request, parent = saved["input"], saved["parent"]
    trace = ai.Trace("Replanning" if request["replan"] else "Learning plan")
    trace.run_id = run_id
    started = perf_counter()
    try:
        with db.connection() as conn:
            auth.owned_course(conn, course_id, user)
            with checkpoints.open_saver() as saver:
                result = learning.build_plan(conn, course_id, request["goal"], request["start"], request["deadline"],
                                             request["minutes_per_day"], trace, saver=saver, plan_id=run_id,
                                             intent=request["intent"])
            if run["attempts"] > 1:
                trace.step("Recover plan run", started, output={"attempt": run["attempts"]})
            result.update(replan=request["replan"], checkpoint=True, checkpoint_version=2, intent=request["intent"])
            if request.get("recommendation"):
                result["replan_reasons"] = request["recommendation"]
            if parent:
                result["previous_plan_id"] = parent
                result["replaces"] = db.many(conn, """SELECT title,topic,day,minutes FROM tasks
                    WHERE course_id=? AND plan_id=? AND day>=? AND done=0 ORDER BY day,id""",
                    (course_id, parent, request["start"]))
            result["trace_id"] = trace.save(conn, course_id, "awaiting_approval")
            db.run(conn, "INSERT INTO plans VALUES (?, ?, ?, ?, ?)",
                   (run_id, course_id, db.encode(result), "pending", db.now()))
            transition(conn, run, "awaiting_approval", attempt_id=attempt_id, trace_id=result["trace_id"])
        return {"id": run_id, "payload": result, "status": "pending"}
    except Exception as exc:
        with db.connection() as conn:
            auth.owned_course(conn, course_id, user)
            current = lookup(conn, course_id, run_id)
            if current and current["status"] == "awaiting_approval":
                plan = db.one(conn, "SELECT id,payload,status FROM plans WHERE id=? AND course_id=?", (run_id, course_id))
                if plan:
                    return {**plan, "payload": json.loads(plan["payload"])}
            if current:
                transition(conn, current, "failed", attempt_id=attempt_id)
                schedule(conn, current, user["id"], min(60, 5 * 2 ** current["attempts"]))
        raise HTTPException(503, "Planning paused. Resume the same run from the learning agent.") from exc
