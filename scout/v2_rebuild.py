import json
from datetime import date
from pathlib import Path

from scout.logio import append_jsonl
from scout.qa_match import load_role
from scout.job_identity import dedupe_jobs, hide_applied
from scout.v2_match import dropped
from scout.v2_places import outside_region
from scout.v2_page import write_v2
from scout.v2_report import write_report
from scout.v2_run import _job, merge_jobs


OUT = Path(__file__).resolve().parents[1] / "out" / "scout"


def _load_jsonl(path):
    if not path.exists():
        return []
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def _only(job, names):
    sources = [source.lower() for source in job.get("sources") or []]
    return bool(sources) and all(source in names for source in sources)


def _without(jobs, names):
    return [job for job in jobs if not _only(job, names)]


def rebuild():
    role = load_role()
    jobs = [job for job in _load_jsonl(OUT / "v2-jobs.jsonl") if not dropped(job.get("title"))]
    linkedin_path = OUT / "v2-linkedin.json"
    if linkedin_path.exists():
        fresh = json.loads(linkedin_path.read_text(encoding="utf-8")).get("jobs") or []
        jobs = _without(jobs, {"linkedin"})
        jobs.extend(fresh)
    boards_path = OUT / "boards-qa.jsonl"
    if boards_path.exists():
        fresh = []
        for row in _load_jsonl(boards_path):
            if row.get("source") == "linkedin":
                continue
            label = {"djinni": "djinni", "dou": "dou"}.get(row.get("source"), row.get("source"))
            place = row.get("location") or ("Remote" if row.get("remote") else "")
            built = _job(row.get("title"), row.get("url"), row.get("company"), place, label, role)
            if built:
                fresh.append(built)
        jobs = _without(jobs, {"djinni", "dou", "dou jobs"})
        jobs.extend(fresh)
    ingame_path = OUT / "v2-ingame-jobs.json"
    if ingame_path.exists():
        jobs = _without(jobs, {"ingame job"})
        jobs.extend(json.loads(ingame_path.read_text(encoding="utf-8")))
    hitmarker_path = OUT / "v2-hitmarker-jobs.json"
    if hitmarker_path.exists():
        jobs = _without(jobs, {"hitmarker"})
        jobs.extend(json.loads(hitmarker_path.read_text(encoding="utf-8")))
    opened_path = OUT / "v2-opened-jobs.json"
    if opened_path.exists():
        jobs.extend(json.loads(opened_path.read_text(encoding="utf-8")))
    refresh_path = OUT / "v2-refresh-jobs.json"
    if refresh_path.exists():
        jobs.extend(json.loads(refresh_path.read_text(encoding="utf-8")))
    jobs = [
        job for job in jobs
        if job and not dropped(job.get("title"))
        and not outside_region(job.get("url"), f"{job.get('location') or ''} {job.get('geo') or ''} {job.get('title') or ''}")
    ]
    merged = merge_jobs(jobs)
    qa = dedupe_jobs([job for job in merged if job.get("kind") == "qa"])
    qa, _hidden_applied = hide_applied(qa)
    qa = [job for job in qa if not job.get("applied")] + [job for job in qa if job.get("applied")]
    playtests = [job for job in merged if job.get("kind") == "playtest"]
    rank = {"remote": 0, "hybrid": 1, "onsite": 2, "unknown": 3}
    qa.sort(key=lambda job: (rank.get(job.get("workplace"), 9), job["title"].lower()))
    path = OUT / "v2-jobs.jsonl"
    if path.exists():
        path.unlink()
    for job in qa + playtests:
        append_jsonl(path, job)
    sources = json.loads((OUT / "v2-sources.json").read_text(encoding="utf-8"))
    opened = json.loads((OUT / "v2-opened.json").read_text(encoding="utf-8")) if (OUT / "v2-opened.json").exists() else []
    by_name = {row["name"]: row for row in opened}
    for source in sources:
        update = by_name.get(source["name"])
        if not update:
            continue
        if update.get("status") == "readable" or (update.get("via") and source["status"] != "readable"):
            source["status"] = update["status"]
            source["http"] = update.get("http") or source.get("http")
            source["qa"] = max(source.get("qa") or 0, update.get("qa") or 0)
            source["via"] = update.get("via") or ""
            if update.get("url"):
                source["opened_url"] = update["url"]
    for row in opened:
        if row["name"] not in {source["name"] for source in sources}:
            sources.append({
                "name": row["name"],
                "url": row.get("url") or "",
                "category": "added",
                "countries": [],
                "status": row.get("status") or "unverified",
                "http": row.get("http") or 0,
                "qa": row.get("qa") or 0,
                "via": row.get("via") or "",
            })
    (OUT / "v2-sources.json").write_text(json.dumps(sources, ensure_ascii=False, indent=2), encoding="utf-8")
    companies = json.loads((OUT / "v2-companies.json").read_text(encoding="utf-8"))
    review = []
    for row in sources:
        if row["status"] in {"blocked", "site_unavailable", "not_found", "login_required", "timeout"}:
            review.append({"name": row["name"], "url": row.get("opened_url") or row["url"], "status": row["status"], "detail": row.get("via") or ""})
    payload = {
        "generated": date.today().isoformat(),
        "jobs": qa,
        "playtests": playtests,
        "sources": sources,
        "companies": companies,
        "review": review,
        "regression": json.loads((OUT / "v2-regression.json").read_text(encoding="utf-8")) if (OUT / "v2-regression.json").exists() else [],
        "posts": [],
        "post_note": "",
    }
    posts_path = OUT / "v2-posts.json"
    if posts_path.exists():
        posts_payload = json.loads(posts_path.read_text(encoding="utf-8"))
        payload["posts"] = posts_payload.get("posts") or []
        payload["post_note"] = posts_payload.get("note") or ""
    from scout.post_triage import passed_urls
    from scout.jobs_fresh import purge_suppressed
    payload["passed_posts"] = sorted(passed_urls())
    payload, _ = purge_suppressed(payload)
    write_v2(OUT / "v2.html", payload)
    write_report(OUT / "v2-report.md", payload)
    linkedin = sum(1 for job in qa if any("linkedin" in source.lower() for source in job.get("sources") or []))
    print(json.dumps({
        "qa": len(qa),
        "linkedin": linkedin,
        "playtest": len(playtests),
        "readable": sum(1 for row in sources if row["status"] == "readable"),
        "still_closed": sum(1 for row in sources if row["status"] in {"blocked", "site_unavailable", "timeout", "not_found"}),
    }, ensure_ascii=False))


if __name__ == "__main__":
    rebuild()
