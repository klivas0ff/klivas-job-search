import json
import sys
import time
from pathlib import Path

ATS_SEARCH_PATH = Path(__file__).resolve().parents[1] / "ats_search"
if str(ATS_SEARCH_PATH) not in sys.path:
    sys.path.insert(0, str(ATS_SEARCH_PATH))

from claude_scout.bridge import fetchers

from ashby import load_board as load_ashby
from discover import from_apply_url, from_career_html, from_index
from pipeline import blocked_linkedin_task, load_board, matched_query_ids, publication
from policy import decide
from search import plain, stamp_now
from showcase import write_outputs
from store import connect, remember_board, save_pipeline_candidate, save_pipeline_task, save_raw

ASHBY_BOARDS = ("leovegasgroup", "singu", "wearebeyondsports")


def greenhouse_jobs(board: str) -> tuple[list[dict], str]:
    jobs, error = load_board(board)
    if error:
        return [], error
    rows = []
    for job in jobs:
        rows.append({
            "id": str(job.get("id") or ""),
            "title": job.get("title") or "",
            "location": (job.get("location") or {}).get("name") or "",
            "description": plain(job.get("content") or ""),
            "url": job.get("absolute_url") or "",
        })
    return [row for row in rows if row["id"]], ""


FETCHERS = {"greenhouse": greenhouse_jobs, "ashby": load_ashby}
FETCHERS.update(fetchers())


def discover_boards(*chunks: str) -> list[tuple[str, str, str]]:
    found = []
    for chunk in chunks:
        for item in from_index(chunk):
            found.append((*item, "index"))
        for item in from_career_html(chunk):
            found.append((*item, "career"))
        single = from_apply_url(chunk)
        if single:
            found.append((*single, "apply"))
    return list(dict.fromkeys(found))


def crawl(boards: list[tuple[str, str]], fetchers: dict | None = None, pause: float = 0.0, linkedin: dict | None = None) -> dict:
    fetchers = fetchers or FETCHERS
    stamp = stamp_now()
    run_id = f"cursor-q-{stamp}"
    conn = connect()
    stored = []
    if linkedin is None:
        save_pipeline_task(conn, blocked_linkedin_task(run_id, stamp))
        save_pipeline_task(conn, {**blocked_linkedin_task(run_id, stamp), "task_id": f"{run_id}:posts", "query_id": "posts", "query": "posts", "source": "linkedin-posts"})
    else:
        for index, task in enumerate(linkedin.get("tasks") or []):
            save_pipeline_task(conn, {
                "task_id": f"{run_id}:{task['source']}:{task['query_id']}:{task['requested_country']}:{index}",
                "run_id": run_id,
                "created_at": stamp,
                **task,
            })
        for document in linkedin.get("documents") or []:
            result = decide(document.get("title") or "", document.get("location") or "", document.get("description") or "")
            published, hold = publication(result["decision"])
            row = {
                "run_id": run_id,
                "source": document["source"],
                "source_job_id": document["id"],
                "canonical_url": document.get("url") or "",
                "company": document.get("company") or "",
                "title": document.get("title") or "",
                "raw_location": document.get("location") or "unknown",
                "raw_description": document.get("description") or "",
                "matched_queries": json.dumps(matched_query_ids(document.get("title") or "")),
                "decision": result["decision"],
                "workplace": result["work_mode"],
                "reason_codes": json.dumps(result["reason_codes"], ensure_ascii=False),
                "evidence": json.dumps(result["evidence"], ensure_ascii=False),
                "published": published,
                "hold_reason": hold,
            }
            save_pipeline_candidate(conn, row)
            save_raw(conn, {
                "source_id": document["source"],
                "source_job_id": document["id"],
                "url": row["canonical_url"],
                "company": row["company"],
                "title": row["title"],
                "location": row["raw_location"],
                "description": row["raw_description"],
                "run_id": run_id,
                "fetched_at": stamp,
            })
            stored.append(row)
    for index, (platform, slug) in enumerate(boards):
        if pause and index:
            time.sleep(pause)
        fetcher = fetchers[platform]
        jobs, error = fetcher(slug)
        status = "error" if error else "active" if jobs else "empty"
        remember_board(conn, {
            "platform": platform,
            "slug": slug,
            "status": status,
            "error_code": error,
            "last_checked": stamp,
            "last_ok_at": stamp if not error else None,
            "jobs_seen": len(jobs),
            "run_id": run_id,
            "discovered_via": "seed",
        })
        matched = []
        missing = 0
        for job in jobs:
            query_ids = matched_query_ids(job["title"])
            if not query_ids:
                continue
            description = job.get("description") or ""
            if not description:
                missing += 1
            result = decide(job["title"], job.get("location") or "", description)
            published, hold = publication(result["decision"])
            row = {
                "run_id": run_id,
                "source": platform,
                "source_job_id": job["id"],
                "canonical_url": job.get("url") or "",
                "company": slug,
                "title": job["title"],
                "raw_location": job.get("location") or "unknown",
                "raw_description": description,
                "matched_queries": json.dumps(query_ids),
                "decision": result["decision"],
                "workplace": result["work_mode"],
                "reason_codes": json.dumps(result["reason_codes"], ensure_ascii=False),
                "evidence": json.dumps(result["evidence"], ensure_ascii=False),
                "published": published,
                "hold_reason": hold,
            }
            save_pipeline_candidate(conn, row)
            save_raw(conn, {
                "source_id": platform,
                "source_job_id": job["id"],
                "url": row["canonical_url"],
                "company": slug,
                "title": job["title"],
                "location": row["raw_location"],
                "description": description,
                "run_id": run_id,
                "fetched_at": stamp,
            })
            matched.append(row)
            stored.append(row)
        if error:
            coverage, stop = "FAILED", "error"
        elif missing:
            coverage, stop = "PARTIAL", "partial"
        else:
            coverage, stop = "SUCCESS", "exhausted"
        save_pipeline_task(conn, {
            "task_id": f"{run_id}:{platform}:{slug}",
            "run_id": run_id,
            "query_id": platform,
            "query": slug,
            "requested_country": "unscoped",
            "source": platform,
            "coverage": coverage,
            "stop_reason": stop,
            "reported_total": len(jobs),
            "pages_visited": 0 if error else 1,
            "cards_seen": len(jobs),
            "unique_ids": len(matched),
            "details_missing": missing,
            "http_ok": 0 if error else 1,
            "http_429": 0,
            "created_at": stamp,
        })
    conn.commit()
    tasks = [dict(row) for row in conn.execute("SELECT * FROM pipeline_task WHERE run_id = ?", (run_id,))]
    report = write_outputs(conn, run_id, tasks, stored, Path(__file__).resolve().parent / "data")
    conn.close()
    return {"run_id": run_id, "stored": len(stored), "report": report}
