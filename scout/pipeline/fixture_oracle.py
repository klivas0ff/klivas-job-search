from __future__ import annotations

import re
from typing import Any

from scout.pipeline.contracts import VerificationResult

_JUNIOR = re.compile(
    r"\b(junior|trainee|intern|internship|entry[- ]level|graduate|apprentice|0-1 years|stażysta|młodszy)\b",
    re.I,
)
_MIDDLE = re.compile(r"\b(middle|mid[- ]level|intermediate|regular|мидл|tester regular)\b", re.I)
_SENIOR = re.compile(r"\b(senior|старший|starszy|senior-level)\b", re.I)
_NON_QA = re.compile(
    r"\b(product manager|project manager|business analyst|sales|developer)\b",
    re.I,
)
_CLOSED = re.compile(
    r"no longer accepting|applications closed|not accepting applications",
    re.I,
)
_AUTOMATION_PRIMARY = re.compile(
    r"\b(sdet|build and maintain automation|own automated regression|automation frameworks)\b",
    re.I,
)
_OPTIONAL_AUTO = re.compile(r"nice[- ]to[- ]have|not required|optional.{0,40}automation", re.I)


def classify_fixture(row: dict[str, Any]) -> VerificationResult:
    title = row.get("title") or ""
    text = f"{title}\n{row.get('description') or ''}\n{row.get('availability_ui') or ''}"
    location = row.get("raw_location") or ""
    key = row.get("url") or row.get("id") or "unknown"

    availability = "OPEN"
    if _CLOSED.search(text) or _CLOSED.search(row.get("availability_ui") or ""):
        availability = "CLOSED"

    role_family = "SOFTWARE_QA"
    if _NON_QA.search(title) or (
        _NON_QA.search(text) and not re.search(r"\b(qa|tester|quality assurance)\b", title, re.I)
    ):
        role_family = "NON_QA"

    seniority = "UNCLEAR"
    if _SENIOR.search(title):
        seniority = "SENIOR"
    elif _JUNIOR.search(title):
        seniority = "JUNIOR"
    elif _MIDDLE.search(title):
        seniority = "MIDDLE"
    elif _SENIOR.search(text) and not _JUNIOR.search(title):
        seniority = "SENIOR"
    elif _JUNIOR.search(text) and not _SENIOR.search(text):
        seniority = "JUNIOR"
    elif _MIDDLE.search(text) and not _SENIOR.search(text):
        seniority = "MIDDLE"

    automation = "UNKNOWN"
    if _AUTOMATION_PRIMARY.search(text):
        automation = "AUTOMATION_PRIMARY"
    elif _OPTIONAL_AUTO.search(text):
        automation = "MANUAL_WITH_OPTIONAL_AUTOMATION"
    elif re.search(r"\bmanual\b", text, re.I):
        automation = "MANUAL_PRIMARY"
    elif re.search(r"\bautomation\b", text, re.I):
        automation = "MIXED"

    workplace = "UNKNOWN"
    loc = location.lower()
    if "hybrid" in loc:
        workplace = "HYBRID"
    elif "remote" in loc:
        workplace = "REMOTE"
    elif location.strip():
        workplace = "ONSITE"

    eligible = ["PL"] if re.search(r"poland|warsaw|krak|polska|warszawa", f"{location} {text}", re.I) else []

    reason_codes: list[str] = []
    decision = "REVIEW"

    if availability == "CLOSED":
        decision = "REJECT"
        reason_codes.append("AVAILABILITY_CLOSED")
    elif role_family == "NON_QA":
        decision = "REJECT"
        reason_codes.append("ROLE_FAMILY_NON_QA")
    elif seniority == "JUNIOR":
        decision = "REJECT"
        reason_codes.append("SENIORITY_JUNIOR")
    elif seniority == "MIDDLE":
        decision = "REJECT"
        reason_codes.append("SENIORITY_MIDDLE")
    elif automation == "AUTOMATION_PRIMARY":
        decision = "REJECT"
        reason_codes.append("AUTOMATION_PRIMARY")
    elif role_family == "SOFTWARE_QA" and seniority == "SENIOR" and automation in (
        "MANUAL_PRIMARY",
        "MANUAL_WITH_OPTIONAL_AUTOMATION",
        "UNKNOWN",
    ):
        decision = "ACCEPT"
        reason_codes.append("SENIOR_MANUAL_PRIMARY")
    else:
        reason_codes.append("NEEDS_REVIEW")

    return VerificationResult(
        candidate_key=str(key),
        decision=decision,
        role_family=role_family,
        seniority=seniority,
        automation_profile=automation,
        availability_status=availability,
        workplace_type=workplace,
        employment_type="FULL_TIME",
        requested_regions=["PL"],
        eligible_countries=eligible,
        reason_codes=reason_codes,
        evidence=[{"section": "fixture", "quote": (row.get("description") or "")[:180]}],
        policy_version="v1-draft-oracle",
    )
