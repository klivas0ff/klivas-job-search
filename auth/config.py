from __future__ import annotations

import os
import secrets
from dataclasses import dataclass, field
from urllib.parse import urlparse


def _env(name: str, default: str = "") -> str:
    return (os.environ.get(name) or default).strip()


def _is_loopback_host(host: str) -> bool:
    h = (host or "").lower().split(":")[0]
    return h in ("127.0.0.1", "localhost", "::1", "")


@dataclass
class AuthConfig:
    mode: str = "off"
    public_base_url: str = "http://127.0.0.1:8765"
    google_client_id: str = ""
    google_client_secret: str = ""
    allowed_subs: set[str] = field(default_factory=set)
    owner_sub: str = ""
    csrf_secret: str = ""
    bind_host: str = "127.0.0.1"
    port: int = 8765
    multi_user: bool = False
    policy_version: str = "2026-11-26"
    session_sliding_days: int = 30
    session_absolute_days: int = 90
    step_up_minutes: int = 10
    ext_access_minutes: int = 15
    ext_refresh_sliding_days: int = 60
    ext_refresh_absolute_days: int = 180

    @property
    def secure_cookies(self) -> bool:
        return self.public_base_url.lower().startswith("https://")

    @property
    def session_cookie_name(self) -> str:
        return "__Host-klivas_session" if self.secure_cookies else "klivas_session"

    @property
    def oauth_cookie_name(self) -> str:
        return "__Host-klivas_oauth" if self.secure_cookies else "klivas_oauth"

    @property
    def csrf_cookie_name(self) -> str:
        return "__Host-klivas_csrf" if self.secure_cookies else "klivas_csrf"

    @property
    def auth_enabled(self) -> bool:
        return self.mode in ("local", "cloud")

    @property
    def google_ready(self) -> bool:
        return bool(self.google_client_id and self.google_client_secret)


def load_config(port: int | None = None) -> AuthConfig:
    port = int(port or _env("PORT", "8765") or "8765")
    public = _env("PUBLIC_BASE_URL", "http://127.0.0.1:%d" % port)
    parsed = urlparse(public)
    host_is_local = _is_loopback_host(parsed.hostname or "")
    mode = (_env("KLIVAS_AUTH_MODE") or "").lower()
    if not mode:
        mode = "cloud" if (public and not host_is_local) else "off"
    if mode not in ("off", "local", "cloud"):
        raise SystemExit("KLIVAS_AUTH_MODE must be off|local|cloud, got %r" % mode)

    bind = _env("KLIVAS_BIND", "127.0.0.1") or "127.0.0.1"
    if mode in ("off", "local") and not _is_loopback_host(bind):
        raise SystemExit(
            "AUTH_MODE=%s refuses non-loopback bind %r (fail-closed)" % (mode, bind)
        )
    if mode in ("off", "local") and public and not host_is_local:
        raise SystemExit(
            "AUTH_MODE=%s refuses PUBLIC_BASE_URL=%r (must be localhost)" % (mode, public)
        )

    allowed_raw = _env("KLIVAS_ALLOWED_SUBS")
    allowed = {x.strip() for x in allowed_raw.split(",") if x.strip()}
    csrf = _env("CSRF_SECRET") or _env("SESSION_SECRET") or secrets.token_hex(32)
    multi = _env("KLIVAS_MULTI_USER", "0") in ("1", "true", "yes")

    cfg = AuthConfig(
        mode=mode,
        public_base_url=public.rstrip("/"),
        google_client_id=_env("GOOGLE_CLIENT_ID"),
        google_client_secret=_env("GOOGLE_CLIENT_SECRET"),
        allowed_subs=allowed,
        owner_sub=_env("KLIVAS_OWNER_SUB"),
        csrf_secret=csrf,
        bind_host=bind,
        port=port,
        multi_user=multi,
    )
    if mode == "cloud" and not cfg.google_ready:
        print("  WARN: AUTH_MODE=cloud but GOOGLE_CLIENT_ID/SECRET missing")
    print("  AUTH_MODE=%s bind=%s public=%s multi_user=%s" % (
        cfg.mode, cfg.bind_host, cfg.public_base_url, cfg.multi_user))
    return cfg
