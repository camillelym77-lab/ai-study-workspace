import json

from . import checkpoints, db


def remove_conversation_from(conn, course_id, created=None):
    boundary = " AND created>=?" if created else ""
    params = (course_id, created) if created else (course_id,)
    for row in db.many(conn, "SELECT result FROM messages WHERE course_id=?" + boundary, params):
        trace_id = json.loads(row["result"]).get("trace_id")
        if trace_id:
            db.run(conn, "DELETE FROM traces WHERE id=? AND course_id=?", (trace_id, course_id))
    db.run(conn, "DELETE FROM messages WHERE course_id=?" + boundary, params)


def clear_planning_copies(conn, course_id, *, erase_tasks=False):
    plans = db.many(conn, "SELECT id,status FROM plans WHERE course_id=?", (course_id,))
    runs = db.many(conn, "SELECT id FROM agent_runs WHERE course_id=?", (course_id,))
    checkpoints.remove_threads({row["id"] for row in [*plans, *runs]})
    db.run(conn, "DELETE FROM agent_runs WHERE course_id=?", (course_id,))
    if erase_tasks:
        db.run(conn, "DELETE FROM plans WHERE course_id=?", (course_id,))
        return
    for plan in plans:
        if plan["status"] == "pending":
            db.run(conn, "DELETE FROM plans WHERE id=? AND course_id=?", (plan["id"], course_id))
        else:
            db.run(conn, "UPDATE plans SET payload=? WHERE id=? AND course_id=?",
                   (db.encode({"goal": "Cleared plan history", "memory_cleared": True}), plan["id"], course_id))


def clear(conn, course_id, scope):
    if scope in {"profile", "learning"}:
        db.run(conn, "UPDATE courses SET profile='{}' WHERE id=?", (course_id,))
    if scope in {"conversation", "learning"}:
        remove_conversation_from(conn, course_id)
    if scope in {"practice", "learning"}:
        for table in ("attempts", "practice_reviews", "quizzes"):
            db.run(conn, f"DELETE FROM {table} WHERE course_id=?", (course_id,))
    if scope in {"profile", "practice", "planning", "learning"}:
        clear_planning_copies(conn, course_id, erase_tasks=scope == "planning")
        db.run(conn, """DELETE FROM traces WHERE course_id=? AND
                        kind IN ('Planning intent', 'Learning plan', 'Replanning', 'Plan approval')""", (course_id,))
    if scope in {"practice", "learning"}:
        db.run(conn, "DELETE FROM traces WHERE course_id=? AND kind='Practice'", (course_id,))
