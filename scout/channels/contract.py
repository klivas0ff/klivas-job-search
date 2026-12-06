from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any


@dataclass
class ChannelContext:
    home: Path
    role: Any = None
    client: Any = None
    budget: dict = field(default_factory=dict)
    frozen_known: set = field(default_factory=set)


@dataclass
class ChannelResult:
    jobs: list = field(default_factory=list)
    unknown: list = field(default_factory=list)
    dropped: list = field(default_factory=list)
    report: list = field(default_factory=list)
    meta: dict = field(default_factory=dict)

    def urls(self) -> set[str]:
        from scout.jobs_fresh import url_key

        out = set()
        for row in self.jobs + self.unknown:
            key = url_key(row.get("url")) or f"{row.get('title')}|{row.get('company')}"
            if key:
                out.add(key)
        return out
