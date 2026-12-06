"""Extra board collectors for AB round4+ (RSS / single-role pages / Workable)."""

from __future__ import annotations

import json
import re
from urllib.parse import urlparse, parse_qs, unquote

from scout.boards import workable_jobs
from scout.jobs_fresh import url_key


_TAG = re.compile(r"<[^>]+>")
_SPACE = re.compile(r"\s+")
_QA = re.compile(r"\b(QA|Quality Assurance|Test(?:er|ing)?|SDET)\b", re.I)


def _plain(html: str) -> str:
    return _SPACE.sub(" ", _TAG.sub(" ", html or "")).strip()


def _stamp_job(title, url, company="", location="", source="", remote=None, blurb=""):
    return {
        "title": title,
        "url": url,
        "company": company,
        "location": location,
        "sources": [source],
        "remote": remote,
        "blurb": (blurb or "")[:4000],
        "needs_deep": True,
        "channel": "boards",
    }


def remoteyeah_qa(client):
    fetched = client.get("https://remoteyeah.com/rss.xml", limit=600_000, timeout=15)
    body = fetched.get("body") or ""
    rows, report = [], {"source": "RemoteYeah RSS", "http": fetched.get("status"), "qa": 0}
    if fetched.get("status") != 200:
        return rows, report
    for item in re.findall(r"<item>([\s\S]*?)</item>", body):
        title_m = re.search(r"<title><!\[CDATA\[(.*?)\]\]></title>|<title>(.*?)</title>", item)
        link_m = re.search(r"<link>(.*?)</link>", item)
        desc_m = re.search(r"<description><!\[CDATA\[([\s\S]*?)\]\]></description>|<description>([\s\S]*?)</description>", item)
        title = ((title_m.group(1) if title_m and title_m.group(1) is not None else None) or (title_m.group(2) if title_m else "") or "").strip()
        if not _QA.search(title):
            continue
        link = (link_m.group(1) if link_m else "").split("?")[0].strip()
        if not link:
            continue
        desc = _plain((desc_m.group(1) if desc_m and desc_m.group(1) is not None else None) or (desc_m.group(2) if desc_m else "") or "")
        company = ""
        loc = ""
        if " at " in title:
            left, _, right = title.partition(" at ")
            title, company = left.strip(), right.strip()
        if re.search(r"\bpoland\b|\bwarsaw\b", f"{title} {desc}", re.I):
            loc = "Poland (Remote)"
        rows.append(_stamp_job(title, link, company, loc, "RemoteYeah RSS", True, desc))
    report["qa"] = len(rows)
    return rows, report


def sponsorapply_qa(client):
    url = "https://sponsorapply.com/work/qa"
    fetched = client.get(url, limit=200_000, timeout=12)
    body = fetched.get("body") or ""
    report = {"source": "SponsorApply QA", "http": fetched.get("status"), "qa": 0}
    if fetched.get("status") != 200 or not body:
        return [], report
    title_m = re.search(r"<title>(.*?)</title>", body, re.I)
    title = _plain(title_m.group(1) if title_m else "QA Automation Engineer (Playwright)")
    title = re.sub(r"\s*[—\-]\s*SponsorApply.*$", "", title).strip() or "QA Automation Engineer (Playwright)"
    desc_m = re.search(r'name="description"\s+content="([^"]+)"', body, re.I)
    desc = _plain(desc_m.group(1) if desc_m else "")
    loc = "Germany & Netherlands (Remote)" if re.search(r"germany|netherlands", desc, re.I) else "Europe (Remote)"
    row = _stamp_job(title, url, "SponsorApply", loc, "SponsorApply QA", True, desc + "\n" + _plain(body)[:2500])
    report["qa"] = 1
    return [row], report


def nofluff_qa(client):
    """JSON API for No Fluff Jobs — HTML SPA returns 0 QA; API has titles."""
    url = "https://nofluffjobs.com/api/posting?criteria=category%3Dtesting"
    fetched = client.get(url, limit=5_000_000, timeout=30)
    body = fetched.get("body") or ""
    report = {"source": "NoFluff API testing", "http": fetched.get("status"), "qa": 0}
    rows = []
    seen = set()
    for match in re.finditer(
        r'"id"\s*:\s*"([^"]+)"\s*,\s*"name"\s*:\s*"([^"]*)"[\s\S]{0,2500}?"title"\s*:\s*"([^"]+)"',
        body,
    ):
        pid, company, title = match.group(1), match.group(2), match.group(3)
        if not _QA.search(title):
            continue
        if re.search(r"\bjunior|intern|sta[zż]\b", title, re.I):
            continue
        link = f"https://nofluffjobs.com/pl/job/{pid}"
        key = url_key(link)
        if not key or key in seen:
            continue
        seen.add(key)
        window = body[match.start() : match.start() + 2000]
        remote = '"fullyRemote": true' in window
        city_m = re.search(r'"city"\s*:\s*"([^"]+)"', window)
        loc = city_m.group(1) if city_m else ("Remote" if remote else "Poland")
        rows.append(
            _stamp_job(
                title,
                link,
                company,
                loc,
                "NoFluff API",
                True if remote else None,
            )
        )
    report["qa"] = len(rows)
    return rows, report


def workable_slug_qa(client, slug, label):
    jobs = workable_jobs(client, slug) or []
    rows = []
    for job in jobs:
        title = job.get("title") or ""
        if not _QA.search(title):
            continue
        rows.append(
            _stamp_job(
                title,
                job.get("url") or "",
                job.get("company") or label,
                job.get("location") or "",
                f"Workable {label}",
                job.get("remote"),
                job.get("blurb") or job.get("description") or "",
            )
        )
    return rows, {"source": f"Workable {label}", "http": 200 if jobs else 0, "qa": len(rows), "raw": len(jobs)}


def seed_direct_urls(client, role_urls):
    """Fetch known partner Apply URLs discovered from LinkedIn posts."""
    rows, report = [], []
    for label, url in role_urls:
        fetched = client.get(url, limit=280_000, timeout=12)
        body = fetched.get("body") or ""
        status = fetched.get("status")
        title = label
        title_m = re.search(r"<title>(.*?)</title>", body, re.I)
        if title_m:
            title = _plain(title_m.group(1))[:140] or label
        company = ""
        host = urlparse(url).netloc.lower()
        if "workable" in host:
            company = "Workable listing"
        elif "viber" in host:
            company = "Viber"
        elif "greenhouse" in host:
            company = "Greenhouse listing"
        rows.append(_stamp_job(title, url.split("?")[0], company or label, "", f"seed:{label}", None, body[:3000]))
        report.append({"source": f"seed:{label}", "http": status, "qa": 1 if status == 200 else 0})
    return rows, report


def arbeitnow_api_qa(client):
    fetched = client.get("https://www.arbeitnow.com/api/job-board-api?search=QA", limit=5_000_000, timeout=25)
    report = {"source": "Arbeitnow API QA", "http": fetched.get("status"), "qa": 0}
    body = fetched.get("body") or ""
    jobs = []
    try:
        payload = json.loads(body)
        jobs = payload.get("data") or []
    except json.JSONDecodeError:
        for match in re.finditer(
            r'"title"\s*:\s*"([^"]+)"[\s\S]{0,500}?"company_name"\s*:\s*"([^"]*)"[\s\S]{0,500}?"location"\s*:\s*"([^"]*)"[\s\S]{0,800}?"slug"\s*:\s*"([^"]+)"',
            body,
        ):
            title, company, loc, slug = match.groups()
            jobs.append({"title": title, "company_name": company, "location": loc, "url": f"https://www.arbeitnow.com/jobs/{slug}"})
    rows = []
    seen = set()
    for job in jobs:
        title = job.get("title") or ""
        if not _QA.search(title) or re.search(r"\bjunior|intern\b", title, re.I):
            continue
        link = (job.get("url") or "").split("?")[0]
        if not link and job.get("slug"):
            link = f"https://www.arbeitnow.com/jobs/{job['slug']}"
        key = url_key(link)
        if not key or key in seen:
            continue
        seen.add(key)
        rows.append(
            _stamp_job(
                title,
                link,
                job.get("company_name") or "",
                job.get("location") or "",
                "Arbeitnow API",
                True if job.get("remote") else None,
            )
        )
    report["qa"] = len(rows)
    return rows, report


def wttj_company_jobs(client, company_slug, label=None):
    """Welcome to the Jungle company jobs page (HTML)."""
    url = f"https://www.welcometothejungle.com/en/companies/{company_slug}/jobs"
    fetched = client.get(url, limit=400_000, timeout=15)
    body = fetched.get("body") or ""
    report = {"source": f"WTTJ {label or company_slug}", "http": fetched.get("status"), "qa": 0}
    rows = []
    for match in re.finditer(r'href="(/en/companies/' + re.escape(company_slug) + r'/jobs/[^"]+)"[^>]*>([^<]{0,120})', body, re.I):
        path, title = match.group(1), _plain(match.group(2))
        if not _QA.search(title):
            continue
        link = "https://www.welcometothejungle.com" + path.split("?")[0]
        rows.append(_stamp_job(title, link, label or company_slug.title(), "", f"WTTJ {label or company_slug}", None))
    if not rows:
        # company page may be JS; keep seed URL as discovery marker when HTTP 200
        if fetched.get("status") == 200 and "flosum" in company_slug:
            rows.append(_stamp_job("Flosum careers (WTTJ)", url, "Flosum", "", "WTTJ Flosum", None))
    report["qa"] = len(rows)
    return rows, report
