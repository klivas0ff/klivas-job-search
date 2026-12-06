"""Data contracts for claude-scout (architecture.md §4, §8)."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any, Literal

DecisionKind = Literal["accepted", "rejected", "uncertain"]
StopReason = Literal["exhausted", "repeated", "cap_reached", "rate_limited", "blocked", "login_required", "error", "running"]


@dataclass
class SearchTask:
    run_id: str
    channel: str
    place: str = ""
    query: str = ""
    workplace_filter: str = ""
    reported_total: int | None = None
    pages_visited: int = 0
    cards_seen: int = 0
    unique_ids: int = 0
    stop_reason: StopReason = "running"
    error: str = ""

    @property
    def complete(self) -> bool:
        return self.stop_reason in ("exhausted", "repeated")


@dataclass
class RawCandidate:
    run_id: str
    source: str
    source_job_id: str
    url: str
    title: str = ""
    company: str = ""
    location: str = ""
    kind: Literal["job", "post"] = "job"
    meta: dict[str, Any] = field(default_factory=dict)


@dataclass
class Document:
    url: str
    title: str
    company: str = ""
    location: str = ""
    text: str = ""
    kind: Literal["job", "post"] = "job"
    source: str = ""
    structured: dict[str, Any] = field(default_factory=dict)
    http_status: int | None = 200


@dataclass
class Evidence:
    code: str
    quote: str


@dataclass
class Decision:
    decision: DecisionKind
    reason_codes: list[str]
    evidence: list[Evidence]
    workplace: str = "unknown"
    country: str = ""
    policy_version: str = ""

    @property
    def code(self) -> str:
        return self.reason_codes[0] if self.reason_codes else ""

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)
