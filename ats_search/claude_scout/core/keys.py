"""Normalised keys for comparing companies, role titles and addresses across sources."""

from __future__ import annotations

import html
import re

_LEGAL = re.compile(r"\b(inc|llc|ltd|gmbh|corp|corporation|limited|plc|lp|sa|co)\b", re.I)
_PLACE_TAG = re.compile(r"\b(remote|hybrid|onsite|on[\s-]?site|fully[\s-]?remote|office|warsaw|poland|ukraine|kyiv|"
                        r"cyprus|limassol|eu|emea|worldwide)\b", re.I)
_CORP_TAG = re.compile(r"\b(technologies|technology|software|solutions|solution|systems|system|group|holding|holdings|"
                       r"labs|lab|studio|studios|interactive|company|companies|partners|partner|services|"
                       r"international|ventures|venture)\b", re.I)
_SUFFIXES = ("technologies", "technology", "software", "solutions", "solution", "systems", "system", "group",
             "holdings", "holding", "studios", "studio", "interactive", "services", "international")
# job sites, not employers
BOARD_FIRMS = {"xing", "xingtesters", "reed", "indeed", "djinni", "remotive", "remotiveqa", "remoteok", "euremotejobs",
               "jobsqa", "landingjobs", "sponsorapply", "remoteyeah"}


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


def url_key(url: str) -> str:
    text = re.sub(r"^www\.", "", re.sub(r"^https?://", "", (url or "").strip().lower()))
    text = text.split("#")[0]
    text, _, query = text.partition("?")
    text = text.rstrip("/")
    # some career pages tell vacancies apart only by a parameter; tracking parameters are dropped
    ids = sorted(p for p in query.split("&") if p.split("=")[0] in ("gh_jid", "jobid", "job_id", "jid", "ashby_jid", "id") and "=" in p)
    return text + ("?" + "&".join(ids) if ids else "")
