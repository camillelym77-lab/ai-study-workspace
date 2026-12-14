import json
import hmac
import hashlib
import os
import re
import sqlite3
from contextlib import asynccontextmanager
from datetime import date, datetime, timedelta, timezone
from pathlib import PurePath
from threading import Event, Thread
from time import perf_counter
from typing import Annotated, Literal
from urllib.parse import quote, urlsplit

import psycopg
from fastapi.middleware.cors import CORSMiddleware
from starlette.responses import JSONResponse

from fastapi import APIRouter, BackgroundTasks, Depends, FastAPI, File, Form, Header, HTTPException, Request, Response, UploadFile
from pydantic import BaseModel, Field
from starlette.concurrency import run_in_threadpool

from . import adaptive, agent_runs, ai, auth, checkpoints, db, demo, documents, evaluation, indexing, learning, memory, planning_intent

api = APIRouter(prefix="/api")
User = Annotated[dict, Depends(auth.current_user)]
Strategy = Literal["tfidf", "dense", "hybrid", "hybrid_rerank"]
RequestKey = Annotated[str | None, Header(alias="Idempotency-Key", min_length=8, max_length=100)]


class Credentials(BaseModel):
    email: str = Field(min_length=5, max_length=254)
    password: str = Field(min_length=8, max_length=128)


class Course(BaseModel):
    name: str = Field(min_length=1, max_length=100)


class Profile(BaseModel):
    preference: str = Field(default="", max_length=500)
    goal: str = Field(default="", max_length=700)
    weak_topics: list[Annotated[str, Field(min_length=1, max_length=100)]] = Field(default_factory=list, max_length=20)
    minutes_per_day: int | None = Field(default=None, ge=5, le=720)
    exam_date: date | None = None


class Question(BaseModel):
    question: str = Field(min_length=2, max_length=1200)
    strategy: Strategy = "hybrid"


class PlanningIntentRequest(BaseModel):
    goal: str = Field(min_length=3, max_length=1200)
    start: date
    timezone: str | None = Field(default=None, max_length=80)


class PlanRequest(BaseModel):
    goal: str = Field(min_length=3, max_length=1200)
    start: date
    deadline: date
    minutes_per_day: int = Field(ge=5, le=720)
    exam_date: date | None = None
    timezone: str | None = Field(default=None, max_length=80)
    priorities: list[Annotated[str, Field(min_length=1, max_length=120)]] = Field(default_factory=list, max_length=5)


class TaskInput(BaseModel):
    title: str = Field(min_length=1, max_length=220)
    topic: str = Field(min_length=1, max_length=120)
    day: date
    minutes: int = Field(ge=5, le=720)


class PlanDecision(BaseModel):
    action: Literal["approve", "reject"]
    tasks: list[TaskInput] | None = Field(default=None, max_length=62)


class UpdateTask(BaseModel):
    done: bool


class QuizRequest(BaseModel):
    topic: str = Field(min_length=2, max_length=120)


class QuizAnswer(BaseModel):
    choice: str = Field(min_length=1, max_length=140)


class Case(BaseModel):
    question: str = Field(min_length=2, max_length=1200)
    documents: list[str] = Field(max_length=20)
    answer_terms: list[str] = Field(default_factory=list, max_length=20)


class Benchmark(BaseModel):
    cases: list[Case] = Field(default_factory=list, max_length=100)
    use_provider: bool = False


class HumanGrade(BaseModel):
    correctness: bool
    groundedness: bool
    citations: bool
    note: str = Field(default="", max_length=1000)


class Feedback(BaseModel):
    rating: int = Field(ge=1, le=5)
    note: str = Field(default="", max_length=1200)


def insert_course(conn, user_id, name):
    auth.set_actor(conn, user_id)
    course_id = db.uid()
    db.run(conn, "INSERT INTO courses (id, user_id, name, created) VALUES (?, ?, ?, ?)",
           (course_id, user_id, name, db.now()))
    return course_id


def insert_document(conn, course_id, file_name, mime, content, passages, storage_key=None):
    document_id = db.uid()
    db.run(conn, "INSERT INTO documents VALUES (?, ?, ?, ?, ?, ?, ?)",
           (document_id, course_id, file_name, mime, None if storage_key else content, storage_key, db.now()))
    for index, (location, text) in enumerate(passages, 1):
        db.run(conn, "INSERT INTO chunks (id, document_id, location, position, text) VALUES (?, ?, ?, ?, ?)",
               (db.uid(), document_id, location, index, text))
    return document_id


def create_demo(conn, user_id):
    course_id = insert_course(conn, user_id, demo.COURSE_NAME)
    for name, text in demo.DOCUMENTS.items():
        data = text.encode()
        mime, passages = documents.extract(name, data)
        document_id = insert_document(conn, course_id, name, mime, data, [] if indexing.enabled() else passages)
        if indexing.enabled():
            indexing.enqueue(conn, document_id, data, "eng", 500)


PREVIEW_PROXY_KEY = os.getenv("STUDY_PREVIEW_PROXY_KEY", "")
WEB_ORIGINS = [origin.strip().rstrip("/") for origin in os.getenv("STUDY_WEB_ORIGINS", "").split(",") if origin.strip()]


def validate_hosted_config():
    db.assert_runtime_role("studypilot_app")
    if not all((auth.SUPABASE_AUTH, auth.SUPABASE_STORAGE, auth.SECURE, ai.API_KEY, indexing.enabled())):
        raise RuntimeError("Configure Supabase, secure session cookies, model access, and the indexing queue")
    if not WEB_ORIGINS or any(
        urlsplit(origin).scheme != "https" or not urlsplit(origin).hostname
        or urlsplit(origin).path or urlsplit(origin).query for origin in WEB_ORIGINS
    ):
        raise RuntimeError("Configure exact authorized HTTPS browser origins")
    if not auth.AUTH_REDIRECT_URL or auth.AUTH_REDIRECT_URL.partition("?")[0].rstrip("/") not in WEB_ORIGINS:
        raise RuntimeError("Auth redirect must target an authorized browser origin")
    if len(PREVIEW_PROXY_KEY) < 32:
        raise RuntimeError("Configure a randomly generated private Preview proxy key of at least 32 characters")
    ai.validate_remote_endpoints()


@asynccontextmanager
async def lifespan(app):
    await run_in_threadpool(db.open_pool)
    stop = Event()
    recovery = None
    try:
        if os.getenv("STUDY_REQUIRE_DEPLOYMENT_CONFIG") == "1":
            await run_in_threadpool(validate_hosted_config)
        await run_in_threadpool(db.initialize)
        if os.getenv("STUDY_AUTO_RESUME", "1" if db.POSTGRES else "0") == "1":
            recovery = Thread(target=run_recovery, args=(stop,), daemon=True)
            recovery.start()
        yield
    finally:
        stop.set()
        if recovery is not None:
            await run_in_threadpool(recovery.join, 5)
        await run_in_threadpool(db.close_pool)


def run_recovery(stop):
    def decision(run, user):
        return decide_plan(run["course_id"], run["id"], PlanDecision.model_validate_json(run["decision_request"]),
                           user, run["decision_key"])

    while not stop.is_set():
        try:
            agent_runs.recover_one(decision)
        except Exception:
            # A temporary database disconnection must not stop recovery polling.
            stop.wait(5)
        stop.wait(2)


@api.get("/health")
def health():
    with db.connection() as conn:
        db.one(conn, "SELECT 1 AS ok")
    return {"status": "ok", "database": "postgres+pgvector" if db.POSTGRES else "sqlite",
            "model_configured": bool(ai.API_KEY), "supabase_auth": auth.SUPABASE_AUTH,
            "storage": "supabase" if auth.SUPABASE_STORAGE else "database"}


@api.get("/ready")
def ready():
    """Cheap local readiness. Live provider probes run independently of platform health checks."""
    try:
        with db.connection() as conn:
            expected = {migration.stem for migration, _ in db.migrations()}
            present = {row["version"] for row in db.many(conn, "SELECT version FROM schema_migrations")}
            if not expected or not expected <= present:
                return JSONResponse({"status": "unavailable", "component": "migrations"}, status_code=503)
            if os.getenv("STUDY_READINESS_WORKER") == "1":
                worker = db.one(conn, "SELECT heartbeat FROM worker_readiness WHERE name='ingestion'")
                if not worker or datetime.now(timezone.utc).timestamp() - worker["heartbeat"] > 45:
                    return JSONResponse({"status": "unavailable", "component": "worker"}, status_code=503)
    except Exception:
        return JSONResponse({"status": "unavailable", "component": "database"}, status_code=503)
    return {"status": "ready"}


@api.post("/session/demo", status_code=201)
def new_demo(response: Response, request: Request):
    if os.environ.get("STUDY_DEMO_ENABLED", "1") != "1":
        raise HTTPException(403, "Public demo sessions are disabled")
    if request.cookies.get(auth.COOKIE):
        try:
            user = auth.current_user(request)
        except HTTPException:
            user = None
        if user and user["demo"]:
            return {"email": None, "demo": True, "remaining": user["remaining"]}
    with db.connection() as conn:
        now = datetime.now(timezone.utc)
        previous_day = (now - timedelta(days=1)).isoformat()
        previous_hour = (now - timedelta(hours=1)).isoformat()
        if db.POSTGRES:
            db.run(conn, "SELECT pg_advisory_xact_lock(64239211)")
        else:
            db.run(conn, "BEGIN IMMEDIATE")
        db.run(conn, "DELETE FROM users WHERE demo=1 AND created<?", (previous_day,))
        sessions = db.one(conn, "SELECT COUNT(*) AS total FROM users WHERE demo=1 AND created>=?", (previous_hour,))
        if sessions["total"] >= int(os.environ.get("STUDY_DEMO_SESSIONS_PER_HOUR", "60")):
            raise HTTPException(429, "The public demo has reached its hourly session limit")
        user = {"id": db.uid(), "email": None, "demo": 1, "remaining": 60}
        db.run(conn, "INSERT INTO users VALUES (?, ?, ?, ?, ?, ?)",
               (user["id"], None, None, 1, user["remaining"], db.now()))
        create_demo(conn, user["id"])
        return auth.session(conn, response, user)


def authenticate(payload, response, signup, request):
    email = payload.email.strip().lower()
    if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", email):
        raise HTTPException(422, "Enter a valid email address")
    auth.throttle_credentials(request, email)
    external_id = auth.external_auth(email, payload.password, signup) if auth.SUPABASE_AUTH else None
    if auth.SUPABASE_AUTH and external_id is None:
        return {"confirmation_required": True}
    if not auth.SUPABASE_AUTH and os.environ.get("STUDY_LOCAL_ACCOUNTS", "1") != "1":
        raise HTTPException(403, "Local accounts are disabled")
    with db.connection() as conn:
        if external_id:
            db.run(conn, """INSERT INTO users (id,email,password,demo,created) VALUES (?,?,NULL,0,?)
                            ON CONFLICT(id) DO NOTHING""", (external_id, email, db.now()))
            user = db.one(conn, "SELECT * FROM users WHERE id=?", (external_id,))
        elif signup:
            user = {"id": db.uid(), "email": email, "demo": 0, "remaining": 60}
            try:
                db.run(conn, """INSERT INTO users (id,email,password,demo,created)
                                VALUES (?,?,?,0,?)""", (user["id"], email, auth.hash_password(payload.password), db.now()))
            except (sqlite3.IntegrityError, psycopg.IntegrityError) as exc:
                raise HTTPException(409, "An account already exists for this email") from exc
        else:
            user = db.one(conn, "SELECT * FROM users WHERE email=? AND password IS NOT NULL", (email,))
            if not user or not auth.verify_password(payload.password, user["password"]):
                raise HTTPException(401, "Email or password is incorrect")
        return auth.session(conn, response, user)


@api.post("/session/signup", status_code=201)
def signup(payload: Credentials, response: Response, request: Request):
    return authenticate(payload, response, True, request)


@api.post("/session/login")
def login(payload: Credentials, response: Response, request: Request):
    return authenticate(payload, response, False, request)


@api.get("/session")
def get_session(user: User):
    return {"email": user["email"], "demo": bool(user["demo"]), "remaining": user["remaining"]}


@api.delete("/session", status_code=204)
def logout(request: Request, response: Response):
    token = request.cookies.get(auth.COOKIE)
    if token:
        with db.connection() as conn:
            db.run(conn, "DELETE FROM sessions WHERE digest=?", (auth.token_digest(token),))
    response.delete_cookie(auth.COOKIE, secure=auth.SECURE, httponly=True, samesite="strict")


@api.get("/courses")
def list_courses(user: User):
    with db.connection() as conn:
        auth.set_actor(conn, user["id"])
        return db.many(conn, "SELECT id, name, created FROM courses WHERE user_id=? ORDER BY created", (user["id"],))


@api.post("/courses", status_code=201)
def add_course(payload: Course, user: User):
    if not payload.name.strip():
        raise HTTPException(422, "Enter a course name")
    with db.connection() as conn:
        if user["demo"]:
            auth.charge(conn, user, 2)
        return {"id": insert_course(conn, user["id"], payload.name.strip()), "name": payload.name.strip()}


@api.get("/courses/{course_id}")
def get_course(course_id: str, user: User):
    with db.connection() as conn:
        course = auth.owned_course(conn, course_id, user)
        progress = learning.get_learning_progress(conn, course_id)
        docs = db.many(conn, """
            SELECT d.id, d.name, d.mime, d.created, COUNT(c.id) AS passages,
                   COALESCE(j.status, 'indexed') AS status, j.error
            FROM documents d LEFT JOIN chunks c ON c.document_id=d.id
            LEFT JOIN document_index j ON j.document_id=d.id WHERE d.course_id=?
            GROUP BY d.id, d.name, d.mime, d.created, j.status, j.error ORDER BY d.created DESC
        """, (course_id,))
        messages = db.many(conn, """SELECT * FROM messages WHERE course_id=?
                                   ORDER BY created DESC LIMIT 30""", (course_id,))
        for message in messages:
            message["result"] = json.loads(message["result"])
        return {"id": course_id, "name": course["name"], "profile": json.loads(course["profile"]),
                "documents": docs, "messages": messages[::-1],
                "tasks": db.many(conn, "SELECT * FROM tasks WHERE course_id=? ORDER BY day, id", (course_id,)),
                "mastery": progress["mastery"], "practice": learning.practice_history(conn, course_id),
                "plans": db.rows_with_payload(conn, "plans", course_id),
                "recommendation": adaptive.recommendation(conn, course_id),
                "agent_runs": [agent_runs.public_run(row) for row in db.many(
                    conn, """SELECT * FROM agent_runs WHERE course_id=?
                             ORDER BY CASE WHEN status IN ('queued', 'running', 'resuming', 'failed', 'deciding')
                                           THEN 0 ELSE 1 END, updated DESC LIMIT 20""", (course_id,))]}


@api.put("/courses/{course_id}/profile")
def update_profile(course_id: str, payload: Profile, user: User):
    with agent_runs.guard(course_id, user), db.connection() as conn:
        auth.owned_course(conn, course_id, user)
        profile = payload.model_dump(mode="json", exclude_none=True)
        profile["weak_topics"] = list(dict.fromkeys(s.strip() for s in payload.weak_topics if s.strip()))
        db.run(conn, "UPDATE courses SET profile=? WHERE id=?", (db.encode(profile), course_id))
        return profile



@api.delete("/courses/{course_id}/memory", status_code=204)
def clear_learning_memory(course_id: str, user: User,
                          scope: Literal["learning", "profile", "conversation", "practice", "planning"] = "learning"):
    with agent_runs.guard(course_id, user), db.connection() as conn:
        auth.owned_course(conn, course_id, user)
        memory.clear(conn, course_id, scope)


@api.delete("/courses/{course_id}/memory/messages/{message_id}", status_code=204)
def clear_conversation_suffix(course_id: str, message_id: str, user: User):
    with agent_runs.guard(course_id, user), db.connection() as conn:
        auth.owned_course(conn, course_id, user)
        row = db.one(conn, "SELECT created FROM messages WHERE id=? AND course_id=?", (message_id, course_id))
        if not row:
            raise HTTPException(404, "Conversation turn not found")
        memory.remove_conversation_from(conn, course_id, row["created"])

def safe_file_name(name):
    name = PurePath((name or "").replace("\\", "/")).name
    return "".join(character for character in name if character.isprintable()).strip()[:200] or "document"


def import_one(conn, course_id, file_name, data, mime, passages, use_external_storage):
    storage_key = f"{course_id}/{db.uid()}" if use_external_storage else None
    if storage_key:
        auth.store_file(storage_key, data, mime)
    document_id = insert_document(conn, course_id, file_name, mime, data, passages, storage_key)
    return {"id": document_id, "name": file_name, "passages": len(passages)}


@api.post("/courses/{course_id}/documents", status_code=201)
def add_documents(course_id: str, user: User, files: Annotated[list[UploadFile], File()],
                  language: Annotated[str, Form()] = "eng"):
    if not 1 <= len(files) <= 8 or not documents.OCR_LANGUAGE.fullmatch(language):
        raise HTTPException(422, "Upload one to eight files and choose a valid OCR language")
    with db.connection() as conn:
        auth.owned_course(conn, course_id, user)
        counts = db.one(conn, """SELECT COUNT(DISTINCT d.id) AS docs, COUNT(c.id) AS passages FROM documents d
                                LEFT JOIN chunks c ON c.document_id=d.id WHERE d.course_id=?""", (course_id,))
        limit = 12 if user["demo"] else 60
        if db.POSTGRES:
            db.run(conn, "SELECT id FROM courses WHERE id=? FOR UPDATE", (course_id,))
            counts = db.one(conn, "SELECT COUNT(*) AS docs FROM documents WHERE course_id=?", (course_id,)) | {"passages": counts["passages"]}
        if counts["docs"] + len(files) > limit:
            raise HTTPException(422, f"This course is limited to {limit} documents")
        auth.charge(conn, user, len(files) * 2)
        results, failed = [], []
        remaining = (500 if user["demo"] else 2000) - counts["passages"]
        for file in files:
            name = safe_file_name(file.filename)
            data = file.file.read(documents.MAX_UPLOAD + 1)
            if indexing.enabled():
                mime = documents.TYPES.get(PurePath(name).suffix.lower())
                if mime is None or not 0 < len(data) <= documents.MAX_UPLOAD:
                    failed.append({"name": name, "detail": "Unsupported file type or size"})
                    continue
                item = import_one(conn, course_id, name, data, mime, [],
                                  use_external_storage=auth.SUPABASE_STORAGE and not user["demo"])
                indexing.enqueue(conn, item["id"], data, language, 500 if user["demo"] else 2000)
                results.append({**item, "status": "queued"})
                continue
            try:
                mime, passages, warnings = documents.extract_detailed(name, data, language)
                if len(passages) > remaining:
                    raise ValueError("This upload would exceed the course’s passage limit")
            except documents.OcrError as exc:
                mime = documents.TYPES[PurePath(name).suffix.lower()]
                item = import_one(conn, course_id, name, data, mime, [], use_external_storage=False)
                indexing.enqueue(conn, item["id"], data, language, 500 if user["demo"] else 2000)
                db.run(conn, "UPDATE document_index SET status='failed', error=? WHERE document_id=?",
                       (str(exc), item["id"]))
                results.append({**item, "status": "failed", "error": str(exc)})
                continue
            except Exception as exc:
                # Parser-specific exception text can contain internal filenames.
                failed.append({"name": name, "detail": str(exc) if isinstance(exc, ValueError)
                               else "The document could not be parsed"})
                continue
            item = import_one(conn, course_id, name, data, mime, passages,
                              use_external_storage=auth.SUPABASE_STORAGE and not user["demo"])
            if warnings:
                indexing.enqueue(conn, item["id"], data, language, 500 if user["demo"] else 2000)
                detail = " ".join(warnings[:3])
                db.run(conn, "UPDATE document_index SET status='partial', error=? WHERE document_id=?",
                       (detail, item["id"]))
                item.update(status="partial", error=detail)
            results.append(item)
            remaining -= item["passages"]
        return {"documents": results, "errors": failed}


@api.post("/courses/{course_id}/documents/{document_id}/retry", status_code=202)
def retry_index(course_id: str, document_id: str, user: User, background: BackgroundTasks,
                language: str | None = None):
    if language is not None and not documents.OCR_LANGUAGE.fullmatch(language):
        raise HTTPException(422, "Choose a valid OCR language")
    with db.connection() as conn:
        auth.owned_course(conn, course_id, user)
        if not db.one(conn, "SELECT id FROM documents WHERE id=? AND course_id=?", (document_id, course_id)):
            raise HTTPException(404, "Document not found")
        updated = db.run(conn, """UPDATE document_index SET status='queued', attempts=0, available=0, error=NULL,
                                 language=COALESCE(?, language) WHERE document_id=? AND status IN ('failed','partial')""",
                         (language, document_id))
        if not updated.rowcount:
            raise HTTPException(409, "Only failed indexing jobs can be retried")
        auth.charge(conn, user)
    if not indexing.enabled():
        background.add_task(indexing.run_one, document_id)
    return {"status": "queued"}


@api.post("/courses/{course_id}/documents/{document_id}/reindex", status_code=202)
def reindex_document(course_id: str, document_id: str, user: User, background: BackgroundTasks,
                     language: str | None = None):
    if language is not None and not documents.OCR_LANGUAGE.fullmatch(language):
        raise HTTPException(422, "Choose a valid OCR language")
    with db.connection() as conn:
        auth.owned_course(conn, course_id, user)
        document = db.one(conn, """SELECT d.id,d.storage_key,j.sha256,
                                   CASE WHEN j.document_id IS NULL THEN d.original END AS original
                                   FROM documents d LEFT JOIN document_index j ON j.document_id=d.id
                                   WHERE d.id=? AND d.course_id=?""", (document_id, course_id))
        if not document:
            raise HTTPException(404, "Document not found")
        if not indexing.requeue(conn, document, language, 500 if user["demo"] else 2000):
            raise HTTPException(409, "An indexing job is already queued or running")
        auth.charge(conn, user)
    if not indexing.enabled():
        background.add_task(indexing.run_one, document_id)
    return {"status": "queued"}


@api.get("/courses/{course_id}/documents/{document_id}")
def get_document(course_id: str, document_id: str, user: User):
    with db.connection() as conn:
        auth.owned_course(conn, course_id, user)
        row = db.one(conn, "SELECT id, name, mime FROM documents WHERE id=? AND course_id=?", (document_id, course_id))
        if not row:
            raise HTTPException(404, "Document not found")
        row["passages"] = db.many(conn, """SELECT id, text, location, position FROM chunks
                                          WHERE document_id=? ORDER BY position""", (document_id,))
        return row


@api.get("/courses/{course_id}/documents/{document_id}/original")
def download_document(course_id: str, document_id: str, user: User):
    with db.connection() as conn:
        auth.owned_course(conn, course_id, user)
        row = db.one(conn, "SELECT * FROM documents WHERE id=? AND course_id=?", (document_id, course_id))
        if not row:
            raise HTTPException(404, "Document not found")
        data = auth.read_file(row["storage_key"]) if row["storage_key"] else bytes(row["original"])
    return Response(data, media_type=row["mime"],
                    headers={"Content-Disposition": f"attachment; filename*=UTF-8''{quote(row['name'], safe='')}",
                             "X-Content-Type-Options": "nosniff", "Cache-Control": "no-store"})


@api.delete("/courses/{course_id}/documents/{document_id}", status_code=204)
def delete_document(course_id: str, document_id: str, user: User):
    with db.connection() as conn:
        auth.owned_course(conn, course_id, user)
        row = db.one(conn, "SELECT storage_key FROM documents WHERE id=? AND course_id=?", (document_id, course_id))
        if not row:
            raise HTTPException(404, "Document not found")
        auth.remove_file(row["storage_key"])
        db.run(conn, "DELETE FROM documents WHERE id=? AND course_id=?", (document_id, course_id))


@api.post("/courses/{course_id}/ask")
def ask(course_id: str, payload: Question, user: User):
    if len(payload.question.strip()) < 2:
        raise HTTPException(422, "Enter a question")
    with agent_runs.guard(course_id, user), db.connection() as conn:
        auth.owned_course(conn, course_id, user)
        auth.charge(conn, user)
        trace = ai.Trace("Question answering")
        history = db.many(conn, "SELECT question FROM messages WHERE course_id=? ORDER BY created DESC LIMIT 4",
                          (course_id,))[::-1]
        result = ai.answer(conn, course_id, payload.question, payload.strategy, history, trace)
        result["trace_id"] = trace.save(conn, course_id, result["mode"])
        message = {"id": db.uid(), "question": payload.question, "result": result, "created": db.now()}
        db.run(conn, "INSERT INTO messages VALUES (?, ?, ?, ?, ?)",
               (message["id"], course_id, payload.question, db.encode(result), message["created"]))
        return message


@api.post("/courses/{course_id}/planning-intent")
def extract_planning_intent(course_id: str, payload: PlanningIntentRequest, user: User):
    with agent_runs.guard(course_id, user), db.connection() as conn:
        auth.owned_course(conn, course_id, user)
        trace = ai.Trace("Planning intent")
        result = planning_intent.extract(payload.goal, payload.start, payload.timezone)
        result["goal"] = {"value": payload.goal, "source": "explicit"}
        result["priorities"] = planning_intent.explicit_priorities(payload.goal)
        if ai.API_KEY:
            auth.charge(conn, user)
            try:
                priorities = ai.chat_json(
                    "Suggest up to three short study priorities based on the learner's goal. Dates and durations "
                    "are handled separately. Return JSON with a priorities array of short strings.",
                    {"goal": payload.goal}, trace,
                    {"type": "object", "properties": {"priorities": {"type": "array", "minItems": 1, "maxItems": 3,
                     "items": {"type": "string"}}}, "required": ["priorities"], "additionalProperties": False},
                ).get("priorities", [])
                if isinstance(priorities, list):
                    stated = {item["value"].casefold() for item in result["priorities"]}
                    for item in priorities[:3]:
                        suggestion = item.strip()[:120] if isinstance(item, str) else ""
                        if suggestion and suggestion.casefold() not in stated:
                            stated.add(suggestion.casefold())
                            result["priorities"].append({"value": suggestion, "source": "inferred_by_model"})
            except ai.ModelError:
                trace.step("Priority suggestion", perf_counter(), status="fallback")
        result["trace_id"] = trace.save(conn, course_id,
            "needs_clarification" if result["missing"] or result["conflicts"] else "complete")
        return result


@api.post("/courses/{course_id}/plans", status_code=201)
def create_plan(course_id: str, payload: PlanRequest, user: User, replan: bool = False, request_key: RequestKey = None,
                recommendation: str | None = None):
    if not 1 <= (payload.deadline - payload.start).days <= 31 or not payload.goal.strip():
        raise HTTPException(422, "Set a goal and a deadline 1 to 31 days after the start date")
    if payload.exam_date and payload.deadline > payload.exam_date:
        raise HTTPException(422, "The task deadline cannot be later than the exam date")
    zone = planning_intent.timezone_name(payload.timezone) if payload.timezone else None
    if payload.timezone and not zone:
        raise HTTPException(422, "Confirm a timezone such as Asia/Shanghai or UTC+08:00")
    request = payload.model_dump(mode="json", include={"goal", "start", "deadline", "minutes_per_day"})
    source = planning_intent.extract(payload.goal, payload.start, zone)
    stated = planning_intent.explicit_priorities(payload.goal)
    priorities = payload.priorities if "priorities" in payload.model_fields_set else [item["value"] for item in stated]
    intent = {"priorities": list(dict.fromkeys(item.strip() for item in priorities if item.strip())),
              "exam_date": payload.exam_date.isoformat() if payload.exam_date else None, "timezone": zone,
              "source_fields": source["fields"], "conflicts_at_extraction": source["conflicts"],
              "stated_priorities": stated,
              "schedule_source": "user_confirmed"}
    request.update(intent=intent, replan=replan)
    with agent_runs.guard(course_id, user):
        with db.connection() as conn:
            auth.owned_course(conn, course_id, user)
            if recommendation:
                suggestion = adaptive.recommendation(conn, course_id)
                if not replan or not suggestion or suggestion["key"] != recommendation:
                    raise HTTPException(409, "Learning activity changed. Refresh to use the latest suggestion.")
                request_key = suggestion["key"]
                request["recommendation"] = suggestion["reasons"]
            run = agent_runs.reserve(conn, course_id, user, request, request_key)
        return agent_runs.execute(course_id, user, run["id"])


@api.post("/courses/{course_id}/plan-runs/{run_id}/resume")
def resume_plan_run(course_id: str, run_id: str, user: User):
    with db.connection() as conn:
        auth.owned_course(conn, course_id, user)
        run = agent_runs.lookup(conn, course_id, run_id)
    if run and run["status"] == "deciding":
        return decide_plan(course_id, run_id, PlanDecision.model_validate_json(run["decision_request"]),
                           user, run["decision_key"])
    with agent_runs.guard(course_id, user):
        return agent_runs.execute(course_id, user, run_id)


@api.post("/courses/{course_id}/plans/{plan_id}/decision")
def decide_plan(course_id: str, plan_id: str, payload: PlanDecision, user: User, request_key: RequestKey = None):
    with agent_runs.guard(course_id, user), db.connection() as conn:
        if not db.POSTGRES:
            db.run(conn, "BEGIN IMMEDIATE")
        auth.owned_course(conn, course_id, user)
        lock = " FOR UPDATE" if db.POSTGRES else ""
        if db.POSTGRES:
            db.one(conn, "SELECT id FROM courses WHERE id=? FOR UPDATE", (course_id,))
        plan = db.one(conn, "SELECT * FROM plans WHERE id=? AND course_id=?" + lock, (plan_id, course_id))
        if not plan:
            raise HTTPException(404, "Plan not found")
        run = agent_runs.lookup(conn, course_id, plan_id)
        body = payload.model_dump_json()
        fingerprint = hashlib.sha256(body.encode()).hexdigest()
        if run and run["decision_hash"] and (run["decision_hash"] != fingerprint or run["decision_key"] != request_key):
            raise HTTPException(409, "This plan has a different saved decision. Resume the original action.")
        if plan["status"] != "pending":
            if run and request_key and run["decision_key"] == request_key:
                return {"id": plan_id, "payload": json.loads(plan["payload"]), "status": plan["status"]}
            raise HTTPException(409, "This plan already has a decision")
        content = json.loads(plan["payload"])
        status = "approved" if payload.action == "approve" else "rejected"
        if status == "approved":
            if content.get("previous_plan_id"):
                active = db.one(conn, """SELECT id FROM plans WHERE course_id=? AND status='approved'
                                        ORDER BY created DESC, id DESC LIMIT 1""", (course_id,))
                if not active or active["id"] != content["previous_plan_id"]:
                    raise HTTPException(409, "The approved plan has changed. Create a new replan.")
            tasks = [item.model_dump(mode="json") for item in payload.tasks] if payload.tasks is not None else content["tasks"]
            validation = learning.validate_constraints(tasks, content["start"], content["deadline"],
                                                       content["minutes_per_day"])
            if not validation["valid"]:
                raise HTTPException(422, validation["reason"])
            content.update(tasks=tasks, validation=validation, adaptive_basis=adaptive.snapshot(conn, course_id),
                           approved_at=db.now())
        trace = ai.Trace("Plan approval")
        trace.run_id = plan_id
        if run:
            resumed = run["status"] == "deciding"
            db.run(conn, "UPDATE agent_runs SET decision_key=?,decision_hash=?,decision_request=? WHERE id=?",
                   (request_key, fingerprint, body, plan_id))
            agent_runs.transition(conn, run, "deciding", attempt_id=db.uid(),
                                  event_status="resuming_decision" if resumed else None)
            agent_runs.schedule(conn, run, user["id"])
            conn.commit()
            auth.set_actor(conn, user["id"])
            if resumed:
                trace.step("Recover saved decision", perf_counter(), output={"decision": status})
        if content.get("checkpoint"):
            decision = {"status": status}
            if status == "approved":
                decision["tasks"] = content["tasks"]
            started = perf_counter()
            try:
                if content.get("checkpoint_version") == 2:
                    with checkpoints.open_saver() as saver:
                        learning.resume_planning(conn, course_id, plan_id, trace, saver, decision)
                else:
                    checkpoints.resume(course_id, plan_id, decision)
            except ValueError as exc:
                raise HTTPException(409, str(exc)) from exc
            trace.step("Resume approval checkpoint", started, output={"decision": status})
        updated = db.run(conn, "UPDATE plans SET status=?, payload=? WHERE id=? AND status='pending'",
                         (status, db.encode(content), plan_id))
        if not updated.rowcount:
            raise HTTPException(409, "This plan already has a decision")
        if status == "approved":
            started = perf_counter()
            replaced = 0
            if content.get("previous_plan_id"):
                old_tasks = db.run(conn, "DELETE FROM tasks WHERE course_id=? AND plan_id=? AND done=0 AND day>=?",
                                   (course_id, content["previous_plan_id"], content["start"]))
                replaced = old_tasks.rowcount
                trace.step("update_learning_plan", started, output={"replaced_unfinished_tasks": replaced})
            learning.save_tasks(conn, course_id, plan_id, content["tasks"])
            trace.step("save_tasks", started, output={"saved": len(content["tasks"]), "replaced": replaced})
        else:
            trace.step("Human review", perf_counter(), status="rejected")
        trace_id = trace.save(conn, course_id, status)
        if run:
            agent_runs.transition(conn, run, status, trace_id=trace_id)
            db.run(conn, "UPDATE agent_runs SET decision_request=NULL WHERE id=?", (plan_id,))
        return {"id": plan_id, "payload": content, "status": status}


@api.patch("/courses/{course_id}/tasks/{task_id}")
def update_task(course_id: str, task_id: str, payload: UpdateTask, user: User):
    with db.connection() as conn:
        auth.owned_course(conn, course_id, user)
        result = db.run(conn, "UPDATE tasks SET done=? WHERE id=? AND course_id=?",
                        (int(payload.done), task_id, course_id))
        if not result.rowcount:
            raise HTTPException(404, "Task not found")
        return {"id": task_id, "done": payload.done}


@api.post("/courses/{course_id}/quizzes", status_code=201)
def create_quiz(course_id: str, payload: QuizRequest, user: User):
    with agent_runs.guard(course_id, user), db.connection() as conn:
        auth.owned_course(conn, course_id, user)
        auth.charge(conn, user)
        trace = ai.Trace("Practice")
        started = perf_counter()
        quiz = learning.generate_quiz(conn, course_id, payload.topic, trace=trace)
        trace.step("generate_quiz", started, inputs={"topic": payload.topic}, status="completed" if quiz else "insufficient")
        trace.save(conn, course_id, "completed" if quiz else "insufficient")
        if not quiz:
            return {"available": False}
        quiz_id = db.record(conn, "quizzes", course_id, quiz)
        return {"id": quiz_id, "available": True, **{key: quiz[key] for key in ("topic", "question", "options")}}


@api.post("/courses/{course_id}/quizzes/{quiz_id}/answer")
def grade_quiz(course_id: str, quiz_id: str, payload: QuizAnswer, user: User):
    with agent_runs.guard(course_id, user), db.connection() as conn:
        auth.owned_course(conn, course_id, user)
        row = db.one(conn, "SELECT * FROM quizzes WHERE id=? AND course_id=?", (quiz_id, course_id))
        if not row:
            raise HTTPException(404, "Practice question is no longer available")
        content = json.loads(row["payload"])
        if payload.choice not in content["options"]:
            raise HTTPException(422, "Select one of the offered answers")
        if not db.run(conn, "DELETE FROM quizzes WHERE id=? AND course_id=?", (quiz_id, course_id)).rowcount:
            raise HTTPException(409, "This question already has an answer")
        correct = content["answer"] == payload.choice
        db.run(conn, "INSERT INTO attempts VALUES (?, ?, ?, ?, ?)",
               (db.uid(), course_id, content["topic"], int(correct), db.now()))
        db.run(conn, "INSERT INTO practice_reviews VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
               (db.uid(), course_id, content["topic"], content["question"], payload.choice, content["answer"],
                int(correct), db.encode(content["citation"]), db.now()))
        return {"correct": correct, "answer": content["answer"], "citation": content["citation"]}


@api.get("/courses/{course_id}/benchmarks")
def list_benchmarks(course_id: str, user: User):
    with db.connection() as conn:
        auth.owned_course(conn, course_id, user)
        runs = db.rows_with_payload(conn, "benchmarks", course_id, limit=10)
        for run in runs:
            run["grades"] = db.many(conn, "SELECT * FROM benchmark_grades WHERE benchmark_id=?", (run["id"],))
        return runs


def run_provider_benchmark(job_id, course_id, cases, actor):
    try:
        with db.connection() as conn:
            auth.set_actor(conn, actor)
            result = evaluation.run_benchmark(conn, course_id, cases, use_provider=True)
            benchmark_id = db.record(conn, "benchmarks", course_id, result)
            db.run(conn, "UPDATE benchmark_jobs SET status='complete', benchmark_id=? WHERE id=? AND status='running'",
                   (benchmark_id, job_id))
    except Exception as exc:
        detail = str(exc) if isinstance(exc, ValueError) else "The provider benchmark could not finish. Run it again."
        with db.connection() as conn:
            auth.set_actor(conn, actor)
            db.run(conn, "UPDATE benchmark_jobs SET status='failed', detail=? WHERE id=? AND status='running'",
                   (detail, job_id))


@api.get("/courses/{course_id}/benchmark-jobs")
def benchmark_jobs(course_id: str, user: User):
    with db.connection() as conn:
        auth.owned_course(conn, course_id, user)
        stale_before = (datetime.now(timezone.utc) - timedelta(minutes=45)).isoformat()
        job = db.one(conn, """SELECT id, status, detail, benchmark_id, created, CASE WHEN cases IS NULL THEN 0 ELSE 1 END AS durable FROM benchmark_jobs
                              WHERE course_id=? ORDER BY created DESC LIMIT 1""", (course_id,))
        if not job:
            return []
        if job["status"] == "running" and not job["durable"] and job["created"] < stale_before:
            detail = "The benchmark expired. Run it again."
            updated = db.run(conn, "UPDATE benchmark_jobs SET status='failed', detail=? WHERE id=? AND status='running'",
                             (detail, job["id"]))
            if updated.rowcount:
                job.update(status="failed", detail=detail)
        return [job]


@api.post("/courses/{course_id}/benchmarks", status_code=201)
def benchmark(course_id: str, payload: Benchmark, user: User, background: BackgroundTasks, response: Response):
    cases = [case.model_dump() for case in payload.cases]
    if not cases:
        cases = [{"question": question, "documents": labels} for question, labels in demo.QUESTIONS]
    if payload.use_provider and (not ai.API_KEY or user["demo"]):
        raise HTTPException(422, "Provider benchmarking requires a configured model and a signed-in account")
    if user["demo"] and len(cases) > 30:
        raise HTTPException(422, "Public demo benchmarks support up to 30 labeled cases")
    with db.connection() as conn:
        auth.owned_course(conn, course_id, user)
        auth.charge(conn, user, 8)
        if payload.use_provider:
            job_id = db.uid()
            try:
                db.run(conn, """INSERT INTO benchmark_jobs (id, course_id, status, created, actor, cases)
                                VALUES (?,?,'running',?,?,?)""",
                       (job_id, course_id, db.now(), user["id"], db.encode(cases) if indexing.enabled() else None))
            except (sqlite3.IntegrityError, psycopg.IntegrityError) as exc:
                raise HTTPException(409, "A provider benchmark is already running for this course") from exc
            if not indexing.enabled():
                background.add_task(run_provider_benchmark, job_id, course_id, cases, user["id"])
            response.status_code = 202
            return {"id": job_id, "status": "running"}
        try:
            result = evaluation.run_benchmark(conn, course_id, cases, payload.use_provider)
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from exc
        return {"id": db.record(conn, "benchmarks", course_id, result), "payload": result}


@api.get("/courses/{course_id}/benchmarks/{benchmark_id}/export")
def export_benchmark(course_id: str, benchmark_id: str, user: User):
    with db.connection() as conn:
        auth.owned_course(conn, course_id, user)
        row = db.one(conn, "SELECT * FROM benchmarks WHERE id=? AND course_id=?", (benchmark_id, course_id))
        if not row:
            raise HTTPException(404, "Benchmark not found")
        row["payload"] = json.loads(row["payload"])
        row["grades"] = db.many(conn, "SELECT * FROM benchmark_grades WHERE benchmark_id=?", (benchmark_id,))
        return Response(db.encode(row), media_type="application/json", headers={
            "Content-Disposition": f'attachment; filename="studypilot-evaluation-{benchmark_id}.json"',
            "Cache-Control": "no-store",
        })


@api.put("/courses/{course_id}/benchmarks/{benchmark_id}/grades/{strategy}/{case_index}")
def grade_case(course_id: str, benchmark_id: str, strategy: Strategy, case_index: int,
               payload: HumanGrade, user: User):
    with db.connection() as conn:
        auth.owned_course(conn, course_id, user)
        row = db.one(conn, "SELECT payload FROM benchmarks WHERE id=? AND course_id=?", (benchmark_id, course_id))
        if not row:
            raise HTTPException(404, "Benchmark not found")
        reports = json.loads(row["payload"])["reports"]
        report = next((item for item in reports if item["strategy"] == strategy), None)
        if report is None or not 0 <= case_index < len(report["cases"]):
            raise HTTPException(404, "Benchmark case not found")
        values = (benchmark_id, strategy, case_index, int(payload.correctness), int(payload.groundedness),
                  int(payload.citations), payload.note.strip())
        db.run(conn, """INSERT INTO benchmark_grades VALUES (?, ?, ?, ?, ?, ?, ?)
                        ON CONFLICT(benchmark_id,strategy,case_index) DO UPDATE SET
                        correctness=excluded.correctness, groundedness=excluded.groundedness,
                        citations=excluded.citations, note=excluded.note""", values)
        return db.one(conn, """SELECT * FROM benchmark_grades WHERE benchmark_id=? AND strategy=? AND case_index=?""",
                      (benchmark_id, strategy, case_index))


@api.get("/courses/{course_id}/traces")
def traces(course_id: str, user: User):
    with db.connection() as conn:
        auth.owned_course(conn, course_id, user)
        return db.rows_with_payload(conn, "traces", course_id)


@api.get("/courses/{course_id}/feedback")
def feedback_summary(course_id: str, user: User):
    with db.connection() as conn:
        auth.owned_course(conn, course_id, user)
        data = db.one(conn, """SELECT COUNT(*) AS count, AVG(rating) AS average FROM feedback
                            WHERE course_id=?""", (course_id,))
        notes = db.many(conn, "SELECT rating, note, created FROM feedback WHERE course_id=? ORDER BY created DESC LIMIT 20",
                        (course_id,))
        return {**data, "recent": notes}


@api.post("/courses/{course_id}/feedback", status_code=201)
def add_feedback(course_id: str, payload: Feedback, user: User):
    with db.connection() as conn:
        auth.owned_course(conn, course_id, user)
        auth.charge(conn, user)
        db.run(conn, "INSERT INTO feedback VALUES (?, ?, ?, ?, ?)",
               (db.uid(), course_id, payload.rating, payload.note.strip(), db.now()))
        return {"saved": True}


app = FastAPI(title="AI Study Workspace", version="2.0", lifespan=lifespan)
app.include_router(api)

if WEB_ORIGINS:
    app.add_middleware(
        CORSMiddleware, allow_origins=WEB_ORIGINS, allow_credentials=True,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE"], allow_headers=["Content-Type", "Idempotency-Key"],
    )


@app.middleware("http")
async def require_trusted_origin(request, call_next):
    path = request.url.path
    if (PREVIEW_PROXY_KEY and path.startswith("/api/") and path not in {"/api/health", "/api/ready"}):
        provided = request.headers.get("x-study-preview-key", "")
        if not hmac.compare_digest(provided.encode(), PREVIEW_PROXY_KEY.encode()):
            return JSONResponse({"detail": "Preview gateway authentication required"}, status_code=403)
    origin = request.headers.get("origin")
    if WEB_ORIGINS and origin and request.method not in {"GET", "HEAD", "OPTIONS"} and origin not in WEB_ORIGINS:
        return JSONResponse({"detail": "Browser origin is not permitted"}, status_code=403)
    return await call_next(request)
