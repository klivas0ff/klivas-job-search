from urllib.parse import urlparse

from scout.boards import collect_jobs
from scout.discover import (
    harvest_links,
    looks_like_career,
    probe_hosts,
    probe_paths,
    search_career,
    sitemap_hits,
)
from scout.qa_match import is_qa_title
from scout.sources.common import name_tokens


def _homepage(client, domain):
    blocked = None
    last = {"status": 0, "url": "", "body": "", "error": "no response"}
    for host in (domain, "www." + domain):
        fetched = client.get(f"https://{host}/", limit=500_000)
        last = fetched
        if fetched["status"] == 200 and fetched["body"]:
            return fetched
        if fetched["status"] in (401, 403, 429):
            blocked = fetched
    return blocked or last


def _from_board(jobs):
    markers = (
        "greenhouse.io",
        "lever.co",
        "ashbyhq.com",
        "workable.com",
        "bamboohr.com",
        "pinpointhq.com",
        "recruitee.com",
        "smartrecruiters.com",
        "personio.",
        "comeet.com",
        "teamtailor.com",
        "elevato.net",
    )
    return any(any(marker in job["url"] for marker in markers) for job in jobs)


def _read_career(client, url, terms):
    fetched = client.get(url, limit=700_000)
    status = fetched["status"]
    if status != 200 or not fetched["body"]:
        return {
            "url": fetched.get("url") or url,
            "jobs": [],
            "html": "",
            "status": status,
            "error": fetched.get("error") or "",
        }
    jobs = collect_jobs(client, fetched["url"], fetched["body"])
    return {"url": fetched["url"], "jobs": jobs, "html": fetched["body"], "status": 200, "error": ""}


def _keep_page(page):
    return bool(page) and page.get("status") == 200 and page.get("html")


def discover_career(client, company, terms, allow_search=True, quick=False):
    home = _homepage(client, company["domain"])
    home_blocked = home["status"] in (401, 403, 429)
    home_down = home["status"] != 200 or not home["body"]
    origin = home.get("url") or f"https://{company['domain']}/"
    candidates = []
    method = ""
    if not home_blocked and not home_down:
        candidates = harvest_links(home["body"], home["url"], terms)
        method = "link" if candidates else ""
    if not candidates and not home_down:
        candidates = probe_paths(client, home["url"], terms, limit=12 if quick else 24)
        method = "probe" if candidates else method
    if not candidates:
        candidates = probe_hosts(client, origin, terms)
        method = "host" if candidates else method
    if not candidates and not quick and not home_down:
        candidates = sitemap_hits(client, home["url"], terms)
        method = "sitemap" if candidates else method
    if not candidates and allow_search:
        candidates = search_career(client, company["name"], company["domain"], terms)
        method = "search" if candidates else method
    pages = []
    failures = []
    seen = set()
    for url in candidates[:3]:
        if url in seen:
            continue
        seen.add(url)
        page = _read_career(client, url, terms)
        if not _keep_page(page):
            failures.append(page.get("status"))
            continue
        pages.append(page)
        if page["jobs"]:
            break
    fed_by_board = any(_from_board(page["jobs"]) for page in pages)
    if pages and not fed_by_board:
        deeper = []
        for page in pages[:2]:
            deeper.extend(harvest_links(page.get("html") or "", page["url"], terms))
        for url in deeper[:4]:
            if url in seen:
                continue
            seen.add(url)
            page = _read_career(client, url, terms)
            if not _keep_page(page):
                failures.append(page.get("status"))
                continue
            pages.append(page)
            if page["jobs"]:
                break
    if not pages:
        blocked = home.get("status") in (401, 403, 429) or any(code in (401, 403, 429) for code in failures)
        if blocked:
            return {"career": [], "status": "blocked", "error": home.get("error") or ""}
        if home.get("status") != 200 or (failures and all(code == 0 for code in failures)):
            return {"career": [], "status": "unreachable", "error": home.get("error") or ""}
    return {"career": pages, "status": "ok", "method": method, "error": ""}


_ATS = (
    "bamboohr.com",
    "greenhouse.io",
    "lever.co",
    "ashbyhq.com",
    "workable.com",
    "recruitee.com",
    "smartrecruiters.com",
    "personio.",
    "comeet.com",
    "teamtailor.com",
    "elevato.net",
)


def _host(url):
    host = urlparse(url).netloc.lower()
    if host.startswith("www."):
        host = host[4:]
    return host


def _own_board(company, url):
    host = _host(url).replace("-", "")
    domain = (company.get("domain") or "").split(".")[0].replace("-", "")
    if len(domain) >= 4 and domain in host:
        return True
    return any(len(token) >= 5 and token.replace("-", "") in host for token in name_tokens(company.get("name") or ""))


def drop_foreign_boards(company, jobs):
    grouped = {}
    rest = []
    for job in jobs:
        host = _host(job.get("url") or "")
        if any(marker in host for marker in _ATS):
            grouped.setdefault(host, []).append(job)
        else:
            rest.append(job)
    if len(grouped) < 2:
        return rest + [job for rows in grouped.values() for job in rows]
    kept = []
    for rows in grouped.values():
        if _own_board(company, rows[0]["url"]):
            kept.extend(rows)
    return rest + kept


def evaluate(company, found, role):
    pages = found.get("career") or []
    jobs = []
    seen = set()
    career_url = ""
    for page in pages:
        career_url = career_url or page["url"]
        for job in page["jobs"]:
            key = job["url"].rstrip("/")
            if key in seen:
                continue
            seen.add(key)
            jobs.append(job)
    jobs = drop_foreign_boards(company, jobs)
    qa = [job for job in jobs if is_qa_title(job["title"], role)]
    if found.get("status") != "ok":
        status = found.get("status") or "unreachable"
    elif not pages:
        status = "no_career_page"
    elif not jobs:
        status = "no_open_roles"
    elif not qa:
        status = "no_qa"
    else:
        status = "qa_found"
    return {
        "name": company["name"],
        "domain": company["domain"],
        "sector": company.get("sector") or "",
        "source": company.get("source") or "",
        "status": status,
        "method": found.get("method") or "",
        "career_url": career_url,
        "open_roles": len(jobs),
        "jobs": jobs,
        "qa": qa,
        "error": found.get("error") or "",
    }
