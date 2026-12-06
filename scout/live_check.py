import json
import re
import time
from pathlib import Path
from urllib.parse import urlparse

from scout.closed_urls import add_urls, closed_keys, load as load_closed
from scout.http_client import HttpClient
from scout.jobs_fresh import PAGE, load_page, url_key
from scout.post_triage import mark_passed
from scout.v2_page import write_v2
from scout.workplace_infer import fill_row, infer


OUT = Path(__file__).resolve().parents[1] / "out" / "scout"
RESULT = OUT / "freshness.json"
ATS_PATH = OUT / "v3-jobs.json"
OPEN_CACHE = OUT / "freshness-open.json"
_OPEN_TTL = 6 * 3600

_CLOSED = re.compile(
    r"the job ad is no longer active|"
    r"job ad is no longer active|"
    r"no longer accepting\s+(?:applications|applicants)|"
    r"no longer available|"
    r"job is no longer(?:\s+available)?|"
    r"this job(?:\s+posting)?\s+has expired|"
    r"this position has been filled|"
    r"position (?:has been )?closed|"
    r"no longer hiring|"
    r"ваканси[яи]\s+на\s+стопе|"
    r"на\s+стопе|"
    r"роль закрыта|"
    r"вакансия закрыта|"
    r"не принима(?:ет|ются)\s+(?:больше\s+)?отклик",
    re.I,
)

_MODE = (
    ("onsite", re.compile(r"\bOn-site\b|\bOnsite\b|in[- ]office", re.I)),
    ("hybrid", re.compile(r"\bHybrid\b", re.I)),
    ("remote", re.compile(r"\bRemote\b|Work from home|\bWFH\b", re.I)),
)

_HOST_PRIORITY = (
    "djinni.co",
    "dou.ua",
    "gamedev.dou.ua",
    "hitmarker.net",
    "ingamejob.com",
    "greenhouse.io",
    "ashbyhq.com",
    "workable.com",
    "teamtailor.com",
    "myworkdayjobs.com",
    "smartrecruiters.com",
    "lever.co",
    "jobs.simple.life",
    "career.dripify.com",
    "remoterocketship.com",
    "personio",
    "recruitee",
    "bamboohr",
    "linkedin.com",
)

_JOB_LINK = re.compile(
    r"https?://(?:[\w.-]+\.)?(?:djinni\.co/jobs/|jobs\.dou\.ua/companies/[^/\s\"']+/vacancies/|"
    r"(?:www\.)?linkedin\.com/jobs/view/\d+|[\w.-]*linkedin\.com/jobs/view/\d+)[^\s\"'<>]*",
    re.I,
)

_CHECKABLE = re.compile(
    r"linkedin\.com/jobs/view/|djinni\.co/jobs/|jobs\.dou\.ua/|hitmarker\.net/jobs/|"
    r"greenhouse\.io|ashbyhq\.com|workable\.com|teamtailor\.com|smartrecruiters\.com|"
    r"lever\.co|personio|recruitee|bamboohr|softgarden|jobs\.simple\.life|career\.",
    re.I,
)


def closed_pattern():
    return _CLOSED


def _host(url):
    host = urlparse(url or "").netloc.lower()
    if host.startswith("www."):
        host = host[4:]
    return host


def _priority(url):
    host = _host(url)
    for index, needle in enumerate(_HOST_PRIORITY):
        if host == needle or host.endswith("." + needle) or needle in host:
            return index
    return len(_HOST_PRIORITY) + 1


def _is_linkedin(url):
    return "linkedin.com" in _host(url)


def _check_body(status, body):
    if status in (429, 999):
        return {"blocked": True, "status": status}
    text = body or ""
    if status == 404 or _CLOSED.search(text):
        return {"closed": True, "status": status}
    if status != 200:
        return {"status": status}
    mode = ""
    for name, pattern in _MODE:
        if pattern.search(text):
            mode = name
            break
    return {"status": status, "workplace": mode}


def check_url(client, url, limit=120_000, timeout=12):
    fetched = client.get(url, limit=limit, timeout=timeout)
    return _check_body(fetched.get("status") or 0, fetched.get("body") or "")


def _extract_job_links(text):
    found = []
    seen = set()
    for match in _JOB_LINK.finditer(text or ""):
        url = match.group(0).rstrip(").,;]")
        key = url_key(url)
        if not key or key in seen:
            continue
        seen.add(key)
        found.append(url.split("?")[0].split("#")[0])
    return found


def _ats_jobs():
    if not ATS_PATH.exists():
        return []
    try:
        payload = json.loads(ATS_PATH.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return []
    return [row for row in (payload.get("jobs") or []) if isinstance(row, dict)]


def _load_open_cache():
    if not OPEN_CACHE.exists():
        return {}
    try:
        payload = json.loads(OPEN_CACHE.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}
    rows = payload.get("urls") if isinstance(payload, dict) else {}
    return rows if isinstance(rows, dict) else {}


def _save_open_cache(rows):
    OUT.mkdir(parents=True, exist_ok=True)
    OPEN_CACHE.write_text(json.dumps({"urls": rows}, ensure_ascii=False, indent=2), encoding="utf-8")


def _candidates(payload, include_linkedin=True):
    known = closed_keys()
    open_cache = _load_open_cache()
    now = time.time()
    rows = []
    seen = set()

    def push(row, kind):
        url = (row.get("url") or "").split("?")[0].split("#")[0]
        key = url_key(url)
        if not key or key in known or key in seen:
            return
        if not _CHECKABLE.search(url):
            return
        if not include_linkedin and _is_linkedin(url):
            return
        seen_at = float((open_cache.get(key) or {}).get("checked_at") or 0)
        if seen_at and now - seen_at < _OPEN_TTL:
            return
        seen.add(key)
        item = dict(row)
        item["url"] = url
        item["_kind"] = kind
        # job-link posts first so LinkedIn closed ads in Posts tab get checked
        boost = -1 if kind in {"post", "post-link"} and "/jobs/view/" in url else 0
        item["_boost"] = boost
        rows.append(item)

    for job in payload.get("jobs") or []:
        push(job, "job")
    for post in payload.get("posts") or []:
        url = post.get("url") or ""
        if "/jobs/view/" in url or _CHECKABLE.search(url):
            push(
                {
                    "title": post.get("title") or post.get("text") or "",
                    "url": url,
                    "company": post.get("author") or "",
                    "location": post.get("location") or "",
                    "text": post.get("text") or "",
                },
                "post",
            )
        for link in _extract_job_links(
            " ".join([url, post.get("text") or "", post.get("title") or ""])
        ):
            push(
                {
                    "title": post.get("title") or "",
                    "url": link,
                    "company": post.get("author") or "",
                    "location": post.get("location") or "",
                    "text": post.get("text") or "",
                },
                "post-link",
            )
    for job in _ats_jobs():
        push(job, "ats")

    rows.sort(
        key=lambda job: (
            job.get("_boost") or 0,
            _priority(job.get("url") or ""),
            job.get("foundAt") or "",
        )
    )
    return rows


def _purge_jobs(payload, closed_map):
    kept = []
    removed = []
    for job in payload.get("jobs") or []:
        key = url_key(job.get("url"))
        if key and key in closed_map:
            removed.append(job)
            continue
        kept.append(fill_row(job))
    payload["jobs"] = kept
    return removed


def _mark_posts(payload, closed_map):
    marked = []
    kept = []
    for post in payload.get("posts") or []:
        url = post.get("url") or ""
        blob = " ".join([url, post.get("text") or "", post.get("title") or ""])
        keys = {url_key(url)} | {url_key(link) for link in _extract_job_links(blob)}
        keys.discard("")
        if keys & closed_map:
            marked.append(post)
            continue
        kept.append(fill_row(post))
    payload["posts"] = kept
    if marked:
        mark_passed(marked, "inactive job / no longer active")
    return marked


def _purge_ats(closed_map):
    if not ATS_PATH.exists():
        return 0
    try:
        payload = json.loads(ATS_PATH.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return 0
    kept = []
    removed = 0
    for job in payload.get("jobs") or []:
        key = url_key(job.get("url"))
        if key and key in closed_map:
            removed += 1
            continue
        kept.append(fill_row(job))
    payload["jobs"] = kept
    ATS_PATH.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    return removed


def _apply_workplace(payload, url, mode):
    if not mode:
        return
    key = url_key(url)
    for bucket in ("jobs", "posts"):
        for row in payload.get(bucket) or []:
            if url_key(row.get("url")) == key or key in {
                url_key(link) for link in _extract_job_links((row.get("text") or "") + " " + (row.get("url") or ""))
            }:
                if (row.get("workplace") or "unknown") == "unknown":
                    row["workplace"] = mode


def purge(limit=500, include_linkedin=True, sleep=0.35, client=None, linkedin_block_stop=8):
    payload = load_page()
    pending = _candidates(payload, include_linkedin=include_linkedin)[:limit]
    client = client or HttpClient(timeout=12, per_host=2)
    rows = []
    closed_rows = []
    blocked = False
    linkedin_blocked = False
    linkedin_block_streak = 0
    skip_linkedin = False
    for index, job in enumerate(pending):
        url = job.get("url") or ""
        if skip_linkedin and _is_linkedin(url):
            continue
        if index and sleep:
            delay = 1.2 if _is_linkedin(url) else sleep
            time.sleep(delay)
        outcome = check_url(client, url)
        outcome["url"] = url
        outcome["title"] = job.get("title") or ""
        outcome["company"] = job.get("company") or ""
        outcome["kind"] = job.get("_kind") or "job"
        rows.append(outcome)
        print(
            json.dumps(
                {
                    "n": index + 1,
                    "status": outcome.get("status"),
                    "closed": bool(outcome.get("closed")),
                    "blocked": bool(outcome.get("blocked")),
                    "workplace": outcome.get("workplace") or "",
                    "host": _host(url),
                    "kind": job.get("_kind"),
                    "title": (job.get("title") or "")[:80],
                },
                ensure_ascii=False,
            ),
            flush=True,
        )
        if outcome.get("blocked"):
            blocked = True
            if _is_linkedin(url):
                linkedin_blocked = True
                linkedin_block_streak += 1
                if linkedin_block_streak >= linkedin_block_stop:
                    skip_linkedin = True
                continue
            break
        if _is_linkedin(url):
            linkedin_block_streak = 0
        if outcome.get("workplace"):
            _apply_workplace(payload, url, outcome["workplace"])
        elif (job.get("workplace") or "unknown") == "unknown":
            guessed = infer(job.get("title") or "", job.get("location") or "", job.get("company") or "")
            if guessed != "unknown":
                _apply_workplace(payload, url, guessed)
        if outcome.get("closed"):
            row = {
                "url": url,
                "title": job.get("title") or "",
                "source": _host(url),
            }
            closed_rows.append(row)
            add_urls([row], reason="inactive")
        elif not outcome.get("blocked") and (outcome.get("status") or 0) == 200:
            open_cache = _load_open_cache()
            open_cache[url_key(url)] = {"checked_at": time.time(), "workplace": outcome.get("workplace") or ""}
            _save_open_cache(open_cache)
    closed_map = closed_keys(load_closed())
    removed_jobs = _purge_jobs(payload, closed_map)
    removed_posts = _mark_posts(payload, closed_map)
    removed_ats = _purge_ats(closed_map)
    if removed_jobs or removed_posts or closed_rows or removed_ats:
        write_v2(PAGE, payload)
    elif any((row.get("workplace") or "") for row in (payload.get("jobs") or [])[:20]):
        write_v2(PAGE, payload)
    summary = {
        "checked": len(rows),
        "closed_found": len(closed_rows),
        "removed_jobs": len(removed_jobs),
        "removed_posts": len(removed_posts),
        "removed_ats": removed_ats,
        "blocked": blocked,
        "linkedin_blocked": linkedin_blocked,
        "closed_titles": [row.get("title") for row in closed_rows[:40]],
    }
    RESULT.write_text(
        json.dumps({"summary": summary, "checked": rows}, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    print(json.dumps(summary, ensure_ascii=False), flush=True)
    return summary


def backfill_workplaces():
    payload = load_page()
    changed = 0
    for bucket in ("jobs", "posts"):
        rows = []
        for row in payload.get(bucket) or []:
            before = (row.get("workplace") or "unknown").lower()
            filled = fill_row(row)
            after = (filled.get("workplace") or "unknown").lower()
            if before != after and after in {"remote", "hybrid", "onsite"}:
                changed += 1
            rows.append(filled)
        payload[bucket] = rows
    write_v2(PAGE, payload)
    if ATS_PATH.exists():
        try:
            ats = json.loads(ATS_PATH.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            ats = None
        if ats:
            ats["jobs"] = [fill_row(row) for row in ats.get("jobs") or []]
            ATS_PATH.write_text(json.dumps(ats, ensure_ascii=False, indent=2), encoding="utf-8")
    return {"updated": changed}


def main(limit=500, include_linkedin=True):
    filled = backfill_workplaces()
    summary = purge(limit=limit, include_linkedin=include_linkedin)
    summary["workplace_backfill"] = filled.get("updated") or 0
    return summary


if __name__ == "__main__":
    main()
