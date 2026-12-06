from __future__ import annotations

import json
import os
import sqlite3
import threading
import time
import uuid
from pathlib import Path

from core.home import data_root

_LOCK = threading.RLock()
_CONN: sqlite3.Connection | None = None


def db_path() -> Path:
    root = data_root() / "data" / "auth"
    root.mkdir(parents=True, exist_ok=True)
    return root / "klivas.sqlite"


def connect() -> sqlite3.Connection:
    global _CONN
    with _LOCK:
        if _CONN is None:
            path = db_path()
            _CONN = sqlite3.connect(str(path), check_same_thread=False, isolation_level=None)
            _CONN.row_factory = sqlite3.Row
            _CONN.execute("PRAGMA journal_mode=WAL")
            _CONN.execute("PRAGMA foreign_keys=ON")
            _migrate(_CONN)
        return _CONN


def _migrate(conn: sqlite3.Connection) -> None:
    conn.executescript(
        """
        CREATE TABLE IF NOT EXISTS users (
          id TEXT PRIMARY KEY,
          email TEXT,
          name TEXT,
          picture TEXT,
          created_at REAL NOT NULL,
          updated_at REAL NOT NULL,
          deleted_at REAL
        );
        CREATE TABLE IF NOT EXISTS identities (
          provider TEXT NOT NULL,
          sub TEXT NOT NULL,
          user_id TEXT NOT NULL REFERENCES users(id),
          email TEXT,
          created_at REAL NOT NULL,
          PRIMARY KEY (provider, sub)
        );
        CREATE TABLE IF NOT EXISTS sessions (
          id_hash TEXT PRIMARY KEY,
          user_id TEXT NOT NULL REFERENCES users(id),
          created_at REAL NOT NULL,
          last_seen REAL NOT NULL,
          absolute_expires REAL NOT NULL,
          sliding_expires REAL NOT NULL,
          ua_hash TEXT,
          ip_soft TEXT,
          revoked_at REAL
        );
        CREATE TABLE IF NOT EXISTS consents (
          id TEXT PRIMARY KEY,
          user_id TEXT,
          policy_version TEXT NOT NULL,
          categories TEXT NOT NULL,
          action TEXT NOT NULL,
          region_hint TEXT,
          created_at REAL NOT NULL
        );
        CREATE TABLE IF NOT EXISTS audit_log (
          id INTEGER PRIMARY KEY AUTOINCREMENT,
          ts REAL NOT NULL,
          user_id TEXT,
          action TEXT NOT NULL,
          detail TEXT
        );
        CREATE TABLE IF NOT EXISTS extension_grants (
          id TEXT PRIMARY KEY,
          user_id TEXT NOT NULL REFERENCES users(id),
          device_label TEXT,
          refresh_hash TEXT NOT NULL,
          created_at REAL NOT NULL,
          last_seen REAL NOT NULL,
          absolute_expires REAL NOT NULL,
          sliding_expires REAL NOT NULL,
          revoked_at REAL,
          prev_refresh_hash TEXT
        );
        CREATE TABLE IF NOT EXISTS oauth_states (
          state TEXT PRIMARY KEY,
          code_verifier TEXT NOT NULL,
          nonce TEXT NOT NULL,
          next_path TEXT,
          created_at REAL NOT NULL,
          used_at REAL
        );
        CREATE TABLE IF NOT EXISTS pairing_codes (
          code TEXT PRIMARY KEY,
          user_id TEXT NOT NULL REFERENCES users(id),
          created_at REAL NOT NULL,
          expires_at REAL NOT NULL,
          used_at REAL
        );
        CREATE TABLE IF NOT EXISTS meta (
          key TEXT PRIMARY KEY,
          value TEXT NOT NULL
        );
        """
    )


def audit(action: str, user_id: str | None = None, detail: dict | None = None) -> None:
    conn = connect()
    with _LOCK:
        conn.execute(
            "INSERT INTO audit_log(ts, user_id, action, detail) VALUES (?,?,?,?)",
            (time.time(), user_id, action, json.dumps(detail or {}, ensure_ascii=False)),
        )


def new_id(prefix: str = "") -> str:
    return (prefix + uuid.uuid4().hex) if prefix else uuid.uuid4().hex


def get_meta(key: str, default: str = "") -> str:
    row = connect().execute("SELECT value FROM meta WHERE key=?", (key,)).fetchone()
    return row["value"] if row else default


def set_meta(key: str, value: str) -> None:
    connect().execute(
        "INSERT INTO meta(key, value) VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",
        (key, value),
    )


def ensure_local_user() -> str:
    existing = get_meta("local_user_id")
    if existing:
        return existing
    uid = new_id("u_")
    now = time.time()
    conn = connect()
    with _LOCK:
        conn.execute(
            "INSERT INTO users(id, email, name, picture, created_at, updated_at) VALUES (?,?,?,?,?,?)",
            (uid, "local@klivas.local", "Local Dev", "", now, now),
        )
        conn.execute(
            "INSERT INTO identities(provider, sub, user_id, email, created_at) VALUES (?,?,?,?,?)",
            ("local", "local-dev", uid, "local@klivas.local", now),
        )
        set_meta("local_user_id", uid)
    audit("local_user_created", uid)
    return uid


def upsert_google_user(sub: str, email: str, name: str, picture: str) -> str:
    conn = connect()
    with _LOCK:
        row = conn.execute(
            "SELECT user_id FROM identities WHERE provider=? AND sub=?",
            ("google", sub),
        ).fetchone()
        now = time.time()
        if row:
            uid = row["user_id"]
            conn.execute(
                "UPDATE users SET email=?, name=?, picture=?, updated_at=? WHERE id=?",
                (email, name, picture, now, uid),
            )
            return uid
        uid = new_id("u_")
        conn.execute(
            "INSERT INTO users(id, email, name, picture, created_at, updated_at) VALUES (?,?,?,?,?,?)",
            (uid, email, name, picture, now, now),
        )
        conn.execute(
            "INSERT INTO identities(provider, sub, user_id, email, created_at) VALUES (?,?,?,?,?)",
            ("google", sub, uid, email, now),
        )
        audit("user_created", uid, {"provider": "google", "sub": sub})
        return uid


def get_user(user_id: str) -> dict | None:
    row = connect().execute(
        "SELECT id, email, name, picture, created_at, deleted_at FROM users WHERE id=?",
        (user_id,),
    ).fetchone()
    if not row or row["deleted_at"]:
        return None
    return dict(row)


def user_data_root(user_id: str) -> Path:
    path = data_root() / "data" / "users" / user_id
    path.mkdir(parents=True, exist_ok=True)
    return path


def claim_status() -> dict:
    return {
        "claimed": get_meta("local_claimed") == "1",
        "owner_user_id": get_meta("owner_user_id"),
    }
