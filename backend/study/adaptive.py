"""Evidence for a replan is derived from persisted learner activity."""
from datetime import date, datetime, timedelta, timezone
from hashlib import sha256
import json

from . import db, learning


def overdue_reviews(conn, course_id, today):
    return [item for item in learning.practice_history(conn, course_id)["schedule"]
            if date.fromisoformat(item["due"]) + timedelta(days=item["interval_days"]) <= today]


def snapshot(conn, course_id):
    progress = learning.get_learning_progress(conn, course_id)
    return {
        "documents": sorted(row["id"] for row in db.many(conn, """
            SELECT d.id FROM documents d LEFT JOIN document_index j ON d.id=j.document_id
            WHERE d.course_id=? AND COALESCE(j.status, 'indexed') IN ('indexed','partial')
        """, (course_id,))),
        "mastery": {row["topic"]: row["accuracy"] for row in progress["mastery"]},
        "attempts": db.one(conn, "SELECT COUNT(*) AS total FROM attempts WHERE course_id=?", (course_id,))["total"],
        "profile": learning.get_user_profile(conn, course_id),
        "overdue_reviews": [[item["topic"], item["due"]] for item in overdue_reviews(
            conn, course_id, datetime.now(timezone.utc).date())],
    }


def recommendation(conn, course_id, *, today=None):
    approved = db.one(conn, """SELECT id,payload,created FROM plans WHERE course_id=? AND status='approved'
                               ORDER BY created DESC,id DESC LIMIT 1""", (course_id,))
    if not approved:
        return None
    current = json.loads(approved["payload"])
    if current.get("memory_cleared") or "deadline" not in current:
        return None
    today = today or datetime.now(timezone.utc).date()
    original = current.get("adaptive_basis", {})
    latest = snapshot(conn, course_id)
    notes, signals, priorities = [], [], []

    late = db.many(conn, """SELECT id,topic,day FROM tasks WHERE course_id=? AND plan_id=? AND done=0
                            AND day<? ORDER BY day,id""", (course_id, approved["id"], today.isoformat()))
    if late:
        notes.append(f"{len(late)} unfinished tasks are past their scheduled day.")
        signals.append(["late", [task["id"] for task in late]])
        priorities.extend(task["topic"] for task in late)

    practice = learning.practice_history(conn, course_id)
    observed_reviews = {tuple(item) for item in original.get("overdue_reviews", [])}
    overdue = [item for item in overdue_reviews(conn, course_id, today)
               if (item["topic"], item["due"]) not in observed_reviews]
    if overdue:
        notes.append(f"{len(overdue)} review topics are at least one additional interval overdue.")
        signals.append(["overdue_review", [(item["topic"], item["due"]) for item in overdue]])
        priorities.extend(item["topic"] for item in overdue)

    previous_mastery = original.get("mastery", {})
    weaker = sorted(topic for topic, current_score in latest["mastery"].items()
                    if current_score is not None and current_score < previous_mastery.get(topic, 1))
    mistakes = sorted((row["id"], row["topic"]) for row in practice["reviews"]
                      if not row["correct"] and row["created"] > current.get("approved_at", approved["created"]))
    if mistakes or weaker:
        notes.append("Recent quiz errors or reduced measured accuracy changed the study priorities.")
        signals.append(["mastery", weaker, mistakes])
        priorities.extend([*weaker, *(topic for _, topic in mistakes)])

    old_documents = original.get("documents")
    if old_documents is None:
        old_documents = [row["id"] for row in db.many(conn, "SELECT id FROM documents WHERE course_id=? AND created<=?",
                                                     (course_id, approved["created"]))]
    new_docs = sorted(set(latest["documents"]) - set(old_documents))
    if new_docs:
        notes.append(f"{len(new_docs)} new sources finished indexing.")
        signals.append(["documents", new_docs])

    profile = latest["profile"]
    if original and profile != original.get("profile"):
        old_profile = original.get("profile", {})
        if profile.get("minutes_per_day") != old_profile.get("minutes_per_day"):
            notes.append("Your available study time changed.")
        if profile.get("exam_date") != old_profile.get("exam_date"):
            notes.append("Your exam date changed.")
        if {key: profile.get(key) for key in ("goal", "weak_topics", "preference")} != {
                key: old_profile.get(key) for key in ("goal", "weak_topics", "preference")}:
            notes.append("Your learning goal or preferences changed.")
        signals.append(["profile", profile])
        priorities.extend(profile.get("weak_topics", []))

    if not signals:
        return None
    fingerprint = sha256(db.encode([approved["id"], signals]).encode()).hexdigest()
    deadline = date.fromisoformat(profile.get("exam_date") or current["deadline"])
    start = max(today, date.fromisoformat(current["start"]))
    return {"key": "adaptive-" + fingerprint, "previous_plan_id": approved["id"], "reasons": notes,
            "priorities": list(dict.fromkeys(priorities))[:5], "goal": profile.get("goal") or current["goal"],
            "start": start.isoformat(), "deadline": deadline.isoformat(),
            "minutes_per_day": profile.get("minutes_per_day", current["minutes_per_day"]),
            "needs_new_deadline": not 1 <= (deadline - start).days <= 31}
