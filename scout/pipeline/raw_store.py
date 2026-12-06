from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from scout.pipeline.contracts import RawCandidate, SearchTask

ROOT = Path(__file__).resolve().parents[2]
RAW_DIR = ROOT / "out" / "scout" / "raw-candidates"


def _stamp() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def linkedin_view_url(job_id: str) -> str:
    return f"https://www.linkedin.com/jobs/view/{job_id}"


def search_task_from_manifest_row(row: dict[str, Any]) -> SearchTask:
    return SearchTask(
        run_id=str(row.get("run_id") or ""),
        query_id=str(row.get("query_id") or ""),
        query=str(row.get("query") or ""),
        requested_country=str(row.get("requested_country") or ""),
        source="linkedin",
        coverage=row.get("coverage") or "FAILED",
        stop_reason=str(row.get("stop_reason") or ""),
        raw_ids=list(row.get("raw_ids") or []),
        unique_ids=list(row.get("unique_ids") or []),
        http_ok=int(row.get("http_ok") or 0),
        http_429=int(row.get("http_429") or 0),
        meta={"remote_modes": row.get("remote_modes") or []},
    )


def candidates_from_search_tasks(tasks: list[SearchTask], *, discovered_at: str | None = None) -> list[RawCandidate]:
    stamp = discovered_at or _stamp()
    by_id: dict[str, RawCandidate] = {}
    for task in tasks:
        region = task.requested_country
        for job_id in task.unique_ids:
            if not job_id:
                continue
            url = linkedin_view_url(job_id) if str(job_id).isdigit() else str(job_id)
            key = f"linkedin:{job_id}"
            existing = by_id.get(key)
            if existing:
                if task.query_id and task.query_id not in existing.matched_queries:
                    existing.matched_queries.append(task.query_id)
                if region and region not in existing.requested_regions:
                    existing.requested_regions.append(region)
                continue
            by_id[key] = RawCandidate(
                source="linkedin",
                source_job_id=str(job_id),
                canonical_url=url,
                run_id=task.run_id,
                discovered_at=stamp,
                requested_regions=[region] if region else [],
                matched_queries=[task.query_id] if task.query_id else [],
                verification_status="UNVERIFIED",
                meta={"coverage": task.coverage, "stop_reason": task.stop_reason},
            )
    return list(by_id.values())


def persist_candidates(rows: list[RawCandidate], path: Path | None = None) -> Path:
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    out = path or (RAW_DIR / f"raw-{_stamp().replace(':', '')}.json")
    payload = {
        "stamp": _stamp(),
        "count": len(rows),
        "candidates": [row.to_dict() for row in rows],
    }
    out.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    latest = RAW_DIR / "raw-latest.json"
    latest.write_text(out.read_text(encoding="utf-8"), encoding="utf-8")
    return out


def ingest_poland_manifest(manifest_path: Path | None = None) -> tuple[Path, dict[str, Any]]:
    path = manifest_path or (ROOT / "out" / "scout" / "search-manifest-poland-latest.json")
    data = json.loads(path.read_text(encoding="utf-8"))
    tasks = [search_task_from_manifest_row(row) for row in data.get("tasks") or []]
    candidates = candidates_from_search_tasks(tasks, discovered_at=data.get("generated") or _stamp())
    out = persist_candidates(candidates)
    summary = {
        "manifest": str(path),
        "raw_path": str(out),
        "tasks": len(tasks),
        "unique_candidates": len(candidates),
        "multi_query": sum(1 for c in candidates if len(c.matched_queries) > 1),
    }
    (RAW_DIR / "ingest-summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    return out, summary
