"""Load active role pack (QA / PM / …) for scout filters."""
from __future__ import annotations

import json
from pathlib import Path

from core.home import data_root, is_sandbox, live_roles_allowed

ROOT = data_root()
ROLES_DIR = ROOT / "data" / "roles"
SETTINGS = ROOT / "data" / "scout" / "settings.json"
LEGACY_QA = ROOT / "data" / "scout" / "qa_role.json"
CODE_ROLES = Path(__file__).resolve().parents[1] / "data" / "roles"

LEVELS = ("junior", "mid", "senior", "lead", "head")
DEFAULT_LEVELS = ["senior", "lead"]


def _read_json(path):
    try:
        return json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}


def _normalize_levels(value, fallback=None):
    raw = value
    if raw is None and fallback is not None:
        raw = fallback
    if isinstance(raw, str):
        raw = [raw]
    out = []
    for item in raw or []:
        key = str(item or "").strip().lower()
        if key == "middle":
            key = "mid"
        if key in LEVELS and key not in out:
            out.append(key)
    return out or list(DEFAULT_LEVELS)


def load_settings():
    data = _read_json(SETTINGS) if SETTINGS.exists() else {}
    levels = _normalize_levels(data.get("levels"), data.get("level") or "senior")
    return {
        "role_id": data.get("role_id") or "qa",
        "interval_sec": int(data.get("interval_sec") or 6 * 60 * 60),
        "remote": data.get("remote", True),
        "hybrid": data.get("hybrid", True),
        "onsite": data.get("onsite", False),
        "countries": data.get("countries") or [],
        "level": levels[0],
        "levels": levels,
        "role_query": str(data.get("role_query") or "").strip(),
        "ui_lang": data.get("ui_lang") or "ru",
    }


def save_settings(patch):
    current = load_settings()
    if not isinstance(patch, dict):
        patch = {}
    for key in ("role_id", "interval_sec", "remote", "hybrid", "onsite", "countries", "ui_lang", "role_query"):
        if key in patch:
            current[key] = patch[key]
    if "levels" in patch:
        current["levels"] = _normalize_levels(patch.get("levels"))
        current["level"] = current["levels"][0]
    elif "level" in patch:
        current["levels"] = _normalize_levels(patch.get("level"))
        current["level"] = current["levels"][0]
    role = str(current.get("role_id") or "qa").strip() or "qa"
    allowed = live_roles_allowed()
    if allowed and role not in allowed and role not in {p["role_id"] for p in list_packs() if p["role_id"] in allowed}:
        if not is_sandbox():
            role = "qa" if role not in allowed else role
            if role not in allowed:
                role = "qa"
    current["role_id"] = role
    current["interval_sec"] = max(3600, int(current.get("interval_sec") or 21600))
    current["role_query"] = str(current.get("role_query") or "").strip()[:120]
    SETTINGS.parent.mkdir(parents=True, exist_ok=True)
    to_save = {
        "role_id": current["role_id"],
        "interval_sec": current["interval_sec"],
        "remote": current["remote"],
        "hybrid": current["hybrid"],
        "onsite": current["onsite"],
        "countries": current["countries"],
        "level": current["level"],
        "levels": current["levels"],
        "role_query": current["role_query"],
        "ui_lang": current["ui_lang"],
    }
    SETTINGS.write_text(json.dumps(to_save, ensure_ascii=False, indent=2), encoding="utf-8")
    return load_settings()


def _pack_paths():
    seen = set()
    rows = []
    for base in (ROLES_DIR, CODE_ROLES):
        if not base.exists():
            continue
        for path in sorted(base.glob("*.json")):
            if path.name.startswith("_") or path.name in {"catalog.json"}:
                continue
            if path.stem in {"catalog"}:
                continue
            if path.stem in seen:
                continue
            seen.add(path.stem)
            rows.append(path)
    return rows


def list_packs():
    rows = []
    if LEGACY_QA.exists():
        rows.append({"role_id": "qa", "display_name": "QA / Tester", "path": str(LEGACY_QA)})
    for path in _pack_paths():
        data = _read_json(path)
        role_id = data.get("role_id") or path.stem
        if role_id == "qa" and any(r["role_id"] == "qa" for r in rows):
            continue
        rows.append({
            "role_id": role_id,
            "display_name": data.get("display_name") or path.stem,
            "path": str(path),
        })
    allowed = live_roles_allowed()
    if allowed:
        rows = [r for r in rows if r["role_id"] in allowed]
    return rows


def _normalize(pack, role_id):
    pack = dict(pack or {})
    pack.setdefault("role_id", role_id)
    pack.setdefault("display_name", role_id)
    pack.setdefault("include_phrases", [])
    pack.setdefault("include_tokens", [])
    pack.setdefault("exclude_phrases", [])
    pack.setdefault("stubs", [])
    pack.setdefault("keywords_seed", list(pack.get("include_phrases") or [])[:8])
    pack.setdefault("search_queries", [])
    pack.setdefault("geo_allow", [])
    pack.setdefault("geo_deny", [])
    pack.setdefault("skill_hints", [])
    return pack


def load_pack(role_id=None):
    settings = load_settings()
    role_id = role_id or settings.get("role_id") or "qa"
    if role_id == "qa" and LEGACY_QA.exists():
        pack = _read_json(LEGACY_QA)
        pack["role_id"] = "qa"
        pack.setdefault("display_name", "QA / Tester")
        return _normalize(pack, "qa")
    for base in (ROLES_DIR, CODE_ROLES):
        path = base / f"{role_id}.json"
        if path.exists():
            return _normalize(_read_json(path), role_id)
    if LEGACY_QA.exists():
        pack = _read_json(LEGACY_QA)
        pack["role_id"] = "qa"
        pack.setdefault("display_name", "QA / Tester")
        return _normalize(pack, "qa")
    return _normalize({}, role_id or "qa")


def load_catalog():
    for base in (ROLES_DIR, CODE_ROLES):
        path = base / "catalog.json"
        if path.exists():
            data = _read_json(path)
            roles = data.get("roles") if isinstance(data, dict) else data
            return roles if isinstance(roles, list) else []
    return []
