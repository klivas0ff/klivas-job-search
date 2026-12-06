#!/usr/bin/env python3
"""Boards + posts + ATS refresh. No DuckDuckGo (hangs). Does not touch :8765 process."""

from __future__ import annotations

import json
import sys

from scout import board_enrich
from scout.cycle import BOARDS, FRESH, _feeds, _pack, _posts, _publish_posts
from scout.http_client import HttpClient
from scout.job_boards import djinni_qa, dou_qa
from scout.jobs_fresh import merge
from scout.qa_match import load_role
from scout.v2_open import _rows
from scout.v3_ats import run as ats_run


def main():
    print("=== boards+feeds ===", flush=True)
    client = HttpClient(timeout=15, per_host=1)
    role = load_role()
    rows = []
    feed_rows, feed_report = _feeds(client, role)
    rows.extend(feed_rows)
    for row in feed_report:
        print("feed", row, flush=True)
    for name, reader in (
        ("djinni", lambda: djinni_qa(client, role, pages=1)),
        ("dou", lambda: dou_qa(client, role, extra_pages=1)),
    ):
        found, card = reader()
        print(json.dumps(card, ensure_ascii=False), flush=True)
        for row in found:
            packed = _pack(
                row.get("title"),
                row.get("url"),
                row.get("company"),
                row.get("location"),
                name,
                row.get("remote"),
            )
            if packed:
                rows.append(packed)
    for name, url in BOARDS:
        if url.rstrip("/").endswith(".json") or "teamtailor.com/jobs.json" in url:
            from scout.boards import teamtailor_feed_jobs

            found = teamtailor_feed_jobs(client, url)
            body, status = "", (200 if found else 0)
        else:
            fetched = client.get(url, limit=400_000, timeout=15)
            body, status = fetched.get("body") or "", fetched.get("status")
            found = _rows(body, fetched.get("url") or url, name, role)
        print(json.dumps({"source": name, "http": status, "qa": len(found)}, ensure_ascii=False), flush=True)
        for row in found:
            job_url = row.get("url") or ""
            blurb = board_enrich.card_window(body, job_url) if body else ""
            if job_url and (board_enrich.is_rocketship(job_url, name) or not blurb):
                detail = client.get(job_url, limit=220_000, timeout=12)
                blurb = detail.get("body") or blurb or ""
            packed = _pack(
                row.get("title"),
                job_url,
                row.get("company") or name,
                row.get("location"),
                name,
                blurb=blurb,
            )
            if packed:
                rows.append(packed)
    FRESH.write_text(json.dumps({"jobs": rows}, ensure_ascii=False), encoding="utf-8")
    added = merge()
    print("board_jobs", len(rows), "merged_new", len(added), flush=True)

    print("=== posts ===", flush=True)
    posts, _ = _posts(client)
    print("posts_added", len(_publish_posts(posts)), flush=True)

    print("=== ats refresh ===", flush=True)
    result = ats_run(google=False)
    print("ats_kept", len(result.get("jobs") or []), flush=True)
    print("DONE", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
