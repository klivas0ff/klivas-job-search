import html
import json
import os
import re
from pathlib import Path
from urllib.parse import urlparse
from urllib.request import urlopen


ROOT = Path(__file__).resolve().parents[1]
THREADS = ROOT / "threads"
_LEGAL = re.compile(r"\b(inc|llc|ltd|gmbh|corp|corporation|limited|plc|lp|sa|co)\b", re.I)
_PLACE_TAG = re.compile(
    r"\b(remote|hybrid|onsite|on[\s-]?site|fully[\s-]?remote|office|warsaw|poland|ukraine|kyiv|"
    r"cyprus|limassol|eu|emea|worldwide)\b",
    re.I,
)
_CORP_TAG = re.compile(
    r"\b(technologies|technology|software|solutions|solution|systems|system|group|holding|holdings|"
    r"labs|lab|studio|studios|interactive|company|companies|partners|partner|services|"
    r"international|ventures|venture)\b",
    re.I,
)
_FILLER = {"remote", "hybrid", "onsite", "full", "time", "part", "office", "work", "in", "the", "a", "and", "for", "fully"}


_TRAIL_SUFFIXES = (
    "technologies",
    "technology",
    "software",
    "solutions",
    "solution",
    "systems",
    "system",
    "group",
    "holdings",
    "holding",
    "studios",
    "studio",
    "interactive",
    "services",
    "international",
)


def company_key(name):
    raw = html.unescape(name or "").lower().replace("&", " and ")
    raw = _LEGAL.sub(" ", raw)
    raw = _PLACE_TAG.sub(" ", raw)
    raw = _CORP_TAG.sub(" ", raw)
    key = re.sub(r"[^a-z0-9]+", "", raw)
    for suffix in _TRAIL_SUFFIXES:
        if key.endswith(suffix) and len(key) - len(suffix) >= 4:
            key = key[: -len(suffix)]
            break
    return key


def title_key(title):
    raw = html.unescape(title or "").lower()
    raw = re.sub(r"[^a-z0-9+#]+", " ", raw)
    return " ".join(raw.split())


def title_tokens(title):
    return [token for token in title_key(title).split() if token not in _FILLER]


def same_company(left, right):
    if not left or not right:
        return False
    if left == right:
        return True
    short, long = (left, right) if len(left) <= len(right) else (right, left)
    if len(short) < 4:
        return False
    if long.startswith(short) or short in long:
        return len(short) / len(long) >= 0.5
    return False


def same_role(left, right):
    job = title_key(left)
    applied = title_key(right)
    if not job or not applied:
        return False
    short, long = (applied, job) if len(applied) <= len(job) else (job, applied)
    if long.startswith(short + " ") and len(short.split()) >= 3:
        return True
    job_tokens = title_tokens(left)
    applied_tokens = title_tokens(right)
    if not job_tokens or not applied_tokens:
        return False
    if not set(applied_tokens).issubset(job_tokens):
        return False
    return len(applied_tokens) / len(job_tokens) >= 0.75


def _url_rank(url):
    host = urlparse(url or "").netloc.lower()
    if "linkedin" in host:
        return 3
    if "hitmarker" in host or "simplyhired" in host or "xing.com" in host:
        return 2
    return 0


def _join_locations(jobs):
    found = []
    for job in jobs:
        place = (job.get("location") or "").strip()
        if place and place not in found:
            found.append(place)
    if len(found) <= 3:
        return " · ".join(found)
    return " · ".join(found[:3]) + f" · +{len(found) - 3}"


def dedupe_jobs(jobs):
    groups = {}
    order = []
    for job in jobs:
        if not job:
            continue
        key = (company_key(job.get("company")), title_key(job.get("title")))
        if not key[0] or not key[1]:
            key = ("url", job.get("url") or str(id(job)))
        if key not in groups:
            groups[key] = []
            order.append(key)
        groups[key].append(job)
    merged = []
    for key in order:
        rows = groups[key]
        chosen = sorted(rows, key=lambda job: (_url_rank(job.get("url")), len(job.get("location") or "")))[0]
        sources = []
        for row in rows:
            for source in row.get("sources") or []:
                if source not in sources:
                    sources.append(source)
        item = dict(chosen)
        item["sources"] = sources
        item["location"] = _join_locations(rows)
        if any(row.get("workplace") == "remote" for row in rows):
            item["workplace"] = "remote"
        item["applied"] = any(row.get("applied") for row in rows)
        merged.append(item)
    return merged


def _file_applications():
    path = ROOT / "data" / "applications.json"
    if not path.exists():
        return []
    try:
        rows = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return []
    if not isinstance(rows, list):
        return []
    return [
        {
            "company": row.get("company") or "",
            "role": row.get("role") or "",
            "via": row.get("via") or "applications.json",
            "note": row.get("note") or "",
        }
        for row in rows
        if isinstance(row, dict) and (row.get("company") or "").strip()
    ]


def _thread_applications():
    found = []
    if not THREADS.exists():
        return found
    for path in THREADS.glob("*/meta.json"):
        try:
            row = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            continue
        found.append(
            {
                "company": row.get("company") or "",
                "role": row.get("role") or "",
                "via": "thread",
                "slug": path.parent.name,
            }
        )
    return found


def load_applications(include_file=True):
    found = []
    seen = set()
    rows = []
    try:
        with urlopen("http://127.0.0.1:%s/api/state" % os.environ.get("PORT", "8765"), timeout=4) as response:
            payload = json.loads(response.read().decode("utf-8"))
        threads = payload.get("threads") or []
        if threads:
            rows.extend(
                {"company": row.get("company") or "", "role": row.get("role") or "", "via": "thread"}
                for row in threads
            )
    except (OSError, json.JSONDecodeError, KeyError, TypeError):
        pass
    if not rows:
        rows.extend(_thread_applications())
    if include_file:
        rows.extend(_file_applications())
    for row in rows:
        firm = company_key(row.get("company"))
        role = title_key(row.get("role"))
        key = (firm, role)
        if not firm or key in seen:
            continue
        seen.add(key)
        found.append(row)
    return found


def hide_applied(jobs, applications=None):
    threads = applications if applications is not None else load_applications()
    try:
        from scout.company_suppress import is_suppressed
    except ImportError:
        is_suppressed = lambda company, payload=None: False  # noqa: E731
    suppress_payload = None
    try:
        from scout.company_suppress import load as load_suppress

        suppress_payload = load_suppress()
    except ImportError:
        suppress_payload = None
    visible = []
    hidden = []
    for job in jobs:
        matched = any(
            same_company(company_key(job.get("company")), company_key(thread.get("company")))
            for thread in threads
        ) or is_suppressed(job.get("company") or "", suppress_payload)
        item = dict(job)
        item["applied"] = matched
        if matched:
            hidden.append(item)
        else:
            visible.append(item)
    return visible, hidden
