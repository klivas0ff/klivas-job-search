from __future__ import annotations

from http.cookies import SimpleCookie
from typing import Iterable

from auth.config import AuthConfig


def parse_cookies(header: str | None) -> dict[str, str]:
    if not header:
        return {}
    jar = SimpleCookie()
    try:
        jar.load(header)
    except Exception:
        return {}
    return {k: morsel.value for k, morsel in jar.items()}


def build_set_cookie(
    cfg: AuthConfig,
    name: str,
    value: str,
    *,
    max_age: int,
    http_only: bool = True,
    path: str = "/",
) -> str:
    parts = [
        "%s=%s" % (name, value),
        "Path=%s" % path,
        "Max-Age=%d" % max_age,
        "SameSite=Lax",
    ]
    if http_only:
        parts.append("HttpOnly")
    if cfg.secure_cookies:
        parts.append("Secure")
    return "; ".join(parts)


def clear_cookie(cfg: AuthConfig, name: str) -> str:
    return build_set_cookie(cfg, name, "", max_age=0)


def merge_set_cookie(extra: dict | None, cookies: Iterable[str]) -> dict:
    out = dict(extra or {})
    values = list(cookies)
    if not values:
        return out
    if len(values) == 1:
        out["Set-Cookie"] = values[0]
        return out
    # BaseHTTPRequestHandler supports one Set-Cookie via send_header repeatedly;
    # callers that need multiple should use send_headers list. Store as list marker.
    out["_set_cookies"] = values
    return out
