import hashlib
import hmac
import os
import secrets
import time

import httpx
from fastapi import HTTPException, Request, Response

from . import db

COOKIE = "study_workspace"
SUPABASE_URL = os.getenv("SUPABASE_URL", "").rstrip("/")
SUPABASE_KEY = os.getenv("SUPABASE_ANON_KEY", "")
SUPABASE_STORAGE_KEY = os.getenv("SUPABASE_SERVICE_ROLE_KEY", "")
AUTH_REDIRECT_URL = os.getenv("STUDY_AUTH_REDIRECT_URL", "")
SUPABASE_BUCKET = os.getenv("SUPABASE_STORAGE_BUCKET", "")
SUPABASE_AUTH = bool(SUPABASE_URL and SUPABASE_KEY)
SUPABASE_STORAGE = bool(SUPABASE_URL and SUPABASE_STORAGE_KEY and SUPABASE_BUCKET)
SECURE = os.getenv("STUDY_SECURE_COOKIES") == "1"


def hash_password(password, salt=None):
    salt = salt or secrets.token_hex(16)
    digest = hashlib.scrypt(password.encode(), salt=bytes.fromhex(salt), n=2**14, r=8, p=1)
    return f"{salt}:{digest.hex()}"


def verify_password(password, stored):
    salt = stored.split(":")[0]
    return hmac.compare_digest(stored, hash_password(password, salt))


def token_digest(token):
    return hashlib.sha256(token.encode()).hexdigest()


def session(conn, response: Response, user):
    token = secrets.token_urlsafe(40)
    lifetime = 86_400 if user["demo"] else 86_400 * 14
    db.run(conn, "DELETE FROM sessions WHERE expires < ?", (int(time.time()),))
    db.run(conn, "INSERT INTO sessions VALUES (?, ?, ?)",
           (token_digest(token), user["id"], int(time.time()) + lifetime))
    response.set_cookie(COOKIE, token, httponly=True, samesite="strict", secure=SECURE,
                        max_age=lifetime, path="/")
    return {"email": user["email"], "demo": bool(user["demo"]), "remaining": user["remaining"]}


def current_user(request: Request):
    token = request.cookies.get(COOKIE)
    if token and len(token) <= 128:
        with db.connection() as conn:
            user = db.one(conn, """SELECT u.* FROM users u JOIN sessions s ON s.user_id=u.id
                                  WHERE s.digest=? AND s.expires>?""",
                          (token_digest(token), int(time.time())))
        if user:
            return user
    raise HTTPException(401, "Open a demo or sign in to start")


def set_actor(conn, user_id):
    if db.POSTGRES:
        db.run(conn, "SELECT set_config('studypilot.user_id', ?, true)", (user_id,))


def owned_course(conn, course_id, user):
    set_actor(conn, user["id"])
    course = db.one(conn, "SELECT * FROM courses WHERE id=? AND user_id=?", (course_id, user["id"]))
    if not course:
        raise HTTPException(404, "Course workspace could not be found")
    return course


def charge(conn, user, units=1):
    if not user["demo"]:
        timestamp = int(time.time())
        scope = token_digest(f"workload:{user['id']}")
        db.run(conn, "DELETE FROM auth_limits WHERE scope=? AND expires<=?", (scope, timestamp))
        db.run(conn, """INSERT INTO auth_limits VALUES (?,?,?)
                        ON CONFLICT(scope) DO UPDATE SET attempts=auth_limits.attempts+excluded.attempts""",
               (scope, units, timestamp + 60))
        window = db.one(conn, "SELECT attempts FROM auth_limits WHERE scope=?", (scope,))
        if window["attempts"] > int(os.getenv("STUDY_USER_WORK_UNITS_PER_MINUTE", "60")):
            raise HTTPException(429, "Workload limit reached. Retry after the current minute.")
    if user["demo"]:
        updated = db.run(conn, "UPDATE users SET remaining=remaining-? WHERE id=? AND remaining>=?",
                         (units, user["id"], units))
        if not updated.rowcount:
            raise HTTPException(429, "This demo session has reached its usage limit")


def external_auth(email, password, signup):
    endpoint = "signup" if signup else "token?grant_type=password"
    try:
        response = httpx.post(f"{SUPABASE_URL}/auth/v1/{endpoint}", headers={"apikey": SUPABASE_KEY},
                              params={"redirect_to": AUTH_REDIRECT_URL} if signup and AUTH_REDIRECT_URL else None,
                              json={"email": email, "password": password}, timeout=12)
        if response.status_code in {400, 401, 422}:
            raise HTTPException(401, "Supabase could not authenticate this account")
        response.raise_for_status()
        data = response.json()
    except (ValueError, httpx.HTTPError) as exc:
        raise HTTPException(502, "The configured authentication service is unavailable") from exc
    if signup and not data.get("access_token"):
        return None
    subject = (data.get("user") or {}).get("id")
    if not subject or not data.get("access_token"):
        raise HTTPException(401, "Supabase did not return an authenticated account")
    return f"supabase:{subject}"


def store_file(key, content, mime):
    if not SUPABASE_STORAGE:
        return False
    try:
        response = httpx.post(f"{SUPABASE_URL}/storage/v1/object/{SUPABASE_BUCKET}/{key}", content=content,
                              headers={"Authorization": f"Bearer {SUPABASE_STORAGE_KEY}", "Content-Type": mime},
                              timeout=20)
        response.raise_for_status()
        return True
    except httpx.HTTPError as exc:
        raise HTTPException(502, "The configured file storage is unavailable") from exc


def read_file(key):
    try:
        response = httpx.get(f"{SUPABASE_URL}/storage/v1/object/authenticated/{SUPABASE_BUCKET}/{key}",
                             headers={"Authorization": f"Bearer {SUPABASE_STORAGE_KEY}"}, timeout=15)
        response.raise_for_status()
    except httpx.HTTPError as exc:
        raise HTTPException(502, "The original file could not be retrieved from storage") from exc
    return response.content


def remove_file(key):
    if not key:
        return
    try:
        response = httpx.request("DELETE", f"{SUPABASE_URL}/storage/v1/object/{SUPABASE_BUCKET}",
                                 headers={"Authorization": f"Bearer {SUPABASE_STORAGE_KEY}"},
                                 json={"prefixes": [key]}, timeout=15)
        response.raise_for_status()
    except httpx.HTTPError as exc:
        raise HTTPException(502, "The original file could not be removed from storage") from exc



def throttle_credentials(request, email):
    clock = int(time.time())
    peer = request.client.host if request.client else "unknown"
    scopes = ((f"peer:{peer}", 100), (f"email:{email}", 12))
    blocked = False
    with db.connection() as conn:
        db.run(conn, "DELETE FROM auth_limits WHERE expires<?", (clock,))
        for scope, limit in scopes:
            db.run(conn, """INSERT INTO auth_limits VALUES (?,1,?)
                            ON CONFLICT(scope) DO UPDATE SET attempts=auth_limits.attempts+1""",
                   (token_digest(scope), clock + 900))
            row = db.one(conn, "SELECT attempts FROM auth_limits WHERE scope=?", (token_digest(scope),))
            blocked = blocked or row["attempts"] > limit
    if blocked:
        raise HTTPException(429, "Too many attempts. Try again in 15 minutes.")
