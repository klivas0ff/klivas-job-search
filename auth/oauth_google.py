from __future__ import annotations

import base64
import hashlib
import json
import secrets
import time
import urllib.error
import urllib.parse
import urllib.request

from auth import store
from auth.config import AuthConfig

AUTH_URL = "https://accounts.google.com/o/oauth2/v2/auth"
TOKEN_URL = "https://oauth2.googleapis.com/token"
USERINFO_URL = "https://openidconnect.googleapis.com/v1/userinfo"
JWKS_URL = "https://www.googleapis.com/oauth2/v3/certs"


def _b64url(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def pkce_pair() -> tuple[str, str]:
    verifier = _b64url(secrets.token_bytes(32))
    challenge = _b64url(hashlib.sha256(verifier.encode("ascii")).digest())
    return verifier, challenge


def start_login(cfg: AuthConfig, next_path: str) -> tuple[str, str]:
    state = secrets.token_urlsafe(24)
    nonce = secrets.token_urlsafe(24)
    verifier, challenge = pkce_pair()
    now = time.time()
    with store._LOCK:
        store.connect().execute(
            "INSERT INTO oauth_states(state, code_verifier, nonce, next_path, created_at) VALUES (?,?,?,?,?)",
            (state, verifier, nonce, next_path, now),
        )
    params = {
        "client_id": cfg.google_client_id,
        "redirect_uri": cfg.public_base_url + "/auth/google/callback",
        "response_type": "code",
        "scope": "openid email profile",
        "state": state,
        "nonce": nonce,
        "code_challenge": challenge,
        "code_challenge_method": "S256",
        "prompt": "select_account",
    }
    return AUTH_URL + "?" + urllib.parse.urlencode(params), state


def _post_form(url: str, data: dict) -> dict:
    body = urllib.parse.urlencode(data).encode("utf-8")
    req = urllib.request.Request(url, data=body, method="POST")
    req.add_header("Content-Type", "application/x-www-form-urlencoded")
    with urllib.request.urlopen(req, timeout=20) as resp:
        return json.loads(resp.read().decode("utf-8"))


def _get_json(url: str, token: str) -> dict:
    req = urllib.request.Request(url)
    req.add_header("Authorization", "Bearer " + token)
    with urllib.request.urlopen(req, timeout=20) as resp:
        return json.loads(resp.read().decode("utf-8"))


def finish_login(cfg: AuthConfig, code: str, state: str) -> tuple[dict, str]:
    row = store.connect().execute(
        "SELECT * FROM oauth_states WHERE state=?", (state,)
    ).fetchone()
    if not row or row["used_at"]:
        raise ValueError("oauth_state_invalid")
    if time.time() - row["created_at"] > 600:
        raise ValueError("oauth_state_expired")
    with store._LOCK:
        store.connect().execute(
            "UPDATE oauth_states SET used_at=? WHERE state=?",
            (time.time(), state),
        )
    try:
        token = _post_form(
            TOKEN_URL,
            {
                "code": code,
                "client_id": cfg.google_client_id,
                "client_secret": cfg.google_client_secret,
                "redirect_uri": cfg.public_base_url + "/auth/google/callback",
                "grant_type": "authorization_code",
                "code_verifier": row["code_verifier"],
            },
        )
    except urllib.error.HTTPError as exc:
        raise ValueError("token_exchange_failed") from exc
    access = token.get("access_token")
    if not access:
        raise ValueError("no_access_token")
    info = _get_json(USERINFO_URL, access)
    sub = str(info.get("sub") or "")
    email = str(info.get("email") or "")
    verified = bool(info.get("email_verified"))
    if not sub or not email or not verified:
        raise ValueError("identity_incomplete")
    if cfg.allowed_subs and sub not in cfg.allowed_subs and sub != cfg.owner_sub:
        store.audit("login_denied_allowlist", None, {"sub": sub, "email": email})
        raise ValueError("not_allowlisted")
    uid = store.upsert_google_user(
        sub,
        email,
        str(info.get("name") or ""),
        str(info.get("picture") or ""),
    )
    return {"user_id": uid, "sub": sub, "email": email}, row["next_path"] or "/"
