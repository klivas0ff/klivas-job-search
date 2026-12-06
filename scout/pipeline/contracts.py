from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any, Literal


Coverage = Literal["SUCCESS", "PARTIAL", "FAILED", "BLOCKED"]
Decision = Literal["ACCEPT", "REJECT", "REVIEW"]
TechStatus = Literal["UNVERIFIED", "RETRY", "BLOCKED"]
Availability = Literal["OPEN", "CLOSED", "EXPIRED", "REMOVED", "UNKNOWN"]
Workplace = Literal["REMOTE", "HYBRID", "ONSITE", "UNKNOWN"]
Employment = Literal["FULL_TIME", "PART_TIME", "CONTRACT", "TEMPORARY", "UNKNOWN"]
Seniority = Literal["JUNIOR", "MIDDLE", "SENIOR", "UNCLEAR", "UNKNOWN"]
RoleFamily = Literal["SOFTWARE_QA", "NON_QA", "INDUSTRIAL_QA", "UNKNOWN"]
AutomationProfile = Literal[
    "MANUAL_PRIMARY",
    "MANUAL_WITH_OPTIONAL_AUTOMATION",
    "MIXED",
    "AUTOMATION_PRIMARY",
    "UNKNOWN",
]


@dataclass
class SearchTask:
    run_id: str
    query_id: str
    query: str
    requested_country: str
    source: str = "linkedin"
    workplace_modes: tuple[str, ...] = ("all",)
    page_starts: tuple[int, ...] = (0,)
    coverage: Coverage = "FAILED"
    stop_reason: str = ""
    raw_ids: list[str] = field(default_factory=list)
    unique_ids: list[str] = field(default_factory=list)
    http_ok: int = 0
    http_429: int = 0
    meta: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class RawCandidate:
    source: str
    source_job_id: str
    canonical_url: str
    run_id: str
    discovered_at: str
    company: str = ""
    title: str = ""
    raw_description: str = ""
    language: str = ""
    requested_regions: list[str] = field(default_factory=list)
    matched_queries: list[str] = field(default_factory=list)
    raw_location: str = ""
    source_post_id: str = ""
    verification_status: TechStatus | Availability = "UNVERIFIED"
    extractor_version: str = "raw-v1"
    policy_version: str = ""
    evidence: list[dict[str, Any]] = field(default_factory=list)
    meta: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @property
    def candidate_key(self) -> str:
        if self.source_job_id:
            return f"{self.source}:{self.source_job_id}"
        return f"{self.source}:{self.canonical_url}"


@dataclass
class VerificationResult:
    candidate_key: str
    decision: Decision | TechStatus
    role_family: RoleFamily = "UNKNOWN"
    seniority: Seniority = "UNKNOWN"
    automation_profile: AutomationProfile = "UNKNOWN"
    availability_status: Availability = "UNKNOWN"
    workplace_type: Workplace = "UNKNOWN"
    employment_type: Employment = "UNKNOWN"
    requested_regions: list[str] = field(default_factory=list)
    eligible_countries: list[str] = field(default_factory=list)
    reason_codes: list[str] = field(default_factory=list)
    evidence: list[dict[str, str]] = field(default_factory=list)
    policy_version: str = "v1-draft"
    verified_at: str = ""
    shadow_compare: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class PublicationGate:
    policy_version: str = "v1-draft"
    allow_accept: bool = True
    allow_review_publish: bool = False
    require_permalink_for_posts: bool = True
    require_verification: bool = True

    def evaluate(self, result: VerificationResult, *, channel: str = "jobs", url: str = "") -> tuple[bool, str]:
        if result.decision in ("RETRY", "BLOCKED", "UNVERIFIED"):
            return False, f"tech:{result.decision}"
        if result.availability_status in ("CLOSED", "EXPIRED", "REMOVED"):
            return False, f"availability:{result.availability_status}"
        if channel == "posts" and self.require_permalink_for_posts:
            if "/posts/" not in (url or ""):
                return False, "posts:permalink_required"
        if result.decision == "ACCEPT":
            return (True, "accept") if self.allow_accept else (False, "accept_disabled")
        if result.decision == "REVIEW":
            return (True, "review_publish") if self.allow_review_publish else (False, "review_hold")
        return False, "reject"
