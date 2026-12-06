"""Which role the search looks for. One switch, one JSON file per role.

    SCOUT_ROLE=qa            (default) the original QA/tester rules, nothing changes
    SCOUT_ROLE=pm            roles/pm.json: product and project managers together
    SCOUT_ROLE=pm_product    roles/pm_product.json
    SCOUT_ROLE=<your_role>   copy roles/_template.json to roles/<your_role>.json and fill it in

A non-QA role replaces the title keep/drop lists, the words that mean "senior" (in QA titles "manager" counts as senior,
for a manager role it must not),  the search words of the aggregators, the Workday search words
and the sitemap address words, and switches off the QA-only rules (automation, "not software QA").
Level, geography, language and workplace rules stay the same for every role.
"""
from __future__ import annotations

import json
import os
import re
from dataclasses import dataclass, field
from pathlib import Path

ROLES_DIR = Path(__file__).resolve().parents[2] / "roles"


@dataclass
class Role:
    id: str
    name: str
    is_qa: bool
    title_keep: re.Pattern | None = None
    title_drop: re.Pattern | None = None
    slug_bits: re.Pattern | None = None
    queries: dict = field(default_factory=dict)
    senior_plus: re.Pattern | None = None   # title words that mean senior level for this role
    reject_junior: bool = True
    reject_middle: bool = True

    def query(self, key: str, default):
        """Search words for one channel; the QA role keeps the built-in defaults."""
        if self.is_qa:
            return default
        value = self.queries.get(key, default)
        return tuple(value) if isinstance(default, tuple) else value


def _rx(text: str | None) -> re.Pattern | None:
    return re.compile(text, re.I) if text else None


def load(role_id: str) -> Role:
    role_id = (role_id or "qa").strip().lower()
    if role_id == "qa":
        return Role("qa", "QA", True)
    path = ROLES_DIR / f"{role_id}.json"
    if not path.is_file():
        known = sorted(p.stem for p in ROLES_DIR.glob("*.json") if not p.stem.startswith("_"))
        raise SystemExit(f"unknown SCOUT_ROLE={role_id!r}; available: qa, {', '.join(known)}")
    data = json.loads(path.read_text(encoding="utf-8"))
    if not data.get("title_keep"):
        raise SystemExit(f"{path.name}: title_keep is required")
    return Role(role_id, data.get("display_name", role_id), bool(data.get("is_qa", False)), _rx(data["title_keep"]),
                _rx(data.get("title_drop")) or re.compile(r"(?!x)x"), _rx(data.get("slug_bits")), data.get("queries") or {},
                _rx(data.get("senior_plus")), bool(data.get("reject_junior", True)), bool(data.get("reject_middle", True)))


ACTIVE = load(os.environ.get("SCOUT_ROLE", "qa"))
