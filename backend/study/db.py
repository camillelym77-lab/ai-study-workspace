import json
import os
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4

ROOT = Path(__file__).resolve().parents[2]
DATABASE_URL = os.environ.get("DATABASE_URL", "")
POSTGRES = bool(DATABASE_URL)
DATA_DIR = Path(os.environ.get("STUDY_DATA_DIR", ROOT / ".data"))
DATA_DIR.mkdir(parents=True, exist_ok=True)

SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
    id TEXT PRIMARY KEY, email TEXT UNIQUE, password TEXT, demo INTEGER NOT NULL,
    remaining INTEGER NOT NULL DEFAULT 60, created TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS sessions (
    digest TEXT PRIMARY KEY, user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    expires BIGINT NOT NULL
);
CREATE TABLE IF NOT EXISTS courses (
    id TEXT PRIMARY KEY, user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    name TEXT NOT NULL, profile TEXT NOT NULL DEFAULT '{}', created TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS documents (
    id TEXT PRIMARY KEY, course_id TEXT NOT NULL REFERENCES courses(id) ON DELETE CASCADE,
    name TEXT NOT NULL, mime TEXT NOT NULL, original BYTEA, storage_key TEXT, created TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS chunks (
    id TEXT PRIMARY KEY, document_id TEXT NOT NULL REFERENCES documents(id) ON DELETE CASCADE,
    location TEXT NOT NULL, position INTEGER NOT NULL, text TEXT NOT NULL,
    embedding_json TEXT, embedding_model TEXT
);
CREATE TABLE IF NOT EXISTS messages (
    id TEXT PRIMARY KEY, course_id TEXT NOT NULL REFERENCES courses(id) ON DELETE CASCADE,
    question TEXT NOT NULL, result TEXT NOT NULL, created TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS plans (
    id TEXT PRIMARY KEY, course_id TEXT NOT NULL REFERENCES courses(id) ON DELETE CASCADE,
    payload TEXT NOT NULL, status TEXT NOT NULL, created TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS tasks (
    id TEXT PRIMARY KEY, plan_id TEXT NOT NULL REFERENCES plans(id) ON DELETE CASCADE,
    course_id TEXT NOT NULL REFERENCES courses(id) ON DELETE CASCADE,
    title TEXT NOT NULL, topic TEXT NOT NULL, day TEXT NOT NULL, minutes INTEGER NOT NULL,
    done INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS attempts (
    id TEXT PRIMARY KEY, course_id TEXT NOT NULL REFERENCES courses(id) ON DELETE CASCADE,
    topic TEXT NOT NULL, correct INTEGER NOT NULL, created TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS practice_reviews (
    id TEXT PRIMARY KEY, course_id TEXT NOT NULL REFERENCES courses(id) ON DELETE CASCADE,
    topic TEXT NOT NULL, question TEXT NOT NULL, selected TEXT NOT NULL, expected TEXT NOT NULL,
    correct INTEGER NOT NULL, citation TEXT NOT NULL, created TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS quizzes (
    id TEXT PRIMARY KEY, course_id TEXT NOT NULL REFERENCES courses(id) ON DELETE CASCADE,
    payload TEXT NOT NULL, created TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS traces (
    id TEXT PRIMARY KEY, course_id TEXT NOT NULL REFERENCES courses(id) ON DELETE CASCADE,
    kind TEXT NOT NULL, status TEXT NOT NULL, payload TEXT NOT NULL, created TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS benchmarks (
    id TEXT PRIMARY KEY, course_id TEXT NOT NULL REFERENCES courses(id) ON DELETE CASCADE,
    payload TEXT NOT NULL, created TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS benchmark_jobs (
    id TEXT PRIMARY KEY, course_id TEXT NOT NULL REFERENCES courses(id) ON DELETE CASCADE,
    status TEXT NOT NULL, benchmark_id TEXT REFERENCES benchmarks(id),
    detail TEXT, created TEXT NOT NULL
);
CREATE UNIQUE INDEX IF NOT EXISTS active_benchmark_job
    ON benchmark_jobs(course_id) WHERE status='running';
CREATE TABLE IF NOT EXISTS benchmark_grades (
    benchmark_id TEXT NOT NULL REFERENCES benchmarks(id) ON DELETE CASCADE,
    strategy TEXT NOT NULL, case_index INTEGER NOT NULL, correctness INTEGER NOT NULL,
    groundedness INTEGER NOT NULL, citations INTEGER NOT NULL, note TEXT NOT NULL,
    PRIMARY KEY (benchmark_id, strategy, case_index)
);
CREATE TABLE IF NOT EXISTS auth_limits (
    scope TEXT PRIMARY KEY, attempts INTEGER NOT NULL, expires BIGINT NOT NULL
);
CREATE TABLE IF NOT EXISTS feedback (
    id TEXT PRIMARY KEY, course_id TEXT NOT NULL REFERENCES courses(id) ON DELETE CASCADE,
    rating INTEGER NOT NULL, note TEXT NOT NULL, created TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS courses_user ON courses(user_id);
CREATE INDEX IF NOT EXISTS documents_course ON documents(course_id);
CREATE INDEX IF NOT EXISTS chunks_document ON chunks(document_id);
CREATE INDEX IF NOT EXISTS tasks_course ON tasks(course_id);
CREATE INDEX IF NOT EXISTS traces_course ON traces(course_id, created);
"""

def uid():
    return uuid4().hex

def now():
    return datetime.now(timezone.utc).isoformat()

def encode(value):
    return json.dumps(value, ensure_ascii=False, allow_nan=False)


@contextmanager
def connection():
    if POSTGRES:
        import psycopg
        from psycopg.rows import dict_row

        with psycopg.connect(DATABASE_URL, row_factory=dict_row) as conn:
            yield conn
        return

    conn = sqlite3.connect(DATA_DIR / "workspace.sqlite3", timeout=10, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    try:
        with conn:
            yield conn
    finally:
        conn.close()


def run(conn, query, params=()):
    return conn.execute(query.replace("?", "%s") if POSTGRES else query, params)


def one(conn, query, params=()):
    row = run(conn, query, params).fetchone()
    return dict(row) if row else None


def many(conn, query, params=()):
    return [dict(row) for row in run(conn, query, params).fetchall()]


def initialize():
    with connection() as conn:
        if POSTGRES:
            for statement in SCHEMA.split(";"):
                if statement.strip():
                    run(conn, statement)
            run(conn, "CREATE EXTENSION IF NOT EXISTS vector")
            run(conn, "ALTER TABLE chunks ADD COLUMN IF NOT EXISTS embedding vector")
        else:
            conn.execute("PRAGMA journal_mode = WAL")
            conn.executescript(SCHEMA)


def record(conn, table, course_id, payload, *, kind=None, status=None):
    record_id = uid()
    if table == "traces":
        run(conn, "INSERT INTO traces VALUES (?, ?, ?, ?, ?, ?)",
            (record_id, course_id, kind, status, encode(payload), now()))
    elif table in {"benchmarks", "quizzes"}:
        run(conn, f"INSERT INTO {table} VALUES (?, ?, ?, ?)",
            (record_id, course_id, encode(payload), now()))
    else:
        raise ValueError("Unsupported record table")
    return record_id


def rows_with_payload(conn, table, course_id, limit=30):
    if table not in {"traces", "benchmarks", "plans"}:
        raise ValueError("Unsupported record table")
    rows = many(conn, f"SELECT * FROM {table} WHERE course_id = ? ORDER BY created DESC LIMIT ?",
                (course_id, limit))
    for row in rows:
        row["payload"] = json.loads(row["payload"])
    return rows
