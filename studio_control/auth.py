"""Session humaine locale et tokens agents."""

from __future__ import annotations

import hashlib
import hmac
import secrets
import time
from pathlib import Path

from .db import Registry

SESSION_TTL = 12 * 3600


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def ensure_admin_secret(path: Path) -> str:
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists():
        return path.read_text().strip()
    secret = secrets.token_urlsafe(24)
    path.write_text(secret)
    path.chmod(0o600)
    return secret


def create_session(registry: Registry) -> str:
    session_id = secrets.token_urlsafe(24)
    now = time.time()
    registry._execute(
        "INSERT INTO human_sessions (id, created_at, expires_at) VALUES (?, ?, ?)",
        (session_id, now, now + SESSION_TTL),
    )
    return session_id


def session_valid(registry: Registry, session_id: str | None) -> bool:
    if not session_id:
        return False
    with registry.lock:
        row = registry.conn.execute("SELECT expires_at FROM human_sessions WHERE id = ?", (session_id,)).fetchone()
    return bool(row and row["expires_at"] > time.time())


def create_agent_token(registry: Registry, name: str, scopes: list[str]) -> str:
    if "admin" in scopes:
        raise ValueError("un token agent ne peut pas recevoir le scope admin")
    token = secrets.token_urlsafe(32)
    registry._execute(
        "INSERT INTO api_tokens (name, token_hash, scopes, created_at, revoked) VALUES (?, ?, ?, ?, 0)",
        (name, hash_token(token), __import__("json").dumps(scopes), time.time()),
    )
    return token


def actor_from_request(registry: Registry, authorization: str | None, session_id: str | None) -> dict:
    if session_valid(registry, session_id):
        return {"kind": "human", "name": "human", "scopes": ["admin"]}
    if authorization and authorization.lower().startswith("bearer "):
        token = authorization.split(" ", 1)[1].strip()
        digest = hash_token(token)
        with registry.lock:
            row = registry.conn.execute(
                "SELECT * FROM api_tokens WHERE token_hash = ? AND revoked = 0", (digest,)
            ).fetchone()
        if row:
            import json
            registry._execute("UPDATE api_tokens SET last_used_at = ? WHERE id = ?", (time.time(), row["id"]))
            return {"kind": "agent", "name": row["name"], "scopes": json.loads(row["scopes"] or "[]")}
    return {"kind": "anonymous", "name": "anonymous", "scopes": []}


def verify_admin_secret(path: Path, candidate: str) -> bool:
    expected = ensure_admin_secret(path)
    return hmac.compare_digest(expected, candidate or "")
