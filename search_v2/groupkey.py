import re

PLACES = re.compile(
    r"\b(poland|polska|warsaw|warszawa|krakow|kraków|cracow|sweden|stockholm|spain|malaga|málaga|germany|berlin|france|paris|netherlands|amsterdam)\b",
    re.I,
)
POLAND = re.compile(r"\b(poland|polska|warsaw|warszawa|krakow|kraków|cracow)\b", re.I)


def role_key(company: str, title: str) -> str:
    cleaned = title or ""
    match = re.search(r"([\s\-–,(]+)([A-Za-zÀ-ž .']+)$", cleaned)
    if match and PLACES.search(match.group(2)) and not re.search(r"[()]", match.group(2)):
        cleaned = cleaned[: match.start()]
    return f"{(company or '').strip().lower()}|{cleaned.strip().lower()}"


def prefer_poland(rows: list[dict]) -> list[dict]:
    grouped: dict[str, list[dict]] = {}
    for row in rows:
        grouped.setdefault(role_key(row.get("company", ""), row.get("title", "")), []).append(row)
    visible = []
    for group in grouped.values():
        if any(POLAND.search(f"{item.get('title','')} {item.get('location') or item.get('raw_location') or ''}") for item in group):
            visible.extend(item for item in group if POLAND.search(f"{item.get('title','')} {item.get('location') or item.get('raw_location') or ''}"))
        else:
            visible.extend(group)
    return visible
