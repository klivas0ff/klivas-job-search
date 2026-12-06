import json
import re
import time
import urllib.error
import urllib.request

from policy import decide
from search import BOARDS, plain, stamp_now
from store import connect, save_pipeline_candidate, save_pipeline_task

QUERIES = (
    ("Q01", "Senior QA"),
    ("Q02", "QA Engineer"),
    ("Q03", "Quality Assurance"),
    ("Q04", "Senior Quality Assurance"),
    ("Q05", "Tester"),
)

EU_BOARDS = (
    "11bitstudios",
    "ajaxsystems",
    "betsson",
    "cdprojektred",
    "ciklum",
    "deliveryhero",
    "king",
    "n26",
    "revolut",
    "spotify",
    "zalando",
)


def matched_query_ids(title: str) -> list[str]:
    return [query_id for query_id, text in QUERIES if re.search(rf"\b{re.escape(text)}\b", title or "", re.I)]


def publication(decision: str) -> tuple[int, str]:
    if decision == "accepted":
        return 1, "accept"
    if decision == "uncertain":
        return 0, "review_hold"
    return 0, "reject"


def blocked_linkedin_task(run_id: str, stamp: str) -> dict:
    return {
        "task_id": f"{run_id}:linkedin",
        "run_id": run_id,
        "query_id": "Q01-Q05",
        "query": "linkedin",
        "requested_country": "Poland",
        "source": "linkedin",
        "coverage": "BLOCKED",
        "stop_reason": "lease_holder_claude",
        "reported_total": 0,
        "pages_visited": 0,
        "cards_seen": 0,
        "unique_ids": 0,
        "details_missing": 0,
        "http_ok": 0,
        "http_429": 0,
        "created_at": stamp,
    }


def load_board(board: str) -> tuple[list[dict], str]:
    url = f"https://boards-api.greenhouse.io/v1/boards/{board}/jobs?content=true"
    request = urllib.request.Request(url, headers={"User-Agent": "cursor-qa-search/2"})
    try:
        with urllib.request.urlopen(request, timeout=20) as response:
            payload = json.loads(response.read().decode("utf-8"))
    except (urllib.error.URLError, TimeoutError, json.JSONDecodeError) as exc:
        return [], exc.__class__.__name__
    return payload.get("jobs") or [], ""


def run(limit_boards: int = 12, boards: tuple[str, ...] | None = None) -> dict:
    stamp = stamp_now()
    run_id = f"cursor-q-{stamp}"
    conn = connect()
    save_pipeline_task(conn, blocked_linkedin_task(run_id, stamp))
    buckets = {query_id: {"cards": 0, "ids": set(), "missing": 0, "errors": 0, "ok": 0} for query_id, _ in QUERIES}
    stored = 0
    chosen = (boards or BOARDS)[:limit_boards]
    for index, board in enumerate(chosen):
        if index:
            time.sleep(0.4)
        jobs, error = load_board(board)
        for bucket in buckets.values():
            if error:
                bucket["errors"] += 1
            else:
                bucket["ok"] += 1
                bucket["cards"] += len(jobs)
        if error:
            continue
        for job in jobs:
            title = job.get("title") or ""
            query_ids = matched_query_ids(title)
            if not query_ids:
                continue
            job_id = str(job.get("id") or "")
            if not job_id:
                continue
            description = plain(job.get("content") or "")
            location = (job.get("location") or {}).get("name") or ""
            for query_id in query_ids:
                buckets[query_id]["ids"].add(job_id)
                if not description:
                    buckets[query_id]["missing"] += 1
            result = decide(title, location, description)
            published, hold = publication(result["decision"])
            save_pipeline_candidate(
                conn,
                {
                    "run_id": run_id,
                    "source": "greenhouse",
                    "source_job_id": job_id,
                    "canonical_url": job.get("absolute_url") or "",
                    "company": board,
                    "title": title,
                    "raw_location": location,
                    "raw_description": description,
                    "matched_queries": json.dumps(query_ids),
                    "decision": result["decision"],
                    "workplace": result["work_mode"],
                    "reason_codes": json.dumps(result["reason_codes"], ensure_ascii=False),
                    "evidence": json.dumps(result["evidence"], ensure_ascii=False),
                    "published": published,
                    "hold_reason": hold,
                },
            )
            stored += 1
    for query_id, text in QUERIES:
        bucket = buckets[query_id]
        if bucket["ok"] == 0:
            coverage, stop = "FAILED", "board_error"
        elif bucket["errors"] or bucket["missing"]:
            coverage, stop = "PARTIAL", "partial"
        else:
            coverage, stop = "SUCCESS", "exhausted"
        save_pipeline_task(
            conn,
            {
                "task_id": f"{run_id}:{query_id}",
                "run_id": run_id,
                "query_id": query_id,
                "query": text,
                "requested_country": "unscoped",
                "source": "greenhouse",
                "coverage": coverage,
                "stop_reason": stop,
                "reported_total": bucket["cards"],
                "pages_visited": bucket["ok"],
                "cards_seen": bucket["cards"],
                "unique_ids": len(bucket["ids"]),
                "details_missing": bucket["missing"],
                "http_ok": bucket["ok"],
                "http_429": 0,
                "created_at": stamp,
            },
        )
    conn.commit()
    conn.close()
    return {"run_id": run_id, "stored": stored, "fetched_at": stamp}


if __name__ == "__main__":
    print(json.dumps(run(), ensure_ascii=False))
