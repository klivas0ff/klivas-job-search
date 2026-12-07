"""Expose the role-aware ATS runner's local results in the main vacancies UI."""
import json
import os
import sqlite3
import subprocess
import sys
import time
from pathlib import Path

from scout.channels.contract import ChannelResult
from scout.role_filter import is_role_title, role_id

ROOT = Path(__file__).resolve().parents[1]


def collect():
    from scout.run_control import publish_progress
    home = ROOT / "ats_search"
    db = home / "state" / "scout.sqlite"
    db.parent.mkdir(parents=True, exist_ok=True)
    # Reuse today's completed crawl; keep full multi-hour crawls opt-in.
    reports = sorted((home / "runs").glob("*/report.json"), key=lambda p: p.stat().st_mtime)
    fresh = False
    if reports and db.exists() and time.time() - reports[-1].stat().st_mtime < 43200:
        report = json.loads(reports[-1].read_text())
        titles = [r.get("title", "") for r in report.get("accepted", [])]
        fresh = bool(titles) and all(is_role_title(t) for t in titles)
    if not fresh:
        publish_progress(channel="ats", label="ATS: проверка 32 бордов")
        log = ROOT / "out" / "scout" / "ats-search.log"
        log.parent.mkdir(parents=True, exist_ok=True)
        with log.open("a") as output:
            subprocess.run(
                [sys.executable, "-m", "claude_scout.runner.run_ats", "--seeds", "seeds/ats_smoke.json",
                 "--db", str(db), "--max-boards", "32", "--workers", "4", "--pause", "1"],
                cwd=home, env={**os.environ, "SCOUT_ROLE": role_id()}, stdout=output,
                stderr=subprocess.STDOUT, timeout=300, check=True,
            )
    jobs = []
    with sqlite3.connect(db) as conn:
        conn.row_factory = sqlite3.Row
        rows = conn.execute("""
            SELECT d.*, x.workplace, x.country FROM document d
            JOIN decision x ON x.document_id=d.id
            WHERE x.decision='accepted'
              AND x.id=(SELECT MAX(id) FROM decision WHERE document_id=d.id)
              AND d.id=(SELECT MAX(id) FROM document WHERE url=d.url)
        """)
        for row in rows:
            if not is_role_title(row["title"]):
                continue
            jobs.append({"title": row["title"], "url": row["url"], "company": row["company"],
                         "location": row["location"], "workplace": row["workplace"] or "unknown",
                         "geo": row["country"] or "", "ats": (row["source"] or "ats").split(":")[0],
                         "channel": "ats", "kind": "pm", "sources": [row["source"]],
                         "foundAt": row["fetched_at"], "needs_deep": False})
    out = ROOT / "out" / "scout"
    out.mkdir(parents=True, exist_ok=True)
    (out / "v3-jobs.json").write_text(json.dumps({"jobs": jobs, "role_id": role_id()}, ensure_ascii=False))
    publish_progress(channel="ats", done=len(jobs), total=len(jobs) or None, label=f"ATS: {len(jobs)} вакансий")
    return ChannelResult(jobs=jobs, report=[{"source": "ats_search", "cached": fresh, "jobs": len(jobs)}])
