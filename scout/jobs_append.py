"""Append-only merge: novel jobs onto live board without purge/delete."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

from scout.jobs_fresh import OUT, PAGE, JSONL, _known, _already, url_key
from scout.closed_urls import load as load_closed
from scout.company_suppress import load as load_suppress, seed_from_applications
from scout.job_identity import company_key, load_applications, title_key
from scout.logio import append_jsonl
from scout.v2_match import dropped
from scout.v2_page import write_v2


def _stamp():
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def append_novel(jobs, *, payload=None, write=True):
    seed_from_applications()
    payload = payload if payload is not None else _load()
    before = len(payload.get("jobs") or [])
    urls, names = _known(payload)
    applications = load_applications()
    suppress = load_suppress()
    closed = load_closed()
    added = []
    seen = set()
    for job in jobs or []:
        if not isinstance(job, dict):
            continue
        if dropped(job.get("title") or "") or "<" in (job.get("title") or ""):
            continue
        key = url_key(job.get("url"))
        if not key or key in seen:
            continue
        if _already(job, urls, names, applications, suppress, closed):
            continue
        seen.add(key)
        urls.add(key)
        firm = company_key(job.get("company"))
        title = title_key(job.get("title"))
        if firm and title:
            names.add((firm, title))
        row = dict(job)
        row["url"] = (row.get("url") or "").split("#")[0].split("?")[0]
        row["foundAt"] = _stamp()
        if not row.get("sources"):
            via = row.get("via") or row.get("ats") or "search"
            row["sources"] = [via]
        from scout.workplace_infer import fill_row

        row = fill_row(row)
        added.append(row)
        append_jsonl(JSONL, row)
    if added and write:
        payload["jobs"] = added + (payload.get("jobs") or [])
        payload["generated"] = datetime.now().date().isoformat()
        write_v2(PAGE, payload)
        (OUT / "v2-data.json").write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return {
        "added": len(added),
        "before": before,
        "after": before + len(added),
        "titles": [j.get("title") for j in added[:40]],
        "purged": 0,
    }


def _load():
    if (OUT / "v2-data.json").exists():
        try:
            return json.loads((OUT / "v2-data.json").read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            pass
    from scout.jobs_fresh import load_page

    return load_page()
