from __future__ import annotations

import hashlib
import hmac
import secrets
import time

from auth import store
from auth.config import AuthConfig


def _hash_id(raw: str) -> str:
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def create_session(cfg: AuthConfig, user_id: str, ua: str = "", ip: str = "") -> str:
    raw = secrets.token_urlsafe(32)
    now = time.time()
    ua_hash = hashlib.sha256((ua or "").encode("utf-8")).hexdigest()[:32]
    ip_soft = (ip or "").rsplit(".", 1)[0] if ip else ""
    conn = store.connect()
    with store._LOCK:
        conn.execute(
            """INSERT INTO sessions(
                 id_hash, user_id, created_at, last_seen, absolute_expires, sliding_expires, ua_hash, ip_soft
               ) VALUES (?,?,?,?,?,?,?,?)""",
            (
                _hash_id(raw),
                user_id,
                now,
                now,
                now + cfg.session_absolute_days * 86400,
                now + cfg.session_sliding_days * 86400,
                ua_hash,
                ip_soft,
            ),
        )
    store.audit("login", user_id)
    return raw


def resolve_session(cfg: AuthConfig, raw: str | None) -> dict | None:
    if not raw:
        return None
    row = store.connect().execute(
        "SELECT * FROM sessions WHERE id_hash=? AND revoked_at IS NULL",
        (_hash_id(raw),),
    ).fetchone()
    if not row:
        return None
    now = time.time()
    if now > row["absolute_expires"] or now > row["sliding_expires"]:
        return None
    user = store.get_user(row["user_id"])
    if not user:
        return None
    with store._LOCK:
        store.connect().execute(
            "UPDATE sessions SET last_seen=?, sliding_expires=? WHERE id_hash=?",
            (now, now + cfg.session_sliding_days * 86400, row["id_hash"]),
        )
    return {
        "user": user,
        "session_hash": row["id_hash"],
        "created_at": row["created_at"],
        "last_seen": now,
        "auth_at": row["created_at"],
    }


def is_step_up_fresh(session: dict, cfg: AuthConfig) -> bool:
    return (time.time() - float(session.get("auth_at") or 0)) <= cfg.step_up_minutes * 60


def revoke_session(raw: str | None, user_id: str | None = None) -> None:
    if not raw:
        return
    with store._LOCK:
        store.connect().execute(
            "UPDATE sessions SET revoked_at=? WHERE id_hash=?",
            (time.time(), _hash_id(raw)),
        )
    store.audit("logout", user_id)


def revoke_all(user_id: str) -> int:
    with store._LOCK:
        cur = store.connect().execute(
            "UPDATE sessions SET revoked_at=? WHERE user_id=? AND revoked_at IS NULL",
            (time.time(), user_id),
        )
    store.audit("logout_all", user_id)
    return cur.rowcount


def list_sessions(user_id: str) -> list[dict]:
    rows = store.connect().execute(
        """SELECT id_hash, created_at, last_seen, absolute_expires, sliding_expires, ua_hash, ip_soft, revoked_at
           FROM sessions WHERE user_id=? ORDER BY last_seen DESC""",
        (user_id,),
    ).fetchall()
    return [dict(r) for r in rows]


def csrf_token(cfg: AuthConfig, session_raw: str | None) -> str:
    material = (session_raw or "anon") + "|" + cfg.csrf_secret
    return hmac.new(cfg.csrf_secret.encode(), material.encode(), hashlib.sha256).hexdigest()


def csrf_ok(cfg: AuthConfig, session_raw: str | None, token: str | None) -> bool:
    if not token:
        return False
    expected = csrf_token(cfg, session_raw)
    return hmac.compare_digest(expected, token)
