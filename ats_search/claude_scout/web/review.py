"""Review of the ATS-tab verdicts: marks are kept in runs/audit/review-marks.json, never written to any board."""
from __future__ import annotations

import json
import os
import threading
from datetime import datetime, timezone
from pathlib import Path

AUDIT = Path(__file__).resolve().parents[2] / "runs" / "audit"
CHOICES = {"ok", "wrong", "unsure", ""}
_LOCK = threading.Lock()


def _read(path: Path, default):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return default


def data(audit: Path = AUDIT) -> dict:
    rows = [{"url": o["url"], "title": o["title"], "company": o.get("company") or "", "place": o.get("place") or "",
             "verdict": o["final"], "why": o["why"], "live": o.get("live_now") or "",
             "code": o["why"].split(":")[0] if o["why"].split(":")[0].isupper() else "прочитано мной"}
            for o in _read(audit / "final.json", [])]
    return {"rows": rows, "marks": _read(audit / "review-marks.json", {})}


def save(body: bytes, audit: Path = AUDIT) -> tuple[int, dict]:
    try:
        m = json.loads(body)
        url, mark, comment = str(m["url"]), str(m.get("mark", "")), str(m.get("comment", ""))[:1000]
    except (ValueError, KeyError, TypeError):
        return 400, {"error": "bad request"}
    if mark not in CHOICES or not url.startswith("http"):
        return 400, {"error": "bad mark"}
    with _LOCK:
        audit.mkdir(parents=True, exist_ok=True)
        path = audit / "review-marks.json"
        marks = _read(path, {})
        if mark or comment:
            marks[url] = {"mark": mark, "comment": comment, "at": datetime.now(timezone.utc).isoformat(timespec="seconds")}
        else:
            marks.pop(url, None)
        tmp = path.with_suffix(".tmp")
        tmp.write_text(json.dumps(marks, ensure_ascii=False, indent=1), encoding="utf-8")
        os.replace(tmp, path)
    return 200, {"saved": len(marks)}
