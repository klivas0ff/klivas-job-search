from __future__ import annotations

import json
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PATH = ROOT / "data" / "scout" / "closed-urls.json"
OUT = ROOT / "out" / "scout"
OUT_COPY = OUT / "closed-urls.json"


def _url_key(url):
    from scout.jobs_fresh import url_key

    return url_key(url)


def _empty():
    return {"version": 1, "urls": {}}


def load():
    if not PATH.exists():
        return _empty()
    try:
        payload = json.loads(PATH.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return _empty()
    if not isinstance(payload, dict):
        return _empty()
    payload.setdefault("version", 1)
    payload.setdefault("urls", {})
    if not isinstance(payload["urls"], dict):
        payload["urls"] = {}
    return payload


def save(payload):
    PATH.parent.mkdir(parents=True, exist_ok=True)
    OUT.mkdir(parents=True, exist_ok=True)
    text = json.dumps(payload, ensure_ascii=False, indent=2) + "\n"
    PATH.write_text(text, encoding="utf-8")
    OUT_COPY.write_text(text, encoding="utf-8")
    return payload


def closed_keys(payload=None):
    data = payload or load()
    return set(data.get("urls") or {})


def is_closed(url: str, payload=None) -> bool:
    key = _url_key(url)
    return bool(key) and key in closed_keys(payload)


def add_urls(rows, reason: str = "inactive"):
    payload = load()
    now = time.time()
    for row in rows or []:
        if isinstance(row, str):
            url, title, source = row, "", ""
        else:
            url = row.get("url") or ""
            title = row.get("title") or ""
            source = row.get("source") or ""
        key = _url_key(url)
        if not key:
            continue
        current = payload["urls"].get(key) or {}
        current.update(
            {
                "url": (url or "").split("?")[0].split("#")[0],
                "title": title or current.get("title") or "",
                "reason": reason or current.get("reason") or "inactive",
                "source": source or current.get("source") or "",
                "updated_at": now,
            }
        )
        if "created_at" not in current:
            current["created_at"] = now
        payload["urls"][key] = current
    return save(payload)
