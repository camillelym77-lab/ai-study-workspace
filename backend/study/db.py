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

MIGRATIONS = Path(__file__).resolve().parents[1] / "migrations"

def uid():
    return uuid4().hex

def now():
    return datetime.now(timezone.utc).isoformat()

def encode(value):
    return json.dumps(value, ensure_ascii=False, allow_nan=False)


_pool = None


def open_pool():
    global _pool
    maximum = int(os.getenv("STUDY_DB_POOL_MAX_SIZE", "0"))
    if not POSTGRES or not maximum:
        return
    if maximum < 2:
        raise RuntimeError("The PostgreSQL pool must support at least two connections")
    from psycopg.rows import dict_row
    from psycopg_pool import ConnectionPool

    pool = ConnectionPool(
        DATABASE_URL, min_size=1, max_size=maximum, timeout=8,
        kwargs={"row_factory": dict_row, "prepare_threshold": None}, open=False,
    )
    pool.open()
    try:
        pool.wait(timeout=12)
    except Exception:
        pool.close()
        raise
    _pool = pool


def close_pool():
    global _pool
    if _pool is not None:
        _pool.close()
        _pool = None


@contextmanager
def connection():
    if POSTGRES:
        if _pool is not None:
            with _pool.connection() as conn:
                yield conn
            return
        import psycopg
        from psycopg.rows import dict_row

        with psycopg.connect(DATABASE_URL, row_factory=dict_row, prepare_threshold=None) as conn:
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


def assert_runtime_role(expected):
    if os.getenv("STUDY_REQUIRE_DEPLOYMENT_CONFIG") != "1":
        return
    if not POSTGRES or os.getenv("STUDY_AUTO_MIGRATE") == "1":
        raise RuntimeError("The deployment requires PostgreSQL with automatic migrations disabled")
    with connection() as conn:
        role = one(conn, """SELECT rolname, rolsuper, rolbypassrls
                            FROM pg_roles WHERE rolname=current_user""")
        owner = one(conn, """SELECT pg_get_userbyid(c.relowner) AS owner FROM pg_class c
                             WHERE c.oid = 'courses'::regclass""")
        if (role["rolname"] != expected or role["rolsuper"] or role["rolbypassrls"]
                or owner["owner"] == role["rolname"]):
            raise RuntimeError(f"Expected non-owner database runtime role {expected}")


def migrations():
    for path in sorted(MIGRATIONS.glob("*.sql")):
        if path.name.endswith((".pg.sql", ".sqlite.sql")):
            continue
        yield path, path.with_suffix(".pg.sql")


def migrate(conn):
    if POSTGRES:
        run(conn, "SELECT pg_advisory_xact_lock(26420261209)")
    else:
        conn.execute("PRAGMA journal_mode = WAL")
        run(conn, "BEGIN IMMEDIATE")
    run(conn, "CREATE TABLE IF NOT EXISTS schema_migrations (version TEXT PRIMARY KEY, applied TEXT NOT NULL)")
    applied = {row["version"] for row in many(conn, "SELECT version FROM schema_migrations")}
    for path, postgres_path in migrations():
        if path.stem in applied:
            continue
        sqlite_path = path.with_suffix(".sqlite.sql")
        source = sqlite_path if not POSTGRES and sqlite_path.is_file() else path
        statements = source.read_text()
        if POSTGRES and postgres_path.is_file():
            statements += "\n" + postgres_path.read_text()
        for statement in statements.split(";"):
            if statement.strip():
                run(conn, statement)
        run(conn, "INSERT INTO schema_migrations VALUES (?, ?)", (path.stem, now()))


def initialize():
    with connection() as conn:
        if not POSTGRES or os.getenv("STUDY_AUTO_MIGRATE") == "1":
            migrate(conn)
        else:
            expected = {path.stem for path, _ in migrations()}
            present = {row["version"] for row in many(conn, "SELECT version FROM schema_migrations")}
            if not expected <= present:
                raise RuntimeError("Database migration is required before the API can start")
    if POSTGRES and os.getenv("STUDY_AUTO_MIGRATE") == "1":
        from . import checkpoints
        checkpoints.initialize()


if __name__ == "__main__":
    migration_url = os.getenv("STUDY_MIGRATION_DATABASE_URL")
    if migration_url:
        DATABASE_URL = migration_url
        POSTGRES = True
    with connection() as conn:
        migrate(conn)
    if POSTGRES:
        from study import checkpoints
        checkpoints.db.DATABASE_URL = DATABASE_URL
        checkpoints.db.POSTGRES = True
        checkpoints.initialize()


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
