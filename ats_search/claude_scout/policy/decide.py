"""Single decision policy for every channel (KF-6), rules R1–R12.

First matching `rejected` wins. Otherwise accumulated `uncertain` wins.
Otherwise `accepted`. Every reason carries a quote taken from the document.
"""

from __future__ import annotations

import re

from claude_scout.core.contracts import Decision, Document, Evidence
from claude_scout.policy import geo
from claude_scout.policy.role import ACTIVE as ROLE
from claude_scout.policy.screen import automation
from claude_scout.policy.signals import Signals, extract

POLICY_VERSION = "claude-policy-18"

_HEAD_REMOTE = re.compile(r"remote|work from home|віддален|удал[её]н|zdaln", re.I)
_HEAD_HYBRID = re.compile(r"hybrid|гібрид|гибрид|hybryd", re.I)
_HEAD_ONSITE = re.compile(r"on-?site|in[- ]office|stacjonarn", re.I)


# Remote boards state where a candidate may live; that list outranks "global company" wording in the text (R2/R3).
REMOTE_BOARDS = {"remotive", "remoteok", "jobicy", "weworkremotely", "workingnomads", "remoteyeah", "trulyremote"}
_ANYWHERE = re.compile(r"worldwide|anywhere|europe|(?<![a-z])(?:emea|eu|cet)(?![a-z])|global|international", re.I)


_CANDIDATES_OF = re.compile(r"((?:[A-Z][A-Za-z.]*\s)?[A-Z][A-Za-z.]*)[- ]based candidates|candidates (?:based |located )?in (?:the )?([A-Z][A-Za-z ]{1,30})")


def _closed_to_europe(doc: Document) -> bool:
    where = (doc.location or "").strip()
    if doc.source not in REMOTE_BOARDS or not where or _ANYWHERE.search(where):
        return False
    named = geo.countries_in(where)
    if any(geo.status(c) in ("allowed", "open") for c in named):
        return False
    return bool(named)


def _out(kind: str, code: str, quote: str, workplace: str = "unknown", country: str = "") -> Decision:
    return Decision(kind, [f"{kind}:{code}"], [Evidence(f"{kind}:{code}", quote)], workplace, country, POLICY_VERSION)


def _workplace(doc: Document, s: Signals) -> tuple[str, str]:
    if s.has("onsite_explicit"):
        return "onsite", s.of("onsite_explicit")[0].quote
    structured = (doc.structured.get("workplace") or "").lower()
    if structured in {"remote", "hybrid", "onsite"}:
        return structured, f"structured workplace={structured}"
    head = f"{doc.title} {doc.location}"
    for mode, pattern in (("hybrid", _HEAD_HYBRID), ("remote", _HEAD_REMOTE), ("onsite", _HEAD_ONSITE)):
        if m := pattern.search(head):
            return mode, head.strip()
    if s.has("office_weekly") or s.has("wp_hybrid"):
        hit = (s.of("wp_hybrid") or s.of("office_weekly"))[0]
        return "hybrid", hit.quote
    if s.has("wp_remote"):
        return "remote", s.of("wp_remote")[0].quote
    if s.has("wp_onsite"):
        return "onsite", s.of("wp_onsite")[0].quote
    return "unknown", ""


def _primary_country(doc: Document) -> str:
    for text in (doc.location, doc.title):
        named = [c for c in geo.countries_in(text) if c != "Other"]
        if not named and _ANYWHERE.search(text or ""):  # "Global Anywhere" names no country
            continue
        found = named or geo.countries_in(text)
        if found:
            return found[0]
    return ""


def _bad_locks(s: Signals, country: str) -> list[tuple[str, str]]:
    """Locks that tie the role to a place outside the allowed geography."""
    bad: list[tuple[str, str]] = []
    country_status = geo.status(country) if country else ""
    for hit in s.hits:
        if not hit.kind.startswith("lock_"):
            continue
        kind = hit.kind[5:]
        if kind in ("reside", "authorization") and hit.value:
            targets = geo.countries_in(hit.value)
            low = hit.value.lower()
            if any(w in low for w in ("europe", "eu ", "eu,", "the eu", "eea", "emea", "poland")) and not any(
                geo.status(t) in ("north_america", "outside") for t in targets
            ):
                continue
            if targets and all(geo.status(t) == "allowed" for t in targets):
                continue
            code = "work_authorization" if kind == "authorization" else "location_lock"
            if targets or country_status in ("north_america", "outside", ""):
                bad.append((code, hit.quote))
            continue
        if kind == "authorization":  # no sponsorship
            if country_status in ("north_america", "outside"):
                bad.append(("work_authorization", hit.quote))
            continue
        if kind == "clearance" and (m := _CANDIDATES_OF.search(hit.quote)):
            asked = [c for c in geo.countries_in(m.group(1) or m.group(2)) if c != "Other"]
            if asked and country and country not in asked:  # "UK based candidates must hold..." on a Warsaw role
                continue
        if kind in ("citizenship", "clearance"):
            bad.append(("work_authorization", hit.quote))
            continue
        if kind in ("us_benefits", "us_hours", "us_states"):
            if country_status != "allowed" or kind == "us_states":
                bad.append(("location_lock", hit.quote))
            continue
        if kind == "onsite_presence":
            if country_status in ("north_america", "outside"):
                bad.append(("location_lock", hit.quote))
            continue
        if kind == "relocation":
            targets = geo.countries_in(hit.quote)
            if not targets or any(t != geo.POLAND for t in targets):
                if country != geo.POLAND:
                    bad.append(("relocation", hit.quote))
    return bad


def decide(doc: Document) -> Decision:
    s = extract(doc.title, doc.location, doc.text, doc.structured)

    if s.has("closed"):
        return _out("rejected", "closed", s.of("closed")[0].quote)
    if doc.http_status in (404, 410):
        return _out("rejected", "closed", f"http {doc.http_status}")
    if doc.kind == "job" and doc.http_status not in (200, None):
        return _out("uncertain", "fetch_failed", f"http {doc.http_status}")
    if doc.kind == "job" and not doc.text.strip():
        return _out("uncertain", "fetch_failed", "empty document text")

    if s.has("stub"):
        return _out("rejected", "not_qa", s.of("stub")[0].quote)
    if s.has("not_qa"):
        return _out("rejected", "not_qa", s.of("not_qa")[0].quote)
    if s.has("not_software_qa"):
        return _out("rejected", "not_qa", s.of("not_software_qa")[0].quote)
    if doc.kind == "job" and s.has("not_qa_title"):
        return _out("rejected", "not_qa", doc.title)

    if s.has("junior") and ROLE.reject_junior:
        return _out("rejected", "level_junior", s.of("junior")[0].quote)
    if s.has("entry_text") and not s.has("senior_plus") and ROLE.reject_junior:
        return _out("rejected", "level_junior", s.of("entry_text")[0].quote)
    if s.has("middle") and ROLE.reject_middle:
        return _out("rejected", "level_middle", s.of("middle")[0].quote)

    if s.has("automation_title"):
        return _out("rejected", "automation_primary", s.of("automation_title")[0].quote)
    # the word list only nominates; section, alternative and familiarity wording are judged by the context classifier
    if s.has("automation_required") and not s.has("manual_signal") and automation("", doc.text)[0] in ("A5", "A6"):
        return _out("rejected", "automation_primary", s.of("automation_required")[0].quote)

    if s.has("polish_jd"):
        return _out("rejected", "language_polish_jd", s.of("polish_jd")[0].quote)
    if s.has("foreign_jd"):
        return _out("rejected", "language_required", s.of("foreign_jd")[0].quote)
    if s.has("language_required"):
        return _out("rejected", "language_required", s.of("language_required")[0].quote)

    workplace, wp_quote = _workplace(doc, s)
    country = _primary_country(doc)
    if not country and not _ANYWHERE.search(doc.location or ""):
        body_countries = [c for c in geo.countries_in(doc.text) if c != "Other"]
        if body_countries and geo.status(body_countries[0]) in ("north_america",):
            country = body_countries[0]
    if s.has("onsite_explicit"):  # the office named in that sentence outranks the posting's city list
        named = [c for c in geo.countries_in(s.of("onsite_explicit")[0].quote) if c != "Other"]
        if named:
            country = geo.POLAND if geo.POLAND in named else named[0]
    status = geo.status(country) if country else ""

    def out(kind: str, code: str, quote: str) -> Decision:
        return _out(kind, code, quote, workplace, country)

    for code, quote in _bad_locks(s, country):
        return out("rejected", code, quote)

    if _closed_to_europe(doc):
        return out("rejected", "location_lock", f"candidates must be in: {doc.location}")

    international = s.of("international")
    monthly = s.of("office_monthly")
    weekly = s.of("office_weekly")
    biweekly = s.of("office_biweekly")  # undecided (more than monthly, less than weekly)

    if workplace == "onsite":
        if country == geo.POLAND:
            return out("accepted", "onsite_poland", wp_quote or doc.location)
        if country:
            return out("rejected", "onsite_outside_pl", wp_quote or doc.location)
        return out("uncertain", "workplace_unknown", wp_quote or "onsite, country not stated")

    if workplace == "hybrid":
        if country == geo.POLAND:
            return out("accepted", "hybrid_poland", wp_quote or doc.location)
        if status in ("north_america", "outside"):
            return out("rejected", "geo_outside_scope", doc.location or wp_quote)
        if weekly:
            return out("rejected", "office_weekly_outside_pl", weekly[0].quote)
        if status == "open":
            return out("uncertain", "geo_open_question", doc.location)
        if biweekly:
            return out("uncertain", "office_frequency_unknown", biweekly[0].quote)
        if monthly:
            return out("accepted", "remote_europe_monthly_visits", monthly[0].quote)
        return out("uncertain", "office_frequency_unknown", wp_quote or doc.location)

    if workplace == "remote":
        if weekly and country != geo.POLAND:
            return out("rejected", "office_weekly_outside_pl", weekly[0].quote)
        if biweekly and country != geo.POLAND:
            return out("uncertain", "office_frequency_unknown", biweekly[0].quote)
        if status == "open":
            return out("uncertain", "geo_open_question", doc.location)
        if status == "north_america":
            if international:
                return out("accepted", "remote_international", international[0].quote)
            return out("uncertain", "no_evidence_international", doc.location or wp_quote)
        if status == "outside":
            if international:
                return out("accepted", "remote_international", international[0].quote)
            return out("rejected", "geo_outside_scope", doc.location)
        if monthly:
            return out("accepted", "remote_europe_monthly_visits", monthly[0].quote)
        if status == "allowed":
            return out("accepted", "remote_europe", f"{wp_quote} | {doc.location}" if doc.location and doc.location not in wp_quote else wp_quote or doc.location)
        if international:
            return out("accepted", "remote_international", international[0].quote)
        return out("uncertain", "no_evidence_international", wp_quote or "remote, region not stated")

    if country == geo.POLAND:
        return out("accepted", "poland_mode_unknown", doc.location)
    if status in ("north_america", "outside"):
        return out("rejected", "geo_outside_scope", doc.location)
    return out("uncertain", "workplace_unknown", doc.location or "workplace not stated")
