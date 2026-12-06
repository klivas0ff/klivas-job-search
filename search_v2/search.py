import html
import json
import re
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone

from policy import decide
from store import connect, save_decision, save_raw, save_task

BOARDS = (
    "canonical",
    "gitlab",
    "elastic",
    "mozilla",
    "cloudflare",
    "contentful",
    "automattic",
    "datadog",
    "stripe",
    "shopify",
    "notion",
    "intercom",
)


def plain(value: str) -> str:
    text = value or ""
    for _ in range(2):
        text = html.unescape(text)
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", text)).strip()


def stamp_now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def run_board(conn, board: str, run_id: str, stamp: str) -> dict:
    url = f"https://boards-api.greenhouse.io/v1/boards/{board}/jobs?content=true"
    request = urllib.request.Request(url, headers={"User-Agent": "cursor-qa-search/2"})
    task = {
        "task_id": f"{run_id}:{board}",
        "run_id": run_id,
        "source_id": "greenhouse",
        "query": board,
        "reported_total": 0,
        "pages_visited": 0,
        "cards_seen": 0,
        "unique_ids": 0,
        "details_missing": 0,
        "stop_reason": "error",
        "error": "",
        "created_at": stamp,
    }
    try:
        with urllib.request.urlopen(request, timeout=20) as response:
            payload = json.loads(response.read().decode("utf-8"))
    except (urllib.error.URLError, TimeoutError, json.JSONDecodeError) as exc:
        task["error"] = exc.__class__.__name__
        save_task(conn, task)
        return task
    jobs = payload.get("jobs") or []
    seen = set()
    task["pages_visited"] = 1
    task["reported_total"] = len(jobs)
    task["cards_seen"] = len(jobs)
    for job in jobs:
        job_id = str(job.get("id") or "")
        if not job_id or job_id in seen:
            continue
        seen.add(job_id)
        description = plain(job.get("content") or "")
        if not description:
            task["details_missing"] += 1
        title = job.get("title") or ""
        location = (job.get("location") or {}).get("name") or ""
        result = decide(title, location, description)
        save_raw(
            conn,
            {
                "source_id": "greenhouse",
                "source_job_id": job_id,
                "url": job.get("absolute_url") or "",
                "company": board,
                "title": title,
                "location": location,
                "description": description,
                "run_id": run_id,
                "fetched_at": stamp,
            },
        )
        save_decision(
            conn,
            {
                "source_id": "greenhouse",
                "source_job_id": job_id,
                "policy_version": result["policy_version"],
                "decision": result["decision"],
                "work_mode": result["work_mode"],
                "reason_codes": json.dumps(result["reason_codes"], ensure_ascii=False),
                "evidence": json.dumps(result["evidence"], ensure_ascii=False),
                "sort_rank": result["sort_rank"],
                "decided_at": stamp,
            },
        )
    task["unique_ids"] = len(seen)
    task["stop_reason"] = "exhausted"
    task["error"] = ""
    save_task(conn, task)
    return task


def fetch(limit_boards: int = 12) -> dict:
    stamp = stamp_now()
    run_id = f"cursor-{stamp}"
    conn = connect()
    tasks = []
    for index, board in enumerate(BOARDS[:limit_boards]):
        if index:
            time.sleep(0.4)
        tasks.append(run_board(conn, board, run_id, stamp))
    conn.commit()
    conn.close()
    return {
        "run_id": run_id,
        "stored_boards": len(tasks),
        "errors": [task["query"] for task in tasks if task["stop_reason"] != "exhausted"],
        "details_missing": sum(task["details_missing"] for task in tasks),
        "fetched_at": stamp,
    }


def redecide() -> int:
    conn = connect()
    rows = conn.execute("SELECT source_id, source_job_id, title, location, description FROM raw_candidate").fetchall()
    stamp = stamp_now()
    for row in rows:
        result = decide(row["title"] or "", row["location"] or "", row["description"] or "")
        save_decision(
            conn,
            {
                "source_id": row["source_id"],
                "source_job_id": row["source_job_id"],
                "policy_version": result["policy_version"],
                "decision": result["decision"],
                "work_mode": result["work_mode"],
                "reason_codes": json.dumps(result["reason_codes"], ensure_ascii=False),
                "evidence": json.dumps(result["evidence"], ensure_ascii=False),
                "sort_rank": result["sort_rank"],
                "decided_at": stamp,
            },
        )
    conn.commit()
    conn.close()
    return len(rows)


def clean_stored() -> int:
    conn = connect()
    rows = conn.execute("SELECT source_id, source_job_id, description FROM raw_candidate").fetchall()
    for row in rows:
        conn.execute(
            "UPDATE raw_candidate SET description = ? WHERE source_id = ? AND source_job_id = ?",
            (plain(row["description"] or ""), row["source_id"], row["source_job_id"]),
        )
    conn.commit()
    conn.close()
    return redecide()


if __name__ == "__main__":
    print(json.dumps(fetch(), ensure_ascii=False))
