from __future__ import annotations

from datetime import datetime, timezone

from scout.closed_urls import is_closed, load as load_closed
from scout.company_suppress import is_suppressed, load as load_suppress, seed_from_applications
from scout.job_identity import company_key, load_applications, same_company
from scout.jobs_fresh import PAGE, load_page, url_key
from scout.v2_page import write_v2


def _stamp():
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def _blocked(job, applications, suppress, closed):
    url = job.get("url") or ""
    if not url_key(url):
        return "no_url"
    if is_closed(url, closed):
        return "closed"
    company = job.get("company") or ""
    if is_suppressed(company, suppress):
        return "suppressed"
    firm = company_key(company)
    for application in applications:
        if same_company(firm, company_key(application.get("company"))):
            return "applied"
    return ""


def add_jobs(rows, persist=True):
    seed_from_applications()
    payload = load_page()
    applications = load_applications()
    suppress = load_suppress()
    closed = load_closed()
    known = {url_key(job.get("url")) for job in payload.get("jobs") or []}
    added = []
    skipped = []
    for row in rows or []:
        if not isinstance(row, dict):
            continue
        job = dict(row)
        job["url"] = (job.get("url") or "").split("#")[0].split("?")[0]
        key = url_key(job.get("url"))
        reason = _blocked(job, applications, suppress, closed)
        if reason:
            skipped.append({"title": job.get("title"), "company": job.get("company"), "reason": reason, "url": job.get("url")})
            continue
        if not key or key in known:
            skipped.append({"title": job.get("title"), "company": job.get("company"), "reason": "duplicate", "url": job.get("url")})
            continue
        job.setdefault("foundAt", _stamp())
        payload["jobs"] = [job] + (payload.get("jobs") or [])
        known.add(key)
        added.append(job)
    if persist and added:
        write_v2(PAGE, payload)
    return {"added": added, "skipped": skipped, "payload": payload}
