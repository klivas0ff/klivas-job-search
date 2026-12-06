from __future__ import annotations

import json
import os
import urllib.parse
from typing import Any

from auth import account, consent, extension_grants, oauth_google, sessions, store
from auth.config import AuthConfig
from auth.cookies import build_set_cookie, clear_cookie, parse_cookies
from auth.gate import login_redirect, needs_auth, safe_next


class AuthContext:
    def __init__(self, cfg: AuthConfig, handler):
        self.cfg = cfg
        self.handler = handler
        self.cookies = parse_cookies(handler.headers.get("Cookie"))
        self.session_raw = self.cookies.get(cfg.session_cookie_name)
        self.session = sessions.resolve_session(cfg, self.session_raw) if cfg.auth_enabled else None
        authz = handler.headers.get("Authorization")
        self.ext = extension_grants.resolve_bearer(cfg, authz) if cfg.auth_enabled else None

    @property
    def user(self) -> dict | None:
        if self.session:
            return self.session["user"]
        if self.ext:
            return self.ext["user"]
        return None


def security_headers(cfg: AuthConfig) -> dict[str, str]:
    return {
        "X-Content-Type-Options": "nosniff",
        "Referrer-Policy": "strict-origin-when-cross-origin",
        "X-Frame-Options": "DENY",
        "Content-Security-Policy": (
            "default-src 'self'; img-src 'self' data: https:; "
            "style-src 'self' 'unsafe-inline'; script-src 'self' 'unsafe-inline'; "
            "frame-ancestors 'none'; base-uri 'self'; form-action 'self' https://accounts.google.com"
        ),
        "Cache-Control": "no-store",
    }


def _json(handler, code: int, body: Any, extra: dict | None = None):
    headers = security_headers(handler.auth_cfg if hasattr(handler, "auth_cfg") else AuthConfig())
    extra = dict(extra or {})
    cookies = list(extra.pop("_set_cookies", []) or [])
    if "Set-Cookie" in extra:
        cookies.append(extra.pop("Set-Cookie"))
    headers.update(extra)
    if isinstance(body, (dict, list)):
        ctype = "application/json; charset=utf-8"
        payload = json.dumps(body, ensure_ascii=False).encode("utf-8")
    elif isinstance(body, (bytes, bytearray)):
        ctype = headers.pop("Content-Type", "application/octet-stream")
        payload = body
    else:
        ctype = "application/json; charset=utf-8"
        payload = str(body).encode("utf-8")
    handler.send_response(code)
    handler.send_header("Content-Type", ctype)
    handler.send_header("Content-Length", str(len(payload)))
    for k, v in headers.items():
        if k.startswith("_"):
            continue
        handler.send_header(k, v)
    for c in cookies:
        handler.send_header("Set-Cookie", c)
    handler.end_headers()
    handler.wfile.write(payload)


def redirect(handler, location: str, cookies: list[str] | None = None, code: int = 302):
    handler.send_response(code)
    for k, v in security_headers(handler.auth_cfg).items():
        handler.send_header(k, v)
    handler.send_header("Location", location)
    if location.startswith("/auth/google/callback") or "code=" in location:
        handler.send_header("Referrer-Policy", "no-referrer")
    for c in cookies or []:
        handler.send_header("Set-Cookie", c)
    handler.send_header("Content-Length", "0")
    handler.end_headers()


def maybe_gate(handler, route: str) -> bool:
    """Return True if request was handled (blocked)."""
    cfg: AuthConfig = handler.auth_cfg
    if not needs_auth(cfg, route):
        return False
    ctx = AuthContext(cfg, handler)
    if ctx.user:
        handler.auth_ctx = ctx
        return False
    if route.startswith("/api/"):
        _json(handler, 401, {"error": "auth_required", "login": "/login"})
        return True
    redirect(handler, login_redirect(route))
    return True


def handle_get(handler, route: str, query: dict) -> bool:
    cfg: AuthConfig = handler.auth_cfg
    static = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "app", "static")

    if route == "/health":
        _json(handler, 200, {"ok": True, "auth_mode": cfg.mode, "policy_version": cfg.policy_version})
        return True

    if route == "/api/v1/ext/capabilities":
        _json(handler, 200, extension_grants.capabilities(cfg))
        return True

    if route == "/api/auth/me":
        ctx = AuthContext(cfg, handler)
        if not cfg.auth_enabled:
            _json(handler, 200, {"mode": cfg.mode, "user": None, "auth_enabled": False})
            return True
        if not ctx.user:
            _json(handler, 200, {"mode": cfg.mode, "user": None, "auth_enabled": True})
            return True
        _json(
            handler,
            200,
            {
                "mode": cfg.mode,
                "auth_enabled": True,
                "user": {
                    "id": ctx.user["id"],
                    "email": ctx.user.get("email"),
                    "name": ctx.user.get("name"),
                    "picture": ctx.user.get("picture"),
                },
                "csrf": sessions.csrf_token(cfg, ctx.session_raw),
                "claim": store.claim_status(),
            },
        )
        return True

    if route in ("/login", "/login/"):
        path = os.path.join(static, "login.html")
        with open(path, encoding="utf-8") as fh:
            body = fh.read()
        handler.send_response(200)
        for k, v in security_headers(cfg).items():
            handler.send_header(k, v)
        handler.send_header("Content-Type", "text/html; charset=utf-8")
        data = body.encode("utf-8")
        handler.send_header("Content-Length", str(len(data)))
        handler.end_headers()
        handler.wfile.write(data)
        return True

    if route in ("/privacy", "/privacy/", "/terms", "/terms/", "/account", "/account/", "/connect", "/connect/", "/legal/regions", "/legal/regions/"):
        name = {
            "/privacy": "privacy.html",
            "/privacy/": "privacy.html",
            "/terms": "terms.html",
            "/terms/": "terms.html",
            "/account": "account.html",
            "/account/": "account.html",
            "/connect": "connect.html",
            "/connect/": "connect.html",
            "/legal/regions": "legal-regions.html",
            "/legal/regions/": "legal-regions.html",
        }[route]
        path = os.path.join(static, name)
        with open(path, encoding="utf-8") as fh:
            body = fh.read()
        return _send_html(handler, cfg, body)

    if route == "/auth/google/start":
        if cfg.mode != "cloud" or not cfg.google_ready:
            redirect(handler, "/login?error=google_unavailable")
            return True
        next_path = safe_next(query.get("next"), "/")
        url, state = oauth_google.start_login(cfg, next_path)
        cookie = build_set_cookie(cfg, cfg.oauth_cookie_name, state, max_age=600)
        redirect(handler, url, cookies=[cookie])
        return True

    if route == "/auth/google/callback":
        err = query.get("error")
        if err:
            redirect(handler, "/login?error=" + urllib.parse.quote(err))
            return True
        code = query.get("code") or ""
        state = query.get("state") or ""
        cookie_state = parse_cookies(handler.headers.get("Cookie")).get(cfg.oauth_cookie_name)
        if not code or not state or state != cookie_state:
            redirect(handler, "/login?error=oauth_state")
            return True
        try:
            identity, next_path = oauth_google.finish_login(cfg, code, state)
        except ValueError as exc:
            redirect(handler, "/login?error=" + urllib.parse.quote(str(exc)))
            return True
        raw = sessions.create_session(
            cfg,
            identity["user_id"],
            ua=handler.headers.get("User-Agent", ""),
            ip=handler.client_address[0] if handler.client_address else "",
        )
        cookies = [
            build_set_cookie(cfg, cfg.session_cookie_name, raw, max_age=cfg.session_absolute_days * 86400),
            clear_cookie(cfg, cfg.oauth_cookie_name),
        ]
        redirect(handler, safe_next(next_path, "/"), cookies=cookies)
        return True

    if route == "/auth/logout":
        ctx = AuthContext(cfg, handler)
        sessions.revoke_session(ctx.session_raw, ctx.user["id"] if ctx.user else None)
        redirect(handler, "/", cookies=[clear_cookie(cfg, cfg.session_cookie_name)])
        return True

    if route == "/auth/local/start":
        if cfg.mode != "local":
            redirect(handler, "/login?error=local_disabled")
            return True
        uid = store.ensure_local_user()
        raw = sessions.create_session(cfg, uid, ua=handler.headers.get("User-Agent", ""))
        cookies = [build_set_cookie(cfg, cfg.session_cookie_name, raw, max_age=cfg.session_absolute_days * 86400)]
        redirect(handler, safe_next(query.get("next"), "/"), cookies=cookies)
        return True

    if route == "/api/account/export":
        ctx = AuthContext(cfg, handler)
        if not ctx.session:
            _json(handler, 401, {"error": "auth_required"})
            return True
        try:
            blob = account.export_user(cfg, ctx.session)
        except PermissionError as exc:
            _json(handler, 403, {"error": str(exc)})
            return True
        handler.send_response(200)
        for k, v in security_headers(cfg).items():
            handler.send_header(k, v)
        handler.send_header("Content-Type", "application/zip")
        handler.send_header("Content-Disposition", 'attachment; filename="klivas-export.zip"')
        handler.send_header("Content-Length", str(len(blob)))
        handler.end_headers()
        handler.wfile.write(blob)
        return True

    return False


def _send_html(handler, cfg: AuthConfig, body: str) -> bool:
    data = body.encode("utf-8")
    handler.send_response(200)
    for k, v in security_headers(cfg).items():
        handler.send_header(k, v)
    handler.send_header("Content-Type", "text/html; charset=utf-8")
    handler.send_header("Content-Length", str(len(data)))
    handler.end_headers()
    handler.wfile.write(data)
    return True


def handle_post(handler, route: str, data: dict) -> bool:
    cfg: AuthConfig = handler.auth_cfg
    ctx = AuthContext(cfg, handler)

    if route == "/api/consent":
        region = str(data.get("region") or handler.headers.get("CF-IPCountry") or "")
        result = consent.save_consent(
            cfg,
            action=str(data.get("action") or "custom"),
            categories=data.get("categories") or {},
            user_id=ctx.user["id"] if ctx.user else None,
            region_hint=region,
        )
        pref_cookie = build_set_cookie(
            cfg,
            "klivas_consent",
            urllib.parse.quote(json.dumps({"v": cfg.policy_version, "c": result["categories"]})),
            max_age=365 * 86400,
            http_only=False,
        )
        _json(handler, 200, result, {"_set_cookies": [pref_cookie]})
        return True

    if route == "/api/account/delete":
        if not ctx.session:
            _json(handler, 401, {"error": "auth_required"})
            return True
        if not sessions.csrf_ok(cfg, ctx.session_raw, data.get("csrf") or handler.headers.get("X-CSRF-Token")):
            _json(handler, 403, {"error": "csrf"})
            return True
        try:
            result = account.delete_user(cfg, ctx.session)
        except PermissionError as exc:
            _json(handler, 403, {"error": str(exc)})
            return True
        _json(handler, 200, result, {"_set_cookies": [clear_cookie(cfg, cfg.session_cookie_name)]})
        return True

    if route == "/api/account/claim":
        if not ctx.session:
            _json(handler, 401, {"error": "auth_required"})
            return True
        if not sessions.csrf_ok(cfg, ctx.session_raw, data.get("csrf") or handler.headers.get("X-CSRF-Token")):
            _json(handler, 403, {"error": "csrf"})
            return True
        try:
            result = account.claim_local_data(cfg, ctx.session)
        except PermissionError as exc:
            _json(handler, 403, {"error": str(exc)})
            return True
        _json(handler, 200, result)
        return True

    if route == "/api/account/logout-all":
        if not ctx.session:
            _json(handler, 401, {"error": "auth_required"})
            return True
        sessions.revoke_all(ctx.user["id"])
        _json(handler, 200, {"ok": True}, {"_set_cookies": [clear_cookie(cfg, cfg.session_cookie_name)]})
        return True

    if route == "/api/v1/ext/pair/start":
        if not ctx.session:
            _json(handler, 401, {"error": "auth_required"})
            return True
        code = extension_grants.create_pairing_code(ctx.user["id"])
        _json(handler, 200, {"code": code, "expires_in": 600})
        return True

    if route == "/api/v1/ext/pair/redeem":
        try:
            payload = extension_grants.redeem_pairing(cfg, str(data.get("code") or ""), str(data.get("device") or ""))
        except ValueError as exc:
            _json(handler, 400, {"error": str(exc)})
            return True
        extension_grants.remember_access(payload["access_token"], payload, cfg)
        public = {k: v for k, v in payload.items() if not k.startswith("_")}
        _json(handler, 200, public)
        return True

    if route == "/api/v1/ext/token/refresh":
        try:
            payload = extension_grants.refresh_grant(cfg, str(data.get("refresh_token") or ""))
        except ValueError as exc:
            _json(handler, 401, {"error": str(exc)})
            return True
        public = {k: v for k, v in payload.items() if not k.startswith("_")}
        _json(handler, 200, public)
        return True

    if route == "/api/v1/ext/grants/revoke":
        if not ctx.session:
            _json(handler, 401, {"error": "auth_required"})
            return True
        extension_grants.revoke_grant(str(data.get("grant_id") or ""), ctx.user["id"])
        _json(handler, 200, {"ok": True})
        return True

    return False
