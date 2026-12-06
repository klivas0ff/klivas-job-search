import json
import re
from pathlib import Path
from urllib.parse import urljoin

from scout.boards import _clean
from scout.http_client import HttpClient
from scout.qa_match import load_role
from scout.v2_match import job_kind


ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "out" / "scout"
DJINNI_SEEDS = (
    "https://djinni.co/jobs/?primary_keyword=QA",
    "https://djinni.co/jobs/keyword-qa/",
    "https://djinni.co/jobs/keyword-manual-qa/",
)
DOU = "https://jobs.dou.ua/vacancies/?search=QA"
LINKEDIN = "https://www.linkedin.com/jobs/search/?keywords=QA&location=Europe"
INGAME_LIST = "https://ingamejob.com/en/jobs"
INGAME_JOB = "https://ingamejob.com/en/job/qa-engineer-gamedev-13"


def _row(source, title, url, company="", location="", remote=False, company_url=""):
    title = _clean(title)
    url = (url or "").split("#")[0]
    if not title or not url:
        return None
    return {
        "source": source,
        "title": title,
        "url": url,
        "company": _clean(company),
        "location": _clean(location),
        "remote": bool(remote),
        "company_url": company_url or "",
    }


def _keep(rows, role):
    kept = []
    seen = set()
    for row in rows:
        if not row or job_kind(row["title"], role) != "qa":
            continue
        key = row["url"].split("?")[0].rstrip("/")
        if key in seen:
            continue
        seen.add(key)
        row["url"] = key
        kept.append(row)
    return kept


def _djinni_page(client, url):
    fetched = client.get(url, limit=350_000)
    rows = []
    if fetched["status"] != 200 or not fetched["body"]:
        return rows, fetched["status"], ""
    block = re.search(r'<script type="application/ld\+json">\s*(.*?)\s*</script>', fetched["body"], re.S)
    if block:
        try:
            payload = json.loads(block.group(1))
        except json.JSONDecodeError:
            payload = []
        if isinstance(payload, dict):
            payload = [payload]
        for item in payload:
            if item.get("@type") != "JobPosting":
                continue
            org = item.get("hiringOrganization") or {}
            remote = item.get("jobLocationType") == "TELECOMMUTE"
            rows.append(
                _row(
                    "djinni",
                    item.get("title"),
                    item.get("url"),
                    org.get("name") if isinstance(org, dict) else "",
                    "Remote" if remote else "",
                    remote,
                    org.get("sameAs") if isinstance(org, dict) else "",
                )
            )
    nxt = re.search(r'rel="next"\s+href="([^"]+)"', fetched["body"])
    following = urljoin(fetched["url"], nxt.group(1).replace("&amp;", "&")) if nxt else ""
    return rows, fetched["status"], following


def djinni_qa(client, role, pages=6):
    seen = set()
    rows = []
    status = 0
    for seed in DJINNI_SEEDS:
        url = seed
        for _ in range(pages):
            if not url or url in seen:
                break
            seen.add(url)
            found, status, url = _djinni_page(client, url)
            if status != 200:
                break
            rows.extend(found)
            if not found:
                break
    state = "readable" if rows else ("blocked" if status in (401, 403, 429) else "verified_zero")
    return _keep(rows, role), {"source": "djinni", "status": state, "http": status, "pages": len(seen)}


def _dou_cards(html):
    rows = []
    for block in re.findall(r'<li class="l-vacancy[\s\S]*?</li>', html or ""):
        title = re.search(r'<a class="vt" href="([^"]+)"[^>]*>(.*?)</a>', block, re.S)
        company = re.search(r'<a[^>]*class="company"[^>]*href="([^"]+)"[^>]*>(.*?)</a>', block, re.S)
        city = re.search(r'class="cities[^"]*"[^>]*>(.*?)</span>', block, re.S)
        if not title:
            continue
        place = _clean(city.group(1)) if city else ""
        remote = bool(re.search(r"remote|віддален|удален", place, re.I))
        company_url = ""
        company_name = ""
        if company:
            company_name = _clean(company.group(2))
            company_url = company.group(1).split("?")[0]
        rows.append(_row("dou", title.group(2), title.group(1), company_name, place, remote, company_url))
    return [row for row in rows if row]


def dou_qa(client, role, extra_pages=8):
    fetched = client.get(DOU, limit=200_000)
    rows = _dou_cards(fetched["body"]) if fetched["status"] == 200 else []
    token = re.search(r"CSRF_TOKEN\s*=\s*['\"]([^'\"]+)", fetched["body"] or "")
    xhr = re.search(r'XHR_VS_URL\s*=\s*"([^"]+)"', fetched["body"] or "")
    loaded = 0
    last = False
    if token and xhr and rows:
        count = fetched["body"].count('class="l-vacancy')
        for _ in range(extra_pages):
            if last:
                break
            posted = client.post_form(
                xhr.group(1),
                {"csrfmiddlewaretoken": token.group(1), "count": count},
                referer=DOU,
                limit=200_000,
            )
            if posted["status"] != 200 or not posted["body"].startswith("{"):
                break
            try:
                payload = json.loads(posted["body"])
            except json.JSONDecodeError:
                break
            if payload.get("error"):
                break
            chunk = _dou_cards(payload.get("html") or "")
            rows.extend(chunk)
            count += int(payload.get("num") or len(chunk) or 0)
            last = bool(payload.get("last"))
            loaded += 1
            if not chunk:
                break
    state = "readable" if rows else ("blocked" if fetched["status"] in (401, 403, 429) else "verified_zero")
    return _keep(rows, role), {
        "source": "dou",
        "status": state,
        "http": fetched["status"],
        "extra_pages": loaded,
    }


def linkedin_qa(client, role):
    fetched = client.get(LINKEDIN, limit=150_000, timeout=12)
    body = fetched["body"] or ""
    rows = []
    block = re.search(r'<script type="application/ld\+json">\s*(.*?)\s*</script>', body, re.S)
    if block and fetched["status"] == 200:
        try:
            payload = json.loads(block.group(1))
        except json.JSONDecodeError:
            payload = {}
        for item in (payload.get("itemListElement") or []) if isinstance(payload, dict) else []:
            place = item.get("description") or ""
            rows.append(
                _row(
                    "linkedin",
                    item.get("name"),
                    item.get("url"),
                    item.get("disambiguatingDescription") or "",
                    place,
                    bool(re.search(r"remote", place, re.I)),
                )
            )
    kept = _keep(rows, role)
    if fetched["status"] in (401, 403, 429, 999) or "authwall" in body.lower():
        state = "blocked"
    elif kept or rows:
        state = "readable"
    else:
        state = "unverified"
    return kept, {"source": "linkedin", "status": state, "http": fetched["status"], "listed": len(rows)}


def ingame_probe(client):
    listing = client.get(INGAME_LIST, limit=120_000, timeout=12)
    job = client.get(INGAME_JOB, limit=40_000, timeout=12)
    list_links = listing["body"].count("/en/job/")
    job_open = job["status"] == 200 and "QA" in (job["body"] or "")
    if listing["status"] == 200 and list_links > 3:
        state = "readable"
    elif listing["status"] in (401, 403, 429):
        state = "blocked"
    else:
        state = "unverified"
    return {
        "source": "ingamejob",
        "status": state,
        "http": listing["status"],
        "list_links": list_links,
        "vacancy_page": "open" if job_open else "closed",
    }


def harvest(client=None, role=None):
    client = client or HttpClient(timeout=12, per_host=2)
    role = role or load_role()
    djinni, djinni_health = djinni_qa(client, role)
    dou, dou_health = dou_qa(client, role)
    linkedin, linkedin_health = linkedin_qa(client, role)
    health = [djinni_health, dou_health, ingame_probe(client), linkedin_health]
    rows = djinni + dou + linkedin
    return rows, health


def main():
    rows, health = harvest()
    OUT.mkdir(parents=True, exist_ok=True)
    log_path = OUT / "boards-qa.jsonl"
    with log_path.open("w", encoding="utf-8") as handle:
        for row in rows:
            handle.write(json.dumps(row, ensure_ascii=False) + "\n")
    health_path = OUT / "board-health.json"
    health_path.write_text(json.dumps(health, ensure_ascii=False, indent=2), encoding="utf-8")
    counts = {}
    for row in rows:
        counts[row["source"]] = counts.get(row["source"], 0) + 1
    print(json.dumps({"qa": counts, "health": health}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
