import json
from datetime import datetime, timezone
from pathlib import Path


OUT = Path(__file__).resolve().parents[1] / "out" / "scout"
PATH = OUT / "post-triage.json"


def _key(url):
    return (url or "").split("?")[0].rstrip("/")


def load():
    if not PATH.exists():
        return {}
    try:
        payload = json.loads(PATH.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}
    rows = payload.get("posts") if isinstance(payload, dict) else None
    if not isinstance(rows, dict):
        return {}
    return clean(rows)


def clean(rows):
    if not isinstance(rows, dict):
        return {}
    cleaned = {}
    for url, row in rows.items():
        key = _key(url)
        if not key.startswith("http") or len(key) > 500 or not isinstance(row, dict):
            continue
        verdict = row.get("verdict") or ""
        if verdict not in {"", "pass"}:
            verdict = ""
        cleaned[key] = {
            "title": str(row.get("title") or "")[:200],
            "verdict": verdict,
            "passedAt": str(row.get("passedAt") or "")[:40],
            "reason": str(row.get("reason") or "")[:400],
        }
    return cleaned


def save(rows):
    cleaned = clean(rows)
    OUT.mkdir(parents=True, exist_ok=True)
    tmp = PATH.with_suffix(".json.tmp")
    tmp.write_text(json.dumps({"posts": cleaned}, ensure_ascii=False, indent=2), encoding="utf-8")
    tmp.replace(PATH)
    return cleaned


def passed_urls():
    return {url for url, row in load().items() if row.get("verdict") == "pass"}


def mark_passed(posts, reason):
    rows = load()
    stamp = datetime.now(timezone.utc).replace(microsecond=0).isoformat()
    for post in posts:
        key = _key(post.get("url"))
        if not key:
            continue
        current = rows.get(key) or {}
        rows[key] = {
            "title": post.get("title") or current.get("title") or "",
            "verdict": "pass",
            "passedAt": current.get("passedAt") or stamp,
            "reason": reason,
        }
    return save(rows)
