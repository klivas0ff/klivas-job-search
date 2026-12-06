from __future__ import annotations

QUERY_CATALOG_QA = (
    ("Q01", "Senior QA", "required"),
    ("Q02", "QA Engineer", "required"),
    ("Q03", "Quality Assurance", "required"),
    ("Q04", "Senior Quality Assurance", "required"),
    ("Q05", "Tester", "required"),
    ("Q06", "Senior QA Engineer", "extension"),
    ("Q07", "Manual QA", "extension"),
    ("Q08", "Software Tester", "extension"),
    ("Q09", "Game Tester", "extension"),
    ("Q10", "Tester oprogramowania", "pl_pilot"),
)


def active_catalog():
    from scout.role_filter import query_catalog

    return query_catalog()


QUERY_CATALOG = QUERY_CATALOG_QA


def _catalog():
    try:
        return active_catalog()
    except Exception:
        return QUERY_CATALOG_QA


BASE_LI_WORDS = tuple(text for qid, text, kind in QUERY_CATALOG_QA if kind == "required")
EXTENSION_LI_WORDS = tuple(text for qid, text, kind in QUERY_CATALOG_QA if kind == "extension")


def query_text(query_id: str) -> str:
    for qid, text, _ in _catalog():
        if qid == query_id:
            return text
    raise KeyError(query_id)


def query_id_for_text(text: str) -> str | None:
    needle = (text or "").strip().lower()
    for qid, value, _ in _catalog():
        if value.lower() == needle:
            return qid
    return None
