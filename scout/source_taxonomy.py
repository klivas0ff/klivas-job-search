"""Разделение: aggregators (job boards с профилем) vs ATS dashboards (Greenhouse/Ashby/…)."""

from __future__ import annotations

import re
from urllib.parse import urlparse

ATS_PLATFORMS = {
    "greenhouse": ("greenhouse.io", "boards.greenhouse.io", "job-boards.greenhouse.io"),
    "ashby": ("ashbyhq.com", "jobs.ashbyhq.com"),
    "lever": ("lever.co", "jobs.lever.co"),
    "workable": ("workable.com", "apply.workable.com", "jobs.workable.com"),
    "bamboohr": ("bamboohr.com",),
    "smartrecruiters": ("smartrecruiters.com",),
    "teamtailor": ("teamtailor.com",),
    "personio": ("personio.de", "personio.com"),
    "recruitee": ("recruitee.com",),
    "softgarden": ("softgarden.io", "softgarden.com"),
    "elevato": ("elevatointelligence.com", "elevato.net"),
    "pinpoint": ("pinpointhq.com",),
    "join": ("join.com",),
    "breezy": ("breezy.hr",),
    "workday": ("myworkdayjobs.com", "workday.com"),
}

ATS_SOURCE_LABELS = {
    "greenhouse",
    "ashby",
    "lever",
    "workable",
    "bamboohr",
    "smartrecruiters",
    "teamtailor",
    "personio",
    "recruitee",
    "softgarden",
    "elevato",
    "pinpoint",
    "join",
    "breezy",
    "workday",
    "leo vegas ashby",
    "welcome to the jungle",
}

AGGREGATOR_NAMES = {
    "linkedin",
    "linkedin-week",
    "dou",
    "dou jobs",
    "gamedev dou",
    "djinni",
    "hitmarker",
    "just join it",
    "just join remote",
    "skillshot (pl)",
    "skillshot",
    "work.ua it",
    "work.ua",
    "ingame job",
    "ingamejob",
    "remotive qa",
    "remotive",
    "remoteok qa",
    "remoteok",
    "eu remote jobs qa",
    "no fluff remote",
    "nofluff-api",
    "landing.jobs qa remote",
    "landing.jobs",
    "arbeitnow-api",
    "jobs.ch qa",
    "meteojob",
    "cyprus work qa",
    "cyprus work",
    "dice.com",
    "devquest",
    "jobware.de",
    "tvinna.is",
    "remote rocketship qa",
    "devjob.ro",
    "games farm",
    "trulyremotework",
    "trulyremote trust wallet",
    "thehive.games",
    "thehive.games twin harbour",
    "reed",
    "indeed",
    "xing",
    "emploive",
}

COMPANY_AS_SOURCE_BLOCK = {
    "wargaming",
    "playtech",
    "supercell",
    "kindred group",
    "twin harbour",
    "gr8 tech",
    "gr8 tech manual qa page",
    "smoking gun interactive",
    "leovegas",
    "leo vegas",
    "leo vegas group",
    "flosum",
}


def ats_from_url(url: str) -> str | None:
    host = (urlparse(url or "").hostname or "").lower()
    if host.startswith("www."):
        host = host[4:]
    for ats, hosts in ATS_PLATFORMS.items():
        if any(host == h or host.endswith("." + h) for h in hosts):
            return ats
    return None


def is_ats_source_label(name: str) -> bool:
    key = (name or "").strip().lower()
    if not key:
        return False
    if key in ATS_SOURCE_LABELS:
        return True
    if any(key == a or key.endswith(" " + a) or key.startswith(a + " ") for a in ATS_SOURCE_LABELS):
        return True
    if "ashby" in key or "greenhouse" in key or "workable" in key:
        return True
    return False


def is_aggregator_source_label(name: str) -> bool:
    key = (name or "").strip().lower()
    if not key:
        return False
    if is_ats_source_label(key):
        return False
    if key in COMPANY_AS_SOURCE_BLOCK:
        return False
    if key in AGGREGATOR_NAMES:
        return True
    if key.startswith("ab-") or key.startswith("reverse"):
        return False
    return key in AGGREGATOR_NAMES


def classify_source_label(name: str) -> str:
    key = (name or "").strip().lower()
    if is_ats_source_label(key):
        return "ats"
    if key in COMPANY_AS_SOURCE_BLOCK:
        return "company"
    if is_aggregator_source_label(key):
        return "aggregator"
    if re.search(r"\b(jobs?|career|vacanc)", key):
        return "aggregator"
    return "other"


def aggregator_filter_options(source_counts: dict[str, int]) -> list[tuple[str, int]]:
    rows = []
    for name, count in source_counts.items():
        if classify_source_label(name) == "aggregator":
            rows.append((name, count))
    rows.sort(key=lambda item: item[0].lower())
    return rows
