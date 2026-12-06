from __future__ import annotations

import hashlib
import secrets
import time

from auth import store
from auth.config import AuthConfig


def _hash(raw: str) -> str:
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def capabilities(cfg: AuthConfig) -> dict:
    return {
        "auth_mode": cfg.mode,
        "api_version": 1,
        "min_ext_version": "1.2.17",
        "pairing_supported": cfg.auth_enabled,
        "public_base_url": cfg.public_base_url,
    }


def create_pairing_code(user_id: str) -> str:
    code = secrets.token_hex(4).upper()
    now = time.time()
    with store._LOCK:
        store.connect().execute(
            "INSERT INTO pairing_codes(code, user_id, created_at, expires_at) VALUES (?,?,?,?)",
            (code, user_id, now, now + 600),
        )
    store.audit("ext_pairing_created", user_id)
    return code


def redeem_pairing(cfg: AuthConfig, code: str, device_label: str = "") -> dict:
    row = store.connect().execute(
        "SELECT * FROM pairing_codes WHERE code=?", (code.strip().upper(),)
    ).fetchone()
    if not row or row["used_at"] or time.time() > row["expires_at"]:
        raise ValueError("pairing_invalid")
    with store._LOCK:
        store.connect().execute(
            "UPDATE pairing_codes SET used_at=? WHERE code=?",
            (time.time(), row["code"]),
        )
    return mint_grant(cfg, row["user_id"], device_label or "Extension")


def mint_grant(cfg: AuthConfig, user_id: str, device_label: str = "") -> dict:
    grant_id = store.new_id("eg_")
    refresh = secrets.token_urlsafe(32)
    access = secrets.token_urlsafe(24)
    now = time.time()
    with store._LOCK:
        store.connect().execute(
            """INSERT INTO extension_grants(
                 id, user_id, device_label, refresh_hash, created_at, last_seen,
                 absolute_expires, sliding_expires
               ) VALUES (?,?,?,?,?,?,?,?)""",
            (
                grant_id,
                user_id,
                device_label[:80],
                _hash(refresh),
                now,
                now,
                now + cfg.ext_refresh_absolute_days * 86400,
                now + cfg.ext_refresh_sliding_days * 86400,
            ),
        )
    store.audit("ext_grant_minted", user_id, {"grant_id": grant_id})
    return {
        "grant_id": grant_id,
        "access_token": access,
        "refresh_token": refresh,
        "access_expires_in": cfg.ext_access_minutes * 60,
        "token_type": "Bearer",
        "_access_issued_at": now,
        "_user_id": user_id,
    }


_ACCESS: dict[str, dict] = {}


def remember_access(token: str, payload: dict, cfg: AuthConfig) -> None:
    _ACCESS[token] = {
        "user_id": payload["_user_id"],
        "grant_id": payload["grant_id"],
        "exp": time.time() + cfg.ext_access_minutes * 60,
    }


def resolve_bearer(cfg: AuthConfig, authorization: str | None) -> dict | None:
    if not authorization or not authorization.lower().startswith("bearer "):
        return None
    token = authorization.split(" ", 1)[1].strip()
    meta = _ACCESS.get(token)
    if not meta or time.time() > meta["exp"]:
        _ACCESS.pop(token, None)
        return None
    row = store.connect().execute(
        "SELECT * FROM extension_grants WHERE id=? AND revoked_at IS NULL",
        (meta["grant_id"],),
    ).fetchone()
    if not row:
        return None
    now = time.time()
    if now > row["absolute_expires"] or now > row["sliding_expires"]:
        return None
    with store._LOCK:
        store.connect().execute(
            "UPDATE extension_grants SET last_seen=?, sliding_expires=? WHERE id=?",
            (now, now + cfg.ext_refresh_sliding_days * 86400, row["id"]),
        )
    user = store.get_user(row["user_id"])
    if not user:
        return None
    return {"user": user, "grant_id": row["id"]}


def refresh_grant(cfg: AuthConfig, refresh_token: str) -> dict:
    h = _hash(refresh_token)
    row = store.connect().execute(
        "SELECT * FROM extension_grants WHERE refresh_hash=? OR prev_refresh_hash=?",
        (h, h),
    ).fetchone()
    if not row or row["revoked_at"]:
        raise ValueError("refresh_invalid")
    if row["prev_refresh_hash"] == h:
        with store._LOCK:
            store.connect().execute(
                "UPDATE extension_grants SET revoked_at=? WHERE id=?",
                (time.time(), row["id"]),
            )
        store.audit("ext_refresh_reuse", row["user_id"], {"grant_id": row["id"]})
        raise ValueError("refresh_reuse")
    now = time.time()
    if now > row["absolute_expires"] or now > row["sliding_expires"]:
        raise ValueError("refresh_expired")
    new_refresh = secrets.token_urlsafe(32)
    access = secrets.token_urlsafe(24)
    with store._LOCK:
        store.connect().execute(
            """UPDATE extension_grants
               SET prev_refresh_hash=refresh_hash, refresh_hash=?, last_seen=?, sliding_expires=?
               WHERE id=?""",
            (_hash(new_refresh), now, now + cfg.ext_refresh_sliding_days * 86400, row["id"]),
        )
    payload = {
        "grant_id": row["id"],
        "access_token": access,
        "refresh_token": new_refresh,
        "access_expires_in": cfg.ext_access_minutes * 60,
        "token_type": "Bearer",
        "_access_issued_at": now,
        "_user_id": row["user_id"],
    }
    remember_access(access, payload, cfg)
    return payload


def revoke_grant(grant_id: str, user_id: str) -> None:
    with store._LOCK:
        store.connect().execute(
            "UPDATE extension_grants SET revoked_at=? WHERE id=? AND user_id=?",
            (time.time(), grant_id, user_id),
        )
    store.audit("ext_grant_revoked", user_id, {"grant_id": grant_id})


def list_grants(user_id: str) -> list[dict]:
    rows = store.connect().execute(
        """SELECT id, device_label, created_at, last_seen, absolute_expires, sliding_expires, revoked_at
           FROM extension_grants WHERE user_id=? ORDER BY last_seen DESC""",
        (user_id,),
    ).fetchall()
    return [dict(r) for r in rows]
