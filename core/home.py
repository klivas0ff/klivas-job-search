"""Project data root. JOB_SEARCH_HOME isolates sandbox hosts from live QA data."""
from __future__ import annotations

import os
from pathlib import Path

_CODE_ROOT = Path(__file__).resolve().parents[1]


def code_root() -> Path:
    return _CODE_ROOT


def data_root() -> Path:
    override = (os.environ.get("JOB_SEARCH_HOME") or "").strip()
    if override:
        return Path(override).expanduser().resolve()
    return _CODE_ROOT


def is_sandbox() -> bool:
    return bool((os.environ.get("JOB_SEARCH_HOME") or "").strip()) or os.environ.get("JOB_SEARCH_SANDBOX") == "1"


def live_roles_allowed() -> set[str]:
    if is_sandbox():
        return set()
    return {"qa", "qa_automation", "delivery_program"}
