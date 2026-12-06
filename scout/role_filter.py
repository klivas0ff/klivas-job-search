"""Active role switch for scout/ and shared title matching.

Reads role_id from data/scout/settings.json (via role_pack) and role JSON from
data/roles/<id>.json. QA packs keep historical is_software_tester behaviour;
PM packs use title_keep / title_drop regex (same strings as ats_search/roles).
"""
from __future__ import annotations

import re
from functools import lru_cache

from scout.role_pack import load_pack, load_settings


PM_IDS = {"pm", "pm_product", "pm_project"}


def role_id() -> str:
    try:
        return (load_settings().get("role_id") or "qa").strip().lower() or "qa"
    except Exception:
        return "qa"


def is_qa_mode(rid: str | None = None) -> bool:
    rid = (rid or role_id()).lower()
    if rid in PM_IDS:
        return False
    pack = load_pack(rid)
    if pack.get("is_qa") is False:
        return False
    return rid == "qa" or rid.startswith("qa") or rid in {"aqa", "sdet"}


@lru_cache(maxsize=16)
def _compiled(rid: str):
    pack = load_pack(rid)
    keep = pack.get("title_keep") or ""
    drop = pack.get("title_drop") or ""
    bits = pack.get("slug_bits") or ""
    keep_re = re.compile(keep, re.I) if keep else None
    drop_re = re.compile(drop, re.I) if drop else None
    bits_re = re.compile(bits, re.I) if bits else None
    phrases = [p.lower() for p in (pack.get("include_phrases") or []) if p]
    tokens = [re.compile(rf"(?<![A-Za-z]){re.escape(t)}(?![A-Za-z])", re.I) for t in (pack.get("include_tokens") or [])]
    exclude = [p.lower() for p in (pack.get("exclude_phrases") or []) if p]
    stubs = [p.lower() for p in (pack.get("stubs") or []) if p]
    return {
        "pack": pack,
        "keep_re": keep_re,
        "drop_re": drop_re,
        "bits_re": bits_re,
        "phrases": phrases,
        "tokens": tokens,
        "exclude": exclude,
        "stubs": stubs,
    }


def clear_cache():
    _compiled.cache_clear()


def is_role_title(title: str, rid: str | None = None) -> bool:
    rid = (rid or role_id()).lower()
    text = " ".join((title or "").split())
    if not text:
        return False
    if is_qa_mode(rid):
        from scout.v2_match import _qa_title_match

        return _qa_title_match(text)
    cfg = _compiled(rid)
    low = text.lower()
    if any(s in low for s in cfg["stubs"]):
        return False
    if cfg["drop_re"] and cfg["drop_re"].search(text):
        return False
    if any(p in low for p in cfg["exclude"]):
        return False
    if cfg["keep_re"] and cfg["keep_re"].search(text):
        return True
    if any(p in low for p in cfg["phrases"]):
        return True
    return any(t.search(text) for t in cfg["tokens"])


def url_role_bits(rid: str | None = None) -> tuple[str, ...]:
    rid = (rid or role_id()).lower()
    if is_qa_mode(rid):
        return ("qa", "qae", "tester", "testers", "quality-assurance", "quality_assurance")
    cfg = _compiled(rid)
    pack = cfg["pack"]
    extras = []
    for phrase in (pack.get("include_phrases") or [])[:12]:
        extras.append(phrase.lower().replace(" ", "-"))
        extras.append(phrase.lower().replace(" ", "_"))
    base = (
        "product-manager",
        "product_manager",
        "product-owner",
        "project-manager",
        "program-manager",
        "delivery-manager",
        "scrum-master",
        "head-of-product",
    )
    return tuple(dict.fromkeys([*base, *extras]))


def query_catalog(rid: str | None = None) -> tuple[tuple[str, str, str], ...]:
    rid = (rid or role_id()).lower()
    if is_qa_mode(rid):
        from scout.pipeline.queries import QUERY_CATALOG_QA

        return QUERY_CATALOG_QA
    pack = _compiled(rid)["pack"]
    seeds = list(pack.get("search_queries") or pack.get("keywords_seed") or [])
    cleaned = []
    for raw in seeds:
        text = str(raw).strip().strip('"')
        if text and text not in cleaned:
            cleaned.append(text)
    if not cleaned:
        cleaned = ["Product Manager", "Project Manager", "Product Owner"]
    rows = []
    for i, text in enumerate(cleaned, start=1):
        kind = "required" if i <= 5 else "extension"
        rows.append((f"Q{i:02d}", text, kind))
    return tuple(rows)


def linkedin_words(rid: str | None = None) -> tuple[str, ...]:
    catalog = query_catalog(rid)
    required = tuple(text for _, text, kind in catalog if kind == "required")
    extension = tuple(text for _, text, kind in catalog if kind == "extension")
    if is_qa_mode(rid):
        return required + tuple(w for w in extension if w in ("Manual QA", "Game Tester"))
    return required + extension[:4]


def post_queries(rid: str | None = None) -> tuple[str, ...]:
    rid = (rid or role_id()).lower()
    if is_qa_mode(rid):
        from scout.post_queries import QUERIES_QA

        return tuple(QUERIES_QA)
    return (
        '"hiring" "product manager"',
        '"hiring" "project manager"',
        '"hiring" "product owner"',
        '"we\'re hiring" "product manager"',
        '"we\'re hiring" "project manager"',
        '"we are looking for" "product manager"',
        '"we are looking for" "project manager"',
        '"looking for" "senior product manager"',
        '"looking for" "senior project manager"',
        '"open role" "product manager"',
        '"open position" "project manager"',
        '"join our team" "product owner"',
        '"ищем" "продакт"',
        '"ищем" "проджект"',
        '"открыта вакансия" "Product Manager"',
        '"открыта вакансия" "Project Manager"',
        '"шукаємо" "Product Manager"',
        '"шукаємо" "Project Manager"',
        '"до команди" "Product Owner"',
        '"мы в поиске" "продакт менеджер"',
        '"мы в поиске" "проджект менеджер"',
    )


def job_kind_label(rid: str | None = None) -> str:
    return "qa" if is_qa_mode(rid) else "pm"
