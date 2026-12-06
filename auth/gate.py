from __future__ import annotations

import urllib.parse

from auth.config import AuthConfig

PUBLIC_PREFIXES = (
    "/",
    "/login",
    "/privacy",
    "/terms",
    "/cookies",
    "/legal",
    "/auth/",
    "/static/",
    "/health",
    "/api/v1/ext/capabilities",
    "/api/auth/",
    "/api/consent",
)

PROTECTED_PREFIXES = (
    "/vacancies",
    "/app",
    "/otkliki",
    "/api/",
    "/cv",
    "/letter",
    "/base.pdf",
    "/cv-preview",
)


def is_public(path: str) -> bool:
    if path in ("/", "/index.html", "/hub.html", "/favicon.ico"):
        return True
    for p in PUBLIC_PREFIXES:
        if p != "/" and (path == p or path.startswith(p.rstrip("/") + "/") or path == p.rstrip("/")):
            return True
    if path.startswith("/static/"):
        return True
    return False


def needs_auth(cfg: AuthConfig, path: str) -> bool:
    if not cfg.auth_enabled:
        return False
    if is_public(path):
        return False
    for p in PROTECTED_PREFIXES:
        if path == p or path.startswith(p):
            return True
    return False


def safe_next(raw: str | None, default: str = "/") -> str:
    if not raw:
        return default
    value = urllib.parse.unquote(raw)
    if not value.startswith("/") or value.startswith("//") or value.startswith("/\\"):
        return default
    if "\\" in value or "://" in value or "\x00" in value:
        return default
    if any(ord(ch) < 32 for ch in value):
        return default
    allowed = ("/", "/vacancies", "/app", "/otkliki", "/account", "/connect", "/privacy", "/terms")
    if not any(value == a or value.startswith(a + "/") or value.startswith(a + "?") for a in allowed):
        if value.startswith("/login"):
            return default
        return default
    return value.split("#")[0][:512]


def login_redirect(next_path: str) -> str:
    q = urllib.parse.urlencode({"next": safe_next(next_path, "/vacancies/")})
    return "/login?" + q
