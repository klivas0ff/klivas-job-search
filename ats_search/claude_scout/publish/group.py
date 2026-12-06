"""R7: one role in several countries. Poland exists -> only Poland; else every country."""

from __future__ import annotations

import re

from claude_scout.policy.geo import countries_in

_COUNTRY_SUFFIX = re.compile(r"\s*[\(\[\-–|,]\s*(?:remote\s*[-,]?\s*)?[A-Za-z .]+[\)\]]?\s*$")


def role_key(company: str, title: str) -> tuple[str, str]:
    t = title or ""
    m = re.search(r"\s*\(([^)]*)\)\s*$", t)
    if m and countries_in(m.group(1)):  # "Manual QA Engineer (Poland)" -> base title; "(Banking)" stays
        t = t[: m.start()]
    t = " ".join(re.sub(r"[^a-z0-9+#/ ]", " ", t.lower()).split())
    return ((company or "").strip().lower(), t)


_LEGAL = re.compile(r"\b(?:inc|llc|ltd|limited|gmbh|ag|ab|as|oy|sa|bv|plc|corp|co|sp z o o|sp zoo|d o o|doo)\b")


def merge_copies(rows: list[dict], first_choice: frozenset = frozenset()) -> list[dict]:
    """The same ad on two sites (same employer, role and country) is one row; the employer's own board wins."""
    kept: dict[tuple, dict] = {}
    out = []
    for row in rows:
        company = re.sub(r"[^a-z0-9]", "", _LEGAL.sub(" ", re.sub(r"[^a-z0-9]+", " ", (row.get("company") or "").lower())))
        if not company:
            out.append(row)
            continue
        key = (company, role_key("", row.get("title", ""))[1], row.get("country") or "")
        old = kept.get(key)
        if old is None:
            kept[key] = row
            continue
        sites = list(old.get("sources") or []) + list(row.get("sources") or [])
        if (row.get("sources") or [""])[0] in first_choice and (old.get("sources") or [""])[0] not in first_choice:
            kept[key], old = row, old
            sites = list(row.get("sources") or []) + sites
        if sites:
            kept[key] = dict(kept[key], sources=list(dict.fromkeys(sites)))
    return out + list(kept.values())


def apply_r7(rows: list[dict]) -> list[dict]:
    """rows need company, title, country; returns rows to show, each with group_size."""
    groups: dict[tuple[str, str], list[dict]] = {}
    for row in rows:
        groups.setdefault(role_key(row.get("company", ""), row.get("title", "")), []).append(row)
    shown = []
    for members in groups.values():
        poland = [r for r in members if r.get("country") == "Poland"]
        keep = poland[:1] if poland else members
        if poland:
            keep = [dict(poland[0], poland_locations=sorted({r.get("location", "") for r in poland}))]
        for r in keep:
            r = dict(r)
            r["group_size"] = len(members)
            r["group_countries"] = sorted({m.get("country") or "?" for m in members})
            shown.append(r)
    return shown
