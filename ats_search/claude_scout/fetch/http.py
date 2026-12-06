"""HTTP client (KF-5): retry with backoff, Retry-After, per-host limit, error != empty.

Identifies itself honestly (no browser spoofing). Never posts forms.
"""

from __future__ import annotations

import json
import random
import ssl
import threading
import time
import urllib.error
import urllib.request
from dataclasses import dataclass
from urllib.parse import urlparse


USER_AGENT = "claude-scout/0.1 (personal job search; local, low-rate)"
RETRY_STATUS = {429, 500, 502, 503, 504}
# hosts that are not requested by this client
FORBIDDEN_DOMAINS = ("peopleforce.io",)


@dataclass
class Response:
    url: str
    status: int
    body: str
    error: str = ""
    attempts: int = 1

    @property
    def ok(self) -> bool:
        return self.status == 200 and not self.error

    def json(self):
        return json.loads(self.body)


class HttpClient:
    def __init__(self, timeout: float = 15, per_host: int = 2, retries: int = 3, backoff: float = 1.5,
                 max_wait: float = 60, user_agent: str = USER_AGENT, sleep=time.sleep):
        self.timeout, self.retries, self.backoff, self.max_wait = timeout, retries, backoff, max_wait
        self.per_host, self.user_agent, self.sleep = per_host, user_agent, sleep
        self._ctx = ssl.create_default_context()
        self._lock = threading.Lock()
        self._slots: dict[str, threading.Semaphore] = {}

    def _slot(self, host: str) -> threading.Semaphore:
        with self._lock:
            return self._slots.setdefault(host, threading.Semaphore(self.per_host))

    def _wait(self, attempt: int, retry_after: str | None) -> float:
        if retry_after:
            try:
                return min(self.max_wait, float(retry_after))
            except ValueError:
                pass
        return min(self.max_wait, self.backoff * (2 ** attempt) + random.uniform(0, 0.5))

    def get(self, url: str, limit: int = 2_000_000, headers: dict | None = None, data: bytes | None = None) -> Response:
        host = urlparse(url).netloc.lower()
        name = urlparse(url).hostname or ""
        if any(name == d or name.endswith("." + d) for d in FORBIDDEN_DOMAINS):
            return Response(url, 0, "", "not asked: host excluded", 0)
        hdrs = {"User-Agent": self.user_agent, "Accept": "application/json, text/html;q=0.9, */*;q=0.5",
                "Accept-Language": "en;q=0.9"}
        hdrs.update(headers or {})
        last = Response(url, 0, "", "not attempted", 0)
        for attempt in range(self.retries + 1):
            retry_after = None
            with self._slot(host):
                try:
                    req = urllib.request.Request(url, headers=hdrs, data=data)
                    with urllib.request.urlopen(req, timeout=self.timeout, context=self._ctx) as resp:
                        body = resp.read(limit).decode("utf-8", "replace")
                        return Response(resp.geturl(), resp.status, body, "", attempt + 1)
                except urllib.error.HTTPError as exc:
                    retry_after = exc.headers.get("Retry-After") if exc.headers else None
                    last = Response(url, exc.code, "", f"http {exc.code}", attempt + 1)
                    if exc.code not in RETRY_STATUS:
                        return last
                except (urllib.error.URLError, TimeoutError, ConnectionError, OSError) as exc:
                    last = Response(url, 0, "", f"{type(exc).__name__}: {getattr(exc, 'reason', exc)}", attempt + 1)
            if attempt < self.retries:
                self.sleep(self._wait(attempt, retry_after))
        return last
