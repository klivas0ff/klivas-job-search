from __future__ import annotations

import json
import re
import time
from pathlib import Path

from scout.job_identity import company_key, load_applications, same_company

ROOT = Path(__file__).resolve().parents[1]
PATH = ROOT / "data" / "scout" / "company-suppress.json"
BLOCKLIST = ROOT / "data" / "scout" / "company-blocklist.json"

_BOARD_FIRMS = {
    "xing",
    "xingtesters",
    "remoterocketship",
    "emploive",
    "reed",
    "indeed",
    "linkedin",
    "djinni",
    "dou",
    "remotive",
    "remotiveqa",
    "remoteok",
    "euremotejobs",
    "jobsqa",
    "landingjobs",
    "sponsorapply",
    "remoteyeah",
}


def _empty():
    return {"version": 1, "companies": {}}


def _blocklist_rows():
    if not BLOCKLIST.exists():
        return {}
    try:
        # A previous interrupted write left a valid JSON object followed by a
        # truncated, non-UTF-8 tail. Preserve the complete object instead of
        # making every Scout append fail; malformed/missing files remain empty.
        text = BLOCKLIST.read_bytes().decode("utf-8", errors="ignore")
        try:
            payload = json.loads(text)
        except json.JSONDecodeError:
            payload, _ = json.JSONDecoder().raw_decode(text.lstrip())
    except (OSError, json.JSONDecodeError, ValueError):
        return {}
    rows = payload.get("companies") if isinstance(payload, dict) else {}
    return rows if isinstance(rows, dict) else {}


def _persist_blocklist_company(key: str, row: dict):
    if not key or is_board_firm(key):
        return
    payload = {"version": 1, "companies": {}}
    if BLOCKLIST.exists():
        try:
            payload = json.loads(BLOCKLIST.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            payload = {"version": 1, "companies": {}}
    payload.setdefault("version", 1)
    payload.setdefault("companies", {})
    current = payload["companies"].get(key) or {}
    current.update({k: v for k, v in row.items() if v not in ("", None)})
    current.setdefault("name", row.get("name") or key)
    current.setdefault("reason", row.get("reason") or "dismissed")
    payload["companies"][key] = current
    BLOCKLIST.parent.mkdir(parents=True, exist_ok=True)
    BLOCKLIST.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def apply_blocklist(payload=None, persist=True):
    data = payload if payload is not None else _empty()
    data.setdefault("companies", {})
    changed = False
    now = time.time()
    for raw_key, row in _blocklist_rows().items():
        if not isinstance(row, dict):
            continue
        name = (row.get("name") or raw_key or "").strip()
        key = company_key(name) or company_key(raw_key) or raw_key
        if not key or is_board_firm(key):
            continue
        if key in data["companies"]:
            continue
        data["companies"][key] = {
            "name": name or key,
            "reason": row.get("reason") or "dismissed",
            "note": row.get("note") or "blocklist",
            "created_at": now,
            "updated_at": now,
        }
        changed = True
    if changed and persist:
        save(data)
    return data, changed


def load():
    if not PATH.exists():
        payload = _empty()
    else:
        try:
            payload = json.loads(PATH.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            payload = _empty()
    if not isinstance(payload, dict):
        payload = _empty()
    payload.setdefault("version", 1)
    payload.setdefault("companies", {})
    if not isinstance(payload["companies"], dict):
        payload["companies"] = {}
    payload, _ = apply_blocklist(payload, persist=True)
    return payload


def save(payload):
    PATH.parent.mkdir(parents=True, exist_ok=True)
    PATH.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return payload


def is_board_firm(name_or_key: str) -> bool:
    key = company_key(name_or_key) if name_or_key else ""
    return key in _BOARD_FIRMS or key.startswith("xing")


def add_company(name: str, reason: str = "dismissed", note: str = ""):
    key = company_key(name)
    if not key or is_board_firm(key):
        return load()
    payload = load()
    row = payload["companies"].get(key) or {}
    row.update(
        {
            "name": name.strip() or row.get("name") or name,
            "reason": reason or row.get("reason") or "dismissed",
            "note": note or row.get("note") or "",
            "updated_at": time.time(),
        }
    )
    if "created_at" not in row:
        row["created_at"] = row["updated_at"]
    payload["companies"][key] = row
    _persist_blocklist_company(key, row)
    return save(payload)


def remove_company(name: str):
    key = company_key(name)
    payload = load()
    if key in payload["companies"]:
        payload["companies"].pop(key, None)
        save(payload)
    return payload


def suppressed_keys(payload=None):
    data = payload or load()
    return set(data.get("companies") or {})


def is_suppressed(company: str, payload=None) -> bool:
    key = company_key(company)
    if not key or is_board_firm(key):
        return False
    keys = set(suppressed_keys(payload))
    for raw_key, row in _blocklist_rows().items():
        if not isinstance(row, dict):
            name = str(raw_key)
        else:
            name = (row.get("name") or raw_key or "").strip()
        block_key = company_key(name) or company_key(raw_key) or str(raw_key)
        if block_key and not is_board_firm(block_key):
            keys.add(block_key)
    if key in keys:
        return True
    for saved in keys:
        if same_company(key, saved):
            return True
    return False


def normalize_keys(payload=None):
    data = payload if payload is not None else load()
    companies = data.get("companies") or {}
    rebuilt = {}
    changed = False
    for old_key, row in companies.items():
        if not isinstance(row, dict):
            changed = True
            continue
        name = (row.get("name") or old_key or "").strip()
        key = company_key(name) or company_key(old_key)
        if not key or is_board_firm(key):
            if old_key in companies:
                changed = True
            continue
        current = rebuilt.get(key) or {}
        merged = dict(current)
        merged.update({k: v for k, v in row.items() if v not in ("", None)})
        clean_name = re.sub(
            r"\s*,\s*(remote|hybrid|onsite|on-site).*$",
            "",
            name,
            flags=re.I,
        ).strip() or name
        if company_key(clean_name) == key:
            merged["name"] = clean_name
        elif not merged.get("name"):
            merged["name"] = name
        if key != old_key or merged != row:
            changed = True
        rebuilt[key] = merged
    if changed or len(rebuilt) != len(companies):
        data["companies"] = rebuilt
        save(data)
    return data


def _clean_company_name(name: str) -> str:
    text = (name or "").strip()
    text = re.sub(
        r"\s*,\s*(remote|hybrid|onsite|on-site).*$",
        "",
        text,
        flags=re.I,
    ).strip()
    return text or (name or "").strip()


def _profile_employers():
    path = ROOT / "profile" / "profile.json"
    if not path.exists():
        return []
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return []
    rows = []
    for job in payload.get("experience") or payload.get("jobs") or []:
        if not isinstance(job, dict):
            continue
        name = (job.get("company") or "").strip()
        if name:
            rows.append(name)
    return rows


def seed_from_applications():
    payload = normalize_keys()
    payload, block_changed = apply_blocklist(payload, persist=False)
    changed = block_changed
    now = time.time()
    for app in load_applications(include_file=True):
        name = _clean_company_name(app.get("company") or "")
        key = company_key(name)
        if not key or is_board_firm(key):
            continue
        row = payload["companies"].get(key)
        if row:
            if company_key(row.get("name") or "") != key or ", remote" in (row.get("name") or "").lower():
                row["name"] = name
                row["updated_at"] = now
                payload["companies"][key] = row
                changed = True
            continue
        payload["companies"][key] = {
            "name": name,
            "reason": "applied",
            "note": app.get("note") or "from applications/threads",
            "created_at": now,
            "updated_at": now,
        }
        changed = True
    for name in _profile_employers():
        clean = _clean_company_name(name)
        key = company_key(clean)
        if not key or is_board_firm(key):
            continue
        if key in payload["companies"]:
            continue
        payload["companies"][key] = {
            "name": clean,
            "reason": "employer",
            "note": "from profile experience",
            "created_at": now,
            "updated_at": now,
        }
        changed = True
    if changed:
        save(payload)
    return payload


def merge_keys(keys, reason="dismissed"):
    payload = load()
    now = time.time()
    for raw in keys or []:
        key = company_key(raw)
        if not key or is_board_firm(key):
            continue
        row = payload["companies"].get(key) or {
            "name": str(raw),
            "reason": reason,
            "created_at": now,
        }
        row["reason"] = reason or row.get("reason") or "dismissed"
        row["updated_at"] = now
        if not row.get("name"):
            row["name"] = str(raw)
        payload["companies"][key] = row
        _persist_blocklist_company(key, row)
    return save(payload)
