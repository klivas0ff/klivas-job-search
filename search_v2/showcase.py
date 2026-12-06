import json
from pathlib import Path

from groupkey import prefer_poland
from store import board_counts, connect, latest_pipeline


def sort_rank(decision: str, workplace: str, location: str) -> int:
    if decision == "rejected":
        return 9
    if decision == "uncertain":
        return 8
    poland = any(word in (location or "").lower() for word in ("poland", "warsaw", "krakow", "cracow"))
    if decision == "accepted" and workplace == "remote":
        return 0
    if decision == "accepted" and workplace == "hybrid" and poland:
        return 3
    if decision == "accepted" and workplace == "onsite" and poland:
        return 4
    return 5


def showcase(conn) -> tuple[list, list[dict]]:
    tasks, found = latest_pipeline(conn)
    if not tasks:
        return [], []
    run_id = tasks[0]["run_id"]
    rows = [dict(row) for row in found]
    failed = conn.execute(
        "SELECT platform, slug, last_ok_at FROM ats_board WHERE status = 'error' AND last_ok_at IS NOT NULL"
    ).fetchall()
    for board in failed:
        previous = conn.execute(
            """
            SELECT run_id FROM pipeline_candidate
            WHERE source = ? AND company = ? AND published = 1 AND run_id != ?
            ORDER BY run_id DESC LIMIT 1
            """,
            (board["platform"], board["slug"], run_id),
        ).fetchone()
        if previous is None:
            continue
        carried = conn.execute(
            """
            SELECT * FROM pipeline_candidate
            WHERE run_id = ? AND source = ? AND company = ? AND published = 1
            """,
            (previous["run_id"], board["platform"], board["slug"]),
        )
        for row in carried:
            item = dict(row)
            item["carried"] = True
            item["last_ok_at"] = board["last_ok_at"]
            rows.append(item)
    visible = []
    for row in prefer_poland(rows):
        row["sort_rank"] = sort_rank(row.get("decision") or "", row.get("workplace") or "", row.get("raw_location") or "")
        visible.append(row)
    visible.sort(key=lambda item: (item["sort_rank"], item.get("company") or "", item.get("title") or ""))
    return tasks, visible


def write_outputs(conn, run_id: str, tasks: list[dict], rows: list[dict], directory: Path) -> dict:
    directory.mkdir(parents=True, exist_ok=True)
    counts = board_counts(conn, run_id)
    new_slugs = {
        (row["platform"], row["slug"])
        for row in conn.execute("SELECT platform, slug FROM ats_board WHERE first_run_id = ?", (run_id,))
    }
    qa_new = sum(1 for row in rows if (row.get("source"), row.get("company")) in new_slugs and row.get("matched_queries") not in ("[]", "", None))
    partial = any(task.get("stop_reason") not in {"exhausted", "repeated"} for task in tasks)
    report = {
        "run_id": run_id,
        "coverage": "partial" if partial else "complete",
        **counts,
        "qa_found_on_new_boards": qa_new,
        "tasks": [
            {key: task[key] for key in ("source", "query_id", "coverage", "stop_reason", "details_missing", "unique_ids")}
            for task in tasks
        ],
    }
    (directory / "report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    lines = []
    for row in rows:
        lines.append(json.dumps({
            "export_version": "cursor-export-1",
            "run_id": run_id,
            "source": row.get("source"),
            "source_job_id": row.get("source_job_id"),
            "canonical_url": row.get("canonical_url"),
            "company": row.get("company"),
            "title": row.get("title"),
            "location": row.get("raw_location"),
            "work_mode": row.get("workplace"),
            "decision": row.get("decision"),
            "reason_codes": json.loads(row.get("reason_codes") or "[]"),
            "evidence": json.loads(row.get("evidence") or "[]"),
            "policy_version": "cursor-policy-4",
        }, ensure_ascii=False))
    (directory / "cursor-export-1.jsonl").write_text("\n".join(lines) + ("\n" if lines else ""), encoding="utf-8")
    return report
