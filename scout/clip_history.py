"""What this installation already knows: applications, marks, hidden companies, closed addresses, the list itself.
Used by Scout mode (scout/clip.py) so a copied vacancy is not offered twice. Files are only read.
"""

from __future__ import annotations

import html
import json
import re
from pathlib import Path

from core.home import data_root

_LEGAL = re.compile(r"\b(inc|llc|ltd|gmbh|corp|corporation|limited|plc|lp|sa|co)\b", re.I)
_PLACE_TAG = re.compile(r"\b(remote|hybrid|onsite|on[\s-]?site|fully[\s-]?remote|office|warsaw|poland|ukraine|kyiv|"
                        r"cyprus|limassol|eu|emea|worldwide)\b", re.I)
_CORP_TAG = re.compile(r"\b(technologies|technology|software|solutions|solution|systems|system|group|holding|holdings|"
                       r"labs|lab|studio|studios|interactive|company|companies|partners|partner|services|"
                       r"international|ventures|venture)\b", re.I)
_FILLER = {"remote", "hybrid", "onsite", "full", "time", "part", "office", "work", "in", "the", "a", "and", "for", "fully"}
_SUFFIXES = ("technologies", "technology", "software", "solutions", "solution", "systems", "system", "group",
             "holdings", "holding", "studios", "studio", "interactive", "services", "international")
# job sites, not employers: a hidden "company" with such a name hides nothing
BOARD_FIRMS = {"xing", "xingtesters", "remoterocketship", "emploive", "reed", "indeed", "linkedin", "djinni", "dou",
               "remotive", "remotiveqa", "remoteok", "euremotejobs", "jobsqa", "landingjobs", "sponsorapply", "remoteyeah"}
def company_key(name: str) -> str:
    raw = html.unescape(name or "").lower().replace("&", " and ")
    key = re.sub(r"[^a-z0-9]+", "", _CORP_TAG.sub(" ", _PLACE_TAG.sub(" ", _LEGAL.sub(" ", raw))))
    for suffix in _SUFFIXES:
        if key.endswith(suffix) and len(key) - len(suffix) >= 4:
            return key[: -len(suffix)]
    return key


def title_key(title: str) -> str:
    return " ".join(re.sub(r"[^a-z0-9+#]+", " ", html.unescape(title or "").lower()).split())


def same_company(left: str, right: str) -> bool:
    if not left or not right:
        return False
    if left == right:
        return True
    short, long = (left, right) if len(left) <= len(right) else (right, left)
    return len(short) >= 4 and short in long and len(short) / len(long) >= 0.5


def same_role(left: str, right: str) -> bool:
    job, applied = title_key(left), title_key(right)
    if not job or not applied:
        return False
    short, long = (applied, job) if len(applied) <= len(job) else (job, applied)
    if long.startswith(short + " ") and len(short.split()) >= 3:
        return True
    mine = [t for t in job.split() if t not in _FILLER]
    theirs = [t for t in applied.split() if t not in _FILLER]
    return bool(mine and theirs) and set(theirs) <= set(mine) and len(theirs) / len(mine) >= 0.75


def url_key(url: str) -> str:
    text = re.sub(r"^www\.", "", re.sub(r"^https?://", "", (url or "").strip().lower()))
    text = text.split("#")[0]
    text, _, query = text.partition("?")
    text = text.rstrip("/")
    # some career pages tell vacancies apart only by a parameter; tracking ones are dropped
    ids = sorted(p for p in query.split("&") if p.split("=")[0] in ("gh_jid", "jobid", "job_id", "jid", "ashby_jid", "id") and "=" in p)
    host, _, path = text.partition("/")
    if host.endswith("ingamejob.com"):
        return "ingamejob.com/" + path
    if host.endswith("linkedin.com") and path.startswith("search/"):
        return "linkedin.com/" + path + "?" + "&".join(p for p in query.split("&") if p.startswith("keywords="))
    if host.endswith("linkedin.com"):  # il.linkedin.com/jobs/view/slug-123 and www.linkedin.com/jobs/view/123 are one ad
        job = re.search(r"jobs/view/(?:[^/]*?-)?(\d{6,})", path)
        return "linkedin.com/" + (f"jobs/view/{job.group(1)}" if job else path)
    return text + ("?" + "&".join(ids) if ids else "")


def _read(path: Path, fallback):
    try:
        text = path.read_text(encoding="utf-8", errors="replace")
        # a file with leftovers after its end (two writers at once) still gives the part that is whole
        return json.JSONDecoder().raw_decode(text.lstrip())[0]
    except (OSError, ValueError):
        return fallback


class History:
    def __init__(self, applications: list, marks: dict, hidden: dict, closed: list, board: list):
        self.applications = [(company_key(a.get("company")), a.get("role") or "") for a in applications if a.get("company")]
        self.marked_urls = {url_key(u) for u in marks.get("dismissed_urls") or []}
        names = list(marks.get("dismissed_companies") or [])
        reasons = {}
        for key, row in (hidden or {}).items():
            name = (row.get("name") if isinstance(row, dict) else "") or key
            names.append(name)
            reasons[company_key(name)] = row.get("reason") if isinstance(row, dict) else ""
        self.hidden = {k: reasons.get(k, "dismissed") for k in map(company_key, names) if k and k not in BOARD_FIRMS}
        self.closed = {url_key(u) for u in closed}
        # an ad linked from an aggregator row ("на сайте компании") is on the board too
        self.board_urls = {url_key(u) for j in board for u in (j.get("url"), j.get("companyUrl")) if u}
        self.board_roles = {(company_key(j.get("company")), title_key(j.get("title"))) for j in board if j.get("company")}
        # a check mark on the list also covers the same employer's same role found at another address
        self.marked_roles = {(company_key(j.get("company")), title_key(j.get("title"))) for j in board
                             if j.get("company") and url_key(j.get("url")) in self.marked_urls}

    def status(self, row: dict) -> tuple[str, str]:
        url, firm = url_key(row.get("url")), company_key(row.get("company"))
        role = (firm, title_key(row.get("title")))
        mine = [r for f, r in self.applications if firm and f not in BOARD_FIRMS and same_company(firm, f)]
        if any(same_role(row.get("title", ""), r) for r in mine):
            return "applied", "роль есть в откликах"
        if url in self.marked_urls or (firm and role in self.marked_roles):
            return "marked", "по адресу" if url in self.marked_urls else "та же роль той же компании"
        if mine:
            return "company_applied", f"откликов в компании: {len(mine)}"
        if firm and firm not in BOARD_FIRMS:
            for key, why in self.hidden.items():
                if same_company(firm, key):
                    return "company_hidden", why or "dismissed"
        if url in self.closed:
            return "closed", "список закрытых"
        if url in self.board_urls or (firm and role in self.board_roles):
            return "on_old_board", ""
        return "new", ""


def load(root: Path | None = None) -> History:
    root = root or data_root()
    data = root / "data"
    applications = [a for a in _read(data / "applications.json", []) if isinstance(a, dict)]
    for meta in (root / "threads").glob("*/meta.json"):  # the applications tab: only employer and role are taken
        row = _read(meta, {})
        applications.append({"company": row.get("company"), "role": row.get("role")})
    marks = _read(data / "scout" / "board-marks.json", {})
    hidden = {}
    for name in ("company-blocklist.json", "company-suppress.json"):
        hidden.update(_read(data / "scout" / name, {}).get("companies") or {})
    closed = _read(data / "scout" / "closed-urls.json", {}).get("urls") or {}
    closed = list(closed) if isinstance(closed, dict) else [x.get("url") if isinstance(x, dict) else x for x in closed]
    board = []
    for name in ("v2-data.json", "v3-jobs.json"):
        payload = _read(root / "out" / "scout" / name, {})
        board += (payload.get("jobs") or []) + (payload.get("playtests") or [])
    return History(applications, marks, hidden, closed, board)
