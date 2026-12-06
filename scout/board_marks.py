"""Server-side board marks (✓ / ★). Survives browser localStorage wipe."""

from __future__ import annotations

import json
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PATH = ROOT / "data" / "scout" / "board-marks.json"


def _empty():
    return {
        "version": 1,
        "dismissed_urls": [],
        "dismissed_companies": [],
        "starred_urls": [],
        "updated_at": 0,
    }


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
    for key in ("dismissed_urls", "dismissed_companies", "starred_urls"):
        rows = payload.get(key) or []
        payload[key] = [str(item) for item in rows if item] if isinstance(rows, list) else []
    return payload


def save(payload):
    data = _empty()
    data.update(payload if isinstance(payload, dict) else {})
    for key in ("dismissed_urls", "dismissed_companies", "starred_urls"):
        rows = data.get(key) or []
        # unique, stable order
        seen = set()
        clean = []
        for item in rows:
            text = str(item or "").strip()
            if not text or text in seen:
                continue
            seen.add(text)
            clean.append(text)
        data[key] = clean
    data["updated_at"] = time.time()
    PATH.parent.mkdir(parents=True, exist_ok=True)
    PATH.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return data


def merge(incoming):
    current = load()
    if not isinstance(incoming, dict):
        return current
    for key in ("dismissed_urls", "dismissed_companies", "starred_urls"):
        extra = incoming.get(key) or []
        if not isinstance(extra, list):
            continue
        merged = list(current.get(key) or [])
        seen = set(merged)
        for item in extra:
            text = str(item or "").strip()
            if text and text not in seen:
                merged.append(text)
                seen.add(text)
        current[key] = merged
    return save(current)
