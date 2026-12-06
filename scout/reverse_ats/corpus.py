"""Build historical ATS seed corpus (≥98) without mutating live UI."""

from __future__ import annotations

import json
import subprocess
from pathlib import Path

from scout.jobs_fresh import url_key
from scout.source_taxonomy import ats_from_url

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "out" / "ab" / "reverse-ats-v2"


def _norm_job(job, origin):
    if not isinstance(job, dict):
        return None
    url = (job.get("url") or "").split("#")[0].split("?")[0].strip()
    if not url:
        return None
    ats = (job.get("ats") or "").strip().lower() or ats_from_url(url)
    if not ats and job.get("channel") != "ats":
        return None
    if not ats:
        return None
    return {
        "url": url,
        "title": job.get("title") or "",
        "company": job.get("company") or "",
        "location": job.get("location") or job.get("geo") or "",
        "ats": ats,
        "origin": origin,
        "status": job.get("status") or "seed",
    }


def _add(bucket, job, origin):
    row = _norm_job(job, origin)
    if not row:
        return
    key = url_key(row["url"])
    if not key or key in bucket:
        return
    bucket[key] = row


def from_git_checkpoint(bucket, ref="538ec41"):
    raw = subprocess.check_output(["git", "show", f"{ref}:out/scout/v3-jobs.json"], cwd=ROOT)
    payload = json.loads(raw)
    for job in payload.get("jobs") or []:
        _add(bucket, job, f"git:{ref}")


def from_live_ats(bucket):
    path = ROOT / "out" / "scout" / "v3-jobs.json"
    if not path.exists():
        return
    payload = json.loads(path.read_text(encoding="utf-8"))
    for job in payload.get("jobs") or []:
        _add(bucket, {**job, "status": "visible"}, "live:v3-jobs")


def from_board(bucket):
    path = ROOT / "out" / "scout" / "v2-data.json"
    if not path.exists():
        return
    payload = json.loads(path.read_text(encoding="utf-8"))
    for job in payload.get("jobs") or []:
        if job.get("channel") == "ats" or job.get("ats") or ats_from_url(job.get("url") or ""):
            _add(bucket, {**job, "status": "board"}, "live:v2-board")


def from_applications(bucket):
    path = ROOT / "data" / "applications.json"
    if not path.exists():
        return
    rows = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(rows, list):
        return
    for app in rows:
        url = app.get("url") or app.get("link") or ""
        ats = ats_from_url(url)
        if not ats:
            continue
        _add(
            bucket,
            {
                "url": url,
                "title": app.get("title") or app.get("role") or "",
                "company": app.get("company") or "",
                "location": app.get("location") or "",
                "ats": ats,
                "status": "applied",
            },
            "applications",
        )


def from_ab_artifacts(bucket):
    root = ROOT / "out" / "ab"
    if not root.exists():
        return
    for path in root.rglob("*.json"):
        name = path.name.lower()
        if not any(x in name for x in ("ats", "novel", "jobs")):
            continue
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            continue
        jobs = data if isinstance(data, list) else data.get("jobs") or data.get("novel") or []
        if not isinstance(jobs, list):
            continue
        for job in jobs:
            if isinstance(job, dict) and (job.get("ats") or job.get("channel") == "ats" or ats_from_url(job.get("url") or "")):
                _add(bucket, job, f"ab:{path.relative_to(ROOT)}")


def build_corpus():
    bucket = {}
    from_git_checkpoint(bucket)
    from_live_ats(bucket)
    from_board(bucket)
    from_applications(bucket)
    from_ab_artifacts(bucket)
    rows = sorted(bucket.values(), key=lambda r: (r.get("ats") or "", r.get("company") or "", r.get("title") or ""))
    OUT.mkdir(parents=True, exist_ok=True)
    payload = {
        "generated": __import__("datetime").datetime.now(__import__("datetime").timezone.utc).replace(microsecond=0).isoformat(),
        "count": len(rows),
        "by_ats": {},
        "seeds": rows,
    }
    for row in rows:
        payload["by_ats"][row["ats"]] = payload["by_ats"].get(row["ats"], 0) + 1
    path = OUT / "SEED-CORPUS.json"
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return payload


if __name__ == "__main__":
    result = build_corpus()
    print(json.dumps({"count": result["count"], "by_ats": result["by_ats"]}, ensure_ascii=False, indent=2))
