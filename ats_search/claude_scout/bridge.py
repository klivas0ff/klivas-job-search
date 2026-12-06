"""Adapter between the ATS readers and flat-row consumers (Cursor v2 catalog.FETCHERS).

A fetcher takes a board slug and returns ([{id, title, location, description, url}], error).
An empty error with an empty list means the board is really empty; a non-empty error means it was not read.
"""

from __future__ import annotations

from typing import Callable

from claude_scout.channels.ats import ADAPTERS, DETAIL_ADAPTERS
from claude_scout.fetch.http import HttpClient
from claude_scout.runner.run_ats import qa_family

PLATFORMS = sorted(ADAPTERS)

_client: HttpClient | None = None


def _http() -> HttpClient:
    global _client
    if _client is None:
        _client = HttpClient(timeout=25, per_host=2, retries=2, backoff=3)
    return _client


def fetch_board(platform: str, slug: str, client=None) -> tuple[list[dict], str]:
    if platform not in ADAPTERS:
        return [], f"unknown platform {platform}"
    client = client or _http()
    extra = (qa_family,) if platform in DETAIL_ADAPTERS else ()  # full text only for QA-family titles
    postings, error = ADAPTERS[platform](client, slug, *extra)
    if error:
        return [], error
    rows = [{"id": str(p.job_id), "title": p.title or "", "location": p.location or "",
             "description": p.text or "", "url": p.url or ""} for p in postings]
    return [r for r in rows if r["id"] or r["url"]], ""


def fetchers() -> dict[str, Callable[[str], tuple[list[dict], str]]]:
    return {platform: (lambda slug, _p=platform: fetch_board(_p, slug)) for platform in PLATFORMS}
