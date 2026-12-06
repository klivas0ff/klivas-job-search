import json
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import date
from pathlib import Path
from urllib.parse import urlparse

from scout.boards import html_jobs, jsonld_jobs
from scout.discover import load_terms
from scout.html_page import write_hub
from scout.http_client import HttpClient
from scout.logio import append_jsonl
from scout.qa_match import load_role
from scout.scan import _keep_page, _read_career, discover_career, evaluate
from scout.v2_catalog import load_catalog
from scout.v2_match import job_kind, line_hits, workplace
from scout.v2_page import write_v2
from scout.v2_report import write_report


ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "out" / "scout"
WORKERS = 12
EXAMPLES = (
    ("Wargaming", "https://wargaming.com/en/careers/vacancy_3530282_vilnius/"),
    ("Testronic", "https://apply.workable.com/testronic/j/A785C2F71B/"),
    ("Altagram", "https://altagramgroup.jobs.personio.de/job/2861111?language=en"),
    ("Games Farm", "https://www.games-farm.com/jobs.html#qa-tester"),
    ("Smoking Gun Interactive", "https://apply.workable.com/smoking-gun-interactive-1/j/AD90CCD171"),
    ("Beyond Sports", "https://jobs.ashbyhq.com/wearebeyondsports/50d54fbb-a851-47c6-b9b2-26717a6c06cf"),
    ("Teyon", "https://teyon.elevato.net/en/qa-specialist,j,160"),
    ("Sony Interactive Entertainment", "https://job-boards.greenhouse.io/sonyinteractiveentertainmentglobal/jobs/6238145004"),
    ("Twin Harbour", "https://twinharbour.teamtailor.com/jobs/7949440-lead-qa-specialist-supremacy-world-war-3"),
)


def _key(url):
    parsed = urlparse(url or "")
    host = parsed.netloc.lower()
    if host.startswith("www."):
        host = host[4:]
    return f"{host}{parsed.path.rstrip('/')}"


def _job(title, url, company, location, source, role):
    kind = job_kind(title, role)
    if kind == "other":
        return None
    return {
        "title": title,
        "url": (url or "").split("#")[0],
        "company": company or "",
        "location": location or "",
        "workplace": workplace(title, location),
        "kind": kind,
        "sources": [source],
    }


def _status(http, seen, kept, error):
    if http in (401, 403, 429, 999):
        return "blocked"
    if http == 0:
        return "timeout" if error and "timed out" in error.lower() else "site_unavailable"
    if http == 404:
        return "not_found"
    if http >= 500:
        return "site_unavailable"
    if http != 200:
        return "unverified"
    if kept:
        return "readable"
    if seen:
        return "verified_zero"
    return "unverified"


def probe_source(client, source, role):
    try:
        return _probe_source(client, source, role)
    except Exception as exc:
        return {
            "name": source["name"],
            "url": source["url"],
            "category": source["category"],
            "countries": source.get("countries") or [],
            "kind": source.get("kind") or "",
            "status": "unverified",
            "http": 0,
            "qa": 0,
            "seen": 0,
            "depth": "first_page",
            "error": type(exc).__name__,
        }, []


def _probe_source(client, source, role):
    fetched = client.get(source["url"], limit=80_000, timeout=8)
    body = fetched.get("body") or ""
    raw = []
    if fetched["status"] == 200 and body:
        raw = jsonld_jobs(body, fetched.get("url") or source["url"]) + html_jobs(body, fetched.get("url") or source["url"])
    jobs = []
    for item in raw:
        row = _job(item.get("title"), item.get("url"), source["name"], item.get("location"), source["name"], role)
        if row:
            jobs.append(row)
        if len(jobs) >= 20:
            break
    http = fetched["status"]
    return {
        "name": source["name"],
        "url": source["url"],
        "category": source["category"],
        "countries": source.get("countries") or [],
        "kind": source.get("kind") or "",
        "status": _status(http, len(raw), jobs, fetched.get("error") or ""),
        "http": http,
        "qa": len([job for job in jobs if job["kind"] == "qa"]),
        "seen": len(raw),
        "depth": "first_page",
        "error": fetched.get("error") or "",
    }, jobs


def probe_example(client, role, name, url):
    from scout.boards import collect_jobs

    fetched = client.get(url, limit=180_000, timeout=12)
    body = fetched.get("body") or ""
    titles = []
    if fetched["status"] == 200 and body:
        for item in collect_jobs(client, fetched.get("url") or url, body):
            kind = job_kind(item.get("title") or "", role)
            if kind != "other":
                titles.append({"title": item["title"], "url": item["url"], "kind": kind})
        if not titles:
            titles = line_hits(body, role, limit=6)
    confirmed = any(item["kind"] == "qa" for item in titles)
    status = "readable" if confirmed else _status(fetched["status"], len(titles), titles, fetched.get("error") or "")
    if fetched["status"] == 200 and not confirmed:
        status = "unverified"
    return {
        "name": name,
        "url": url,
        "final_url": fetched.get("url") or url,
        "status": status,
        "http": fetched["status"],
        "detail": titles[0]["title"] if titles else (fetched.get("error") or ""),
        "hits": len(titles),
    }


def scan_company(client, source, terms, role):
    try:
        return _scan_company(client, source, terms, role)
    except Exception as exc:
        return {
            "name": source["name"],
            "domain": urlparse(source["canonical"]).netloc,
            "url": source["url"],
            "status": "unreachable",
            "qa": 0,
            "open_roles": 0,
            "career_url": "",
            "error": type(exc).__name__,
        }, []


def _scan_company(client, source, terms, role):
    company = {
        "name": source["name"],
        "domain": urlparse(source["canonical"]).netloc,
        "sector": source.get("sector") or "",
        "source": "v2-seed",
    }
    direct = _read_career(client, source["url"], terms)
    if _keep_page(direct) and direct.get("jobs"):
        found = {"career": [direct], "status": "ok", "method": "seed", "error": ""}
    else:
        found = discover_career(client, company, terms, allow_search=False, quick=True)
        if _keep_page(direct):
            found["career"] = [direct] + list(found.get("career") or [])
            found["status"] = "ok"
    row = evaluate(company, found, role)
    jobs = []
    for item in row.get("qa") or []:
        built = _job(item.get("title"), item.get("url"), source["name"], item.get("location"), source["name"], role)
        if built:
            jobs.append(built)
    summary = {
        "name": source["name"],
        "domain": company["domain"],
        "url": source["url"],
        "status": row["status"],
        "qa": len(jobs),
        "open_roles": row.get("open_roles") or 0,
        "career_url": row.get("career_url") or "",
        "error": row.get("error") or "",
    }
    return summary, jobs


def _prior_board_jobs(role):
    path = OUT / "boards-qa.jsonl"
    if not path.exists():
        return []
    rows = []
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        item = json.loads(line)
        built = _job(item.get("title"), item.get("url"), item.get("company"), item.get("location"), item.get("source") or "board", role)
        if built and item.get("remote"):
            built["workplace"] = "remote"
        if built:
            rows.append(built)
    return rows


def merge_jobs(groups):
    bucket = {}
    for job in groups:
        if not job:
            continue
        key = _key(job["url"])
        current = bucket.get(key)
        if current is None:
            bucket[key] = job
            continue
        for source in job["sources"]:
            if source not in current["sources"]:
                current["sources"].append(source)
        if not current.get("company") and job.get("company"):
            current["company"] = job["company"]
        if current.get("workplace") == "unknown" and job.get("workplace") != "unknown":
            current["workplace"] = job["workplace"]
            current["location"] = job.get("location") or current.get("location")
    return list(bucket.values())


def run():
    role = load_role()
    catalog = load_catalog()
    client = HttpClient(timeout=8, per_host=2)
    terms = load_terms()
    sources = []
    found = list(_prior_board_jobs(role))
    with ThreadPoolExecutor(max_workers=WORKERS) as pool:
        futures = [pool.submit(probe_source, client, source, role) for source in catalog if source["category"] != "company"]
        for future in as_completed(futures):
            card, jobs = future.result()
            sources.append(card)
            found.extend(jobs)
            print(f"source {card['status']} qa={card['qa']} {card['name']}", flush=True)
    companies = []
    company_seeds = [source for source in catalog if source["category"] == "company"]
    with ThreadPoolExecutor(max_workers=8) as pool:
        futures = [pool.submit(scan_company, client, source, terms, role) for source in company_seeds]
        for future in as_completed(futures):
            summary, jobs = future.result()
            companies.append(summary)
            found.extend(jobs)
            print(f"company {summary['status']} qa={summary['qa']} {summary['name']}", flush=True)
    regression = [probe_example(client, role, name, url) for name, url in EXAMPLES]
    jobs = merge_jobs(found)
    qa = [job for job in jobs if job["kind"] == "qa"]
    playtests = [job for job in jobs if job["kind"] == "playtest"]
    rank = {"remote": 0, "hybrid": 1, "onsite": 2, "unknown": 3}
    qa.sort(key=lambda job: (rank.get(job["workplace"], 9), job["title"].lower()))
    review = []
    for row in regression:
        if row["status"] != "readable":
            review.append(row)
    for row in sources:
        if row["status"] in {"blocked", "site_unavailable", "not_found", "login_required"}:
            review.append({"name": row["name"], "url": row["url"], "status": row["status"], "detail": row.get("error") or f"HTTP {row.get('http')}"})
    for row in companies:
        if row["status"] in {"blocked", "unreachable"}:
            review.append({"name": row["name"], "url": row["url"], "status": row["status"], "detail": row.get("error") or ""})
    payload = {
        "generated": date.today().isoformat(),
        "jobs": qa,
        "playtests": playtests,
        "sources": sorted(sources, key=lambda row: (row["status"] != "readable", row["name"].lower())),
        "companies": companies,
        "review": review,
        "regression": regression,
    }
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "v2-sources.json").write_text(json.dumps(sources, ensure_ascii=False, indent=2), encoding="utf-8")
    (OUT / "v2-companies.json").write_text(json.dumps(companies, ensure_ascii=False, indent=2), encoding="utf-8")
    (OUT / "v2-regression.json").write_text(json.dumps(regression, ensure_ascii=False, indent=2), encoding="utf-8")
    jobs_path = OUT / "v2-jobs.jsonl"
    if jobs_path.exists():
        jobs_path.unlink()
    for job in qa + playtests:
        append_jsonl(jobs_path, job)
    write_v2(OUT / "v2.html", payload)
    write_report(OUT / "v2-report.md", payload)
    cards = json.loads((OUT / "countries.json").read_text(encoding="utf-8"))
    write_hub(OUT / "index.html", cards)
    print(json.dumps({
        "qa": len(qa),
        "playtest": len(playtests),
        "sources": len(sources),
        "companies_with_qa": sum(1 for row in companies if row["qa"]),
        "regression_ok": sum(1 for row in regression if row["status"] == "readable"),
    }, ensure_ascii=False), flush=True)


if __name__ == "__main__":
    run()
