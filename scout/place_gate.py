"""Единый гейт места работы: onsite/hybrid только PL; remote только с явным маркером."""

from __future__ import annotations

import re

from scout.v2_places import country_in
from scout.workplace_infer import infer


_PL = re.compile(
    r"\b(poland|польш|polska|warsaw|warszawa|варшав|"
    r"krak[oó]w|краков|wroc[lł]aw|вроцлав|gda[nń]sk|гданьск|"
    r"pozna[nń]|познан|[łl][oó]d[zź]|лодзь|katowice|катовец|"
    r"lublin|люблин|bialystok|białystok)\b",
    re.I,
)
_REMOTE = re.compile(
    r"\bremote\b|work from home|\bwfh\b|telecommut|fully remote|"
    r"удал[её]н|віддален|remote-first|100%\s*remote",
    re.I,
)
_HYBRID = re.compile(r"\bhybrid\b|гибрид|гібрид", re.I)
_ONSITE = re.compile(
    r"\bon-?site\b|\bonsite\b|in[- ]office|office[- ]based|в офисе|офіс",
    re.I,
)
_BAD_GEO = re.compile(
    r"\b(india|pakistan|bangladesh|vietnam|philippines|indonesia|nigeria|"
    r"kenya|egypt|brazil|mexico|latam|latin america|united states|\busa\b|"
    r"\bus\b|canada|australia|singapore|malaysia|thailand|japan|korea|"
    r"china|taiwan|hong kong)\b",
    re.I,
)


def poland_blob(*parts: str) -> bool:
    text = " ".join(p for p in parts if p)
    if _PL.search(text):
        return True
    return country_in(text) == "Poland"


def remote_marker(*parts: str) -> bool:
    return bool(_REMOTE.search(" ".join(p for p in parts if p)))


def decide(title="", location="", geo="", blurb="", workplace="", url="") -> tuple[bool, str, str]:
    """
    Returns (keep, reason_if_drop, normalized_workplace).
    """
    blob = " ".join(p for p in (title, location, geo, blurb) if p)
    mode = (workplace or "").strip().lower()
    if mode not in {"remote", "hybrid", "onsite", "unknown"}:
        mode = infer(title, location, geo, blurb)
    if mode == "unknown":
        if remote_marker(blob):
            mode = "remote"
        elif _HYBRID.search(blob):
            mode = "hybrid"
        elif _ONSITE.search(blob) or (location and country_in(location) and country_in(location) != "Poland" and not remote_marker(blob)):
            mode = "onsite"

    if mode == "remote":
        if not remote_marker(blob):
            return False, "remote-unverified", mode
        if _BAD_GEO.search(blob) and _ONSITE.search(blob) and not poland_blob(blob):
            return False, "remote-but-onsite-bad-geo", mode
        return True, "", mode

    if mode == "hybrid":
        if poland_blob(blob):
            return True, "", mode
        if remote_marker(blob) and not _BAD_GEO.search(f"{location} {geo}"):
            return True, "", "remote"
        return False, "hybrid-outside-pl", mode

    if mode == "onsite":
        if poland_blob(blob):
            return True, "", mode
        return False, "onsite-outside-pl", mode

    if poland_blob(blob):
        return True, "", mode or "unknown"
    if remote_marker(blob):
        return True, "", "remote"
    if location and country_in(location) and country_in(location) != "Poland":
        return False, "unknown-foreign-location", mode or "unknown"
    return True, "", mode or "unknown"


def verify_remote_html(html: str) -> bool:
    text = html or ""
    if not text:
        return False
    if remote_marker(text):
        if re.search(r"workplaceTypes?\s*[:=]\s*[\"']?Remote", text, re.I):
            return True
        if re.search(r"\bRemote\b", text) and not re.search(
            r"not\s+remote|no\s+remote|onsite\s+only|office\s+only", text, re.I
        ):
            return True
    return False
