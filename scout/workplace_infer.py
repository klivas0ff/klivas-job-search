from __future__ import annotations

import re

from scout.v2_places import country_in


_REMOTE = re.compile(
    r"\bremote\b|work from home|\bwfh\b|telecommut|удал[её]н|віддален|anywhere|fully remote",
    re.I,
)
_HYBRID = re.compile(r"\bhybrid\b|гибрид|гібрид", re.I)
_ONSITE = re.compile(
    r"\bon-?site\b|\bonsite\b|in[- ]office|office[- ]based|в офисе|офіс|на місці|на месте",
    re.I,
)
_REMOTE_PLACE = re.compile(
    r"\bremote\b|anywhere|worldwide|emea|europe\b|eu\b|e\.u\.|work from home|\bwfh\b",
    re.I,
)


def infer(*parts: str) -> str:
    text = " ".join(part for part in parts if part)
    if _REMOTE.search(text):
        return "remote"
    if _HYBRID.search(text):
        return "hybrid"
    if _ONSITE.search(text):
        return "onsite"
    location = ""
    for part in reversed(parts):
        if part and part.strip():
            location = part.strip()
            break
    if _placed_onsite(location, text):
        return "onsite"
    return "unknown"


_CITY = re.compile(
    r"\b(abu\s*dhabi|dubai|budapest|warsaw|warszawa|wroc[lł]aw|limassol|kyiv|kiev|"
    r"lisbon|lisboa|berlin|munich|prague|amsterdam|vienna|madrid|barcelona|paris|"
    r"london|dublin|bucharest|sofia|athens|helsinki|stockholm|oslo|copenhagen|"
    r"krakow|kraków|gdansk|gdańsk|poznan|poznań|bratislava|zagreb|belgrade|"
    r"tbilisi|yerevan|nicosia|valletta|luxembourg|zurich|geneva|milan|rome|"
    r"hamburg|cologne|frankfurt|stuttgart|tallinn|riga|vilnius)\b",
    re.I,
)


def _country_only(place: str) -> bool:
    text = (place or "").strip()
    if not text or "," in text or "/" in text or "·" in text:
        return False
    if _CITY.search(text):
        return False
    name = country_in(text)
    if not name:
        return False
    compact = re.sub(r"[^a-z]", "", text.lower())
    aliases = {
        re.sub(r"[^a-z]", "", name.lower()),
        "uae",
        "uk",
        "usa",
        "us",
        "emirates",
    }
    return compact in aliases or compact == re.sub(r"[^a-z]", "", name.lower())


def _placed_onsite(location: str, blob: str) -> bool:
    place = (location or "").strip()
    hay = f"{place} {blob or ''}"
    if _REMOTE_PLACE.search(place):
        return False
    if re.search(r"\bin\s+(abu\s*dhabi|dubai|budapest|warsaw|wroc[lł]aw|limassol|kyiv|kiev)\b", hay, re.I):
        return True
    if not place or len(place) < 3:
        return bool(_CITY.search(blob or ""))
    if _country_only(place):
        return False
    if _CITY.search(place):
        return True
    if "," in place or "/" in place or "·" in place:
        return True
    return False


def fill_row(row: dict) -> dict:
    item = dict(row)
    current = (item.get("workplace") or "").strip().lower()
    if current in {"remote", "hybrid", "onsite"}:
        return item
    mode = infer(
        item.get("title") or "",
        item.get("text") or "",
        item.get("company") or "",
        item.get("author") or "",
        item.get("geo") or "",
        item.get("location") or "",
    )
    if mode != "unknown":
        item["workplace"] = mode
    elif not current:
        item["workplace"] = "unknown"
    return item
