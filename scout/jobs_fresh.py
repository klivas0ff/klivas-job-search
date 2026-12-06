import json
import re
from datetime import datetime, timezone
from pathlib import Path

from scout.closed_urls import is_closed, load as load_closed
from scout.company_suppress import is_board_firm, is_suppressed, load as load_suppress, seed_from_applications
from scout.job_identity import company_key, load_applications, same_company, same_role, title_key
from scout.logio import append_jsonl
from scout.us_place import us_place
from scout.v2_match import dropped
from scout.v2_page import write_v2
from scout.v2_places import outside_region


OUT = Path(__file__).resolve().parents[1] / "out" / "scout"
PAGE = OUT / "v2.html"
JSONL = OUT / "v2-jobs.jsonl"
FRESH_FILES = (
    OUT / "fresh-feeds.json",
    OUT / "fresh-boards.json",
    OUT / "fresh-ua.json",
    OUT / "fresh-hitmarker.json",
    OUT / "fresh-cycle.json",
    OUT / "fresh-simple-life.json",
    OUT / "fresh-ab-b.json",
    OUT / "fresh-linkedin.json",
)


def _stamp():
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def url_key(url):
    text = (url or "").strip().lower()
    text = re.sub(r"^https?://", "", text)
    text = re.sub(r"^www\.", "", text)
    text = text.split("#")[0].split("?")[0].rstrip("/")
    host, _, path = text.partition("/")
    if host.endswith("ingamejob.com"):
        return "ingamejob.com/" + path
    if host.endswith("linkedin.com"):
        return "linkedin.com/" + path
    if host.endswith("remoterocketship.com"):
        path = path.replace("publicjobs/company/", "company/")
        path = re.sub(r"^[a-z]{2}/company/", "company/", path)
        return "remoterocketship.com/" + path
    return text


def load_page():
    text = PAGE.read_text(encoding="utf-8")
    start = text.find("const DATA = ")
    if start < 0:
        raise SystemExit("v2.html has no DATA")
    start += len("const DATA = ")
    end = text.find(";\nconst VIEWS", start)
    if end < 0:
        raise SystemExit("v2.html DATA block is not closed")
    return json.loads(text[start:end])


def _known(payload):
    urls = set()
    names = set()
    for job in (payload.get("jobs") or []) + (payload.get("playtests") or []):
        key = url_key(job.get("url"))
        if key:
            urls.add(key)
        firm = company_key(job.get("company"))
        title = title_key(job.get("title"))
        if firm and title:
            names.add((firm, title))
    return urls, names


def _already(job, urls, names, applications, suppress=None, closed=None):
    key = url_key(job.get("url"))
    if not key or key in urls:
        return True
    if is_closed(job.get("url") or "", closed):
        return True
    firm = company_key(job.get("company"))
    title = title_key(job.get("title"))
    if firm and title and (firm, title) in names:
        return True
    if is_board_firm(firm):
        return True
    if is_suppressed(job.get("company") or "", suppress):
        return True
    for application in applications:
        app_firm = company_key(application.get("company"))
        if not same_company(firm, app_firm):
            continue
        return True
    return False


def _incoming(only: Path | None = None):
    """Load fresh job batches. If only is set, read that file alone (honest channel novel)."""
    rows = []
    paths = (only,) if only is not None else FRESH_FILES
    for path in paths:
        if not path or not path.exists():
            continue
        try:
            payload = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            continue
        jobs = payload.get("jobs") if isinstance(payload, dict) else payload
        if isinstance(jobs, list):
            rows.extend(job for job in jobs if isinstance(job, dict))
    return rows


def purge_suppressed(payload=None, suppress=None, closed=None):
    data = payload if payload is not None else load_page()
    suppress = suppress if suppress is not None else load_suppress()
    closed = closed if closed is not None else load_closed()
    applications = load_applications()
    kept = []
    removed = 0
    for job in data.get("jobs") or []:
        if _already(job, set(), set(), applications, suppress, closed):
            removed += 1
            continue
        kept.append(job)
    data["jobs"] = kept
    return data, removed


def merge(only: Path | None = None, purge: bool = True):
    seed_from_applications()
    payload = load_page()
    urls, names = _known(payload)
    applications = load_applications()
    suppress = load_suppress()
    closed = load_closed()
    purged = 0
    if purge:
        payload, purged = purge_suppressed(payload, suppress, closed)
        urls, names = _known(payload)
    added = []
    seen = set()
    for job in _incoming(only):
        if dropped(job.get("title")) or "<" in (job.get("title") or ""):
            continue
        place_blob = f"{job.get('location') or ''} {job.get('title') or ''} {job.get('geo') or ''}"
        if outside_region(job.get("url"), place_blob):
            continue
        if us_place(job.get("url") or "", place_blob, job.get("company") or ""):
            continue
        if job.get("kind") not in ("qa", "playtest"):
            continue
        key = url_key(job.get("url"))
        if _already(job, urls, names, applications, suppress, closed) or key in seen:
            continue
        seen.add(key)
        urls.add(key)
        firm = company_key(job.get("company"))
        title = title_key(job.get("title"))
        if firm and title:
            names.add((firm, title))
        job = dict(job)
        job["url"] = (job.get("url") or "").split("#")[0].split("?")[0]
        job["foundAt"] = _stamp()
        from scout.workplace_infer import fill_row

        job = fill_row(job)
        if (job.get("workplace") or "unknown") == "unknown":
            from scout.v2_match import workplace as guess_workplace

            mode = guess_workplace(job.get("title") or "", job.get("location") or "", job.get("geo") or "")
            if mode != "unknown":
                job["workplace"] = mode
        added.append(job)
    if added or purged:
        payload["jobs"] = added + (payload.get("jobs") or [])
        for job in added:
            append_jsonl(JSONL, job)
    payload["generated"] = datetime.now().date().isoformat()
    write_v2(PAGE, payload)
    print(json.dumps({"added": len(added), "purged": purged, "titles": [job.get("title") for job in added[:30]]}, ensure_ascii=False), flush=True)
    return added


if __name__ == "__main__":
    merge()
