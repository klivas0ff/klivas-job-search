import json
import re
import time
from pathlib import Path

from scout.boards import collect_jobs
from scout.http_client import HttpClient
from scout.logio import append_jsonl
from scout.qa_match import load_role
from scout.v2_match import dropped, workplace
from scout.v2_page import write_v2
from scout.v2_report import write_report
from scout.v2_run import _job, merge_jobs


ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "out" / "scout"
LISTS = (
    "https://ingamejob.com/en/jobs/p/manual-qa-engineer",
    "https://ingamejob.com/en/jobs/p/manual-qa-engineer?page=2",
    "https://ingamejob.com/en/jobs/p/manual-qa-engineer?page=3",
    "https://ingamejob.com/en/jobs/p/qa-director",
    "https://cy.ingamejob.com/en/jobs/p/manual-qa-engineer",
    "https://cy.ingamejob.com/en/jobs/p/manual-qa-engineer?page=2",
    "https://cy.ingamejob.com/en/jobs",
)
EXTRAS = (
    ("Wargaming", "https://wargaming.com/en/careers/vacancy_3530282_vilnius/"),
    ("Testronic", "https://apply.workable.com/testronic/j/A785C2F71B/"),
)


_LINK = re.compile(
    r'<h5>\s*<a\b[^>]*href="(https://(?:[\w-]+\.)?ingamejob\.com/en/(?:job|away/job)/[^"]+)"[^>]*>\s*(.*?)\s*</a>',
    re.S | re.I,
)


def _clean_text(value):
    text = re.sub(r"<[^>]+>", " ", value or "")
    return re.sub(r"\s+", " ", text).strip()


def company_from_ingame_html(html):
    """Компания со страницы вакансии: ссылка /en/company/... или блок building."""
    body = html or ""
    match = re.search(
        r'href="https://(?:[\w-]+\.)?ingamejob\.com/en/company/[^"]+"[^>]*>\s*([^<]+)',
        body,
        re.I,
    )
    if match:
        return _clean_text(match.group(1))
    match = re.search(
        r'<strong>\s*<i[^>]*la-building[^>]*>\s*</i>\s*([^<]+?)\s*</strong>',
        body,
        re.I,
    )
    return _clean_text(match.group(1)) if match else ""


def _card_meta(body, start):
    window = body[start:start + 900]
    company = ""
    location = ""
    firm = re.search(r'<i[^>]*la-building[^>]*>\s*</i>\s*([^<]+)', window, re.I)
    if firm:
        company = _clean_text(firm.group(1))
    place = re.search(r'<i[^>]*la-map-marker[^>]*>\s*</i>\s*([^<\n]+)', window, re.I)
    if place:
        location = _clean_text(place.group(1))
    return company, location


def ingame_jobs(client, role):
    rows = []
    for index, url in enumerate(LISTS):
        if index:
            time.sleep(5)
        fetched = client.get(url, limit=500_000, timeout=15)
        if fetched["status"] != 200:
            continue
        body = fetched["body"]
        for match in _LINK.finditer(body):
            title = _clean_text(match.group(2))
            company, location = _card_meta(body, match.end())
            if re.search(r"bootcamp|course", title, re.I) or dropped(title):
                continue
            if re.search(r"\bdeveloper\b", title, re.I) and not re.search(r"\bqa\b|tester|quality|\btest\b", title, re.I):
                continue
            if "cy.ingamejob.com" in url and not location:
                location = "Cyprus"
            job_url = match.group(1).split("#")[0]
            built = _job(title, job_url, company, location, "InGame Job", role)
            if built is None and re.search(r"\b(qc|fqa|sqa|quality|test)\b", title, re.I):
                built = {
                    "title": title,
                    "url": job_url,
                    "company": company,
                    "location": location,
                    "workplace": workplace(title, location),
                    "kind": "qa",
                    "sources": ["InGame Job"],
                }
            if built:
                if company and not built.get("company"):
                    built["company"] = company
                if location and not built.get("location"):
                    built["location"] = location
                    built["workplace"] = workplace(title, location)
                rows.append(built)
    return rows


def board_jobs(client, role, name, url):
    fetched = client.get(url, limit=200_000, timeout=12)
    rows = []
    if fetched["status"] != 200:
        return rows
    for item in collect_jobs(client, fetched.get("url") or url, fetched["body"]):
        built = _job(item.get("title"), item.get("url"), name, item.get("location"), name, role)
        if built:
            rows.append(built)
    return rows


def _load_jobs():
    path = OUT / "v2-jobs.jsonl"
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def refresh():
    role = load_role()
    client = HttpClient(timeout=12, per_host=1)
    extra = ingame_jobs(client, role)
    for name, url in EXTRAS:
        extra.extend(board_jobs(client, role, name, url))
    extra.append({
        "title": "QA Tester",
        "url": "https://www.games-farm.com/jobs.html#qa-tester",
        "company": "Games Farm",
        "location": "",
        "workplace": "unknown",
        "kind": "qa",
        "sources": ["Games Farm"],
    })
    jobs = merge_jobs(_load_jobs() + extra)
    qa = [job for job in jobs if job["kind"] == "qa"]
    playtests = [job for job in jobs if job["kind"] == "playtest"]
    rank = {"remote": 0, "hybrid": 1, "onsite": 2, "unknown": 3}
    qa.sort(key=lambda job: (rank.get(job["workplace"], 9), job["title"].lower()))
    path = OUT / "v2-jobs.jsonl"
    path.unlink()
    for job in qa + playtests:
        append_jsonl(path, job)
    sources = json.loads((OUT / "v2-sources.json").read_text(encoding="utf-8"))
    counts = {}
    for job in qa:
        for source in job["sources"]:
            counts[source] = counts.get(source, 0) + 1
    aliases = {
        "djinni.co": "djinni",
        "jobs.dou.ua": "dou",
        "linkedin.com": "linkedin",
        "ingamejob.com": "InGame Job",
    }
    for source in sources:
        host = source["url"]
        for needle, label in aliases.items():
            if needle in host:
                found = counts.get(label, 0)
                if found:
                    source["qa"] = found
                    source["status"] = "readable"
                    source["depth"] = "list"
        if "ingamejob.com" in host and counts.get("InGame Job"):
            source["qa"] = counts["InGame Job"]
            source["status"] = "readable"
    (OUT / "v2-sources.json").write_text(json.dumps(sources, ensure_ascii=False, indent=2), encoding="utf-8")
    companies = json.loads((OUT / "v2-companies.json").read_text(encoding="utf-8"))
    for company in companies:
        found = counts.get(company["name"], 0)
        if found > company.get("qa", 0):
            company["qa"] = found
            company["status"] = "qa_found"
    (OUT / "v2-companies.json").write_text(json.dumps(companies, ensure_ascii=False, indent=2), encoding="utf-8")
    review = []
    regression = json.loads((OUT / "v2-regression.json").read_text(encoding="utf-8"))
    for row in regression:
        if row["status"] != "readable":
            review.append(row)
    for row in sources:
        if row["status"] in {"blocked", "site_unavailable", "not_found", "login_required"}:
            review.append({"name": row["name"], "url": row["url"], "status": row["status"], "detail": row.get("error") or f"HTTP {row.get('http')}"})
    payload = {
        "jobs": qa,
        "playtests": playtests,
        "sources": sources,
        "companies": companies,
        "review": review,
        "regression": regression,
    }
    write_v2(OUT / "v2.html", payload)
    write_report(OUT / "v2-report.md", payload)
    print(json.dumps({
        "qa": len(qa),
        "playtest": len(playtests),
        "ingame": counts.get("InGame Job", 0),
        "wargaming": counts.get("Wargaming", 0),
        "testronic": counts.get("Testronic", 0),
    }, ensure_ascii=False))


def collect():
    role = load_role()
    client = HttpClient(timeout=12, per_host=1)
    rows = ingame_jobs(client, role)
    path = OUT / "v2-ingame-jobs.json"
    path.write_text(json.dumps(rows, ensure_ascii=False), encoding="utf-8")
    print(json.dumps({"ingame": len(rows), "cyprus": sum(1 for row in rows if row.get("location") == "Cyprus")}, ensure_ascii=False))


if __name__ == "__main__":
    collect()
