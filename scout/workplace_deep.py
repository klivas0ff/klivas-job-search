"""Deep workplace decision from full job text + structured hints.

Not a fixed phrase blacklist: scores competing evidence families across the
whole description, then picks remote / hybrid / onsite / unclear.
"""

from __future__ import annotations

import re
from dataclasses import dataclass


@dataclass
class DeepVerdict:
    workplace: str
    keep: bool
    reason: str
    confidence: float
    europe_fit: bool
    poland_fit: bool
    evidence: list[str]


_STRIP = re.compile(r"<script[\s\S]*?</script>|<style[\s\S]*?</style>|<[^>]+>", re.I)
_SPACE = re.compile(r"\s+")

# Evidence families (weighted). Presence of many weak hits beats one brittle phrase.
_REMOTE_FAM = [
    (r"\bfully\s+remote\b", 3.0),
    (r"\bremote[- ]first\b", 2.5),
    (r"\b100%\s*remote\b", 3.0),
    (r"\bwork from (?:home|anywhere)\b", 2.5),
    (r"\bwfh\b", 2.0),
    (r"\btelecommut", 2.0),
    (r"\bremote\b(?!\s+interview)", 1.2),
    (r"удал[её]нн", 2.0),
    (r"віддален", 2.0),
    (r"jobLocationType[\"']?\s*[:=]\s*[\"']?TELECOMMUTE", 3.5),
    (r"workplaceTypes?[\"']?\s*[:=]\s*[\"']?Remote", 3.5),
]
_OFFICE_FAM = [
    (r"\bon-?site\s+only\b", 3.5),
    (r"\bmust\s+be\s+(?:based|located)\s+in\b", 2.8),
    (r"\b\d+\s+days?\s+(?:per|a)\s+week\s+(?:in|at)\s+(?:the\s+)?office\b", 3.2),
    (r"\boffice[- ]based\b", 2.5),
    (r"\bin[- ]office\b", 2.2),
    (r"\brelo(?:cation|cate)\s+(?:required|to)\b", 2.8),
    (r"\bcommute\s+to\s+(?:our|the)\s+office\b", 2.5),
    (r"в офисе\s+\d", 2.8),
    (r"офіс\s+\d", 2.8),
]
_HYBRID_FAM = [
    (r"\bhybrid\b", 2.5),
    (r"гибрид", 2.5),
    (r"гібрид", 2.5),
    (r"\bflexible\s+office\b", 1.5),
    (r"\boccasional\s+(?:office|onsite)\b", 2.0),
    (r"\bonce\s+a\s+month\b.{0,40}\boffice\b", 2.2),
]
_EU_FAM = [
    (r"\bemea\b", 2.0),
    (r"\beurope(?:an)?\s+(?:only|timezone|time\s*zone|based|remote)\b", 2.5),
    (r"\beu[- ]based\b", 2.0),
    (r"\bCET\b|\bCEST\b|\bUTC\+1\b|\bUTC\+2\b", 2.2),
    (r"\bwarsaw\b|\bwarszawa\b|\bpoland\b|\bpolska\b", 2.0),
    (r"\bwithin\s+(?:the\s+)?eu\b", 1.8),
    (r"\beu\s+work\s+authorization\b", 1.5),
]
_BAD_LOCK = [
    (r"\bon-?site\b.{0,30}\b(united states|usa|india|pakistan|japan|singapore|philippines)\b", 4.0),
    (r"\b(united states|usa|india|pakistan|japan).{0,30}\bon-?site\b", 4.0),
    (r"\bmust\s+reside\s+in\s+(?:the\s+)?(us|usa|united states|india|japan)\b", 4.0),
]
_PL = re.compile(
    r"\b(poland|польш|polska|warsaw|warszawa|варшав|krak[oó]w|wroc[lł]aw|"
    r"gda[nń]sk|pozna[nń]|[łl][oó]d[zź]|katowice)\b",
    re.I,
)
_FOREIGN_LOC = re.compile(
    r"\b(united states|\busa\b|\bus-?\b|canada|toronto|vancouver|california|texas|"
    r"new york|fort mill|shakopee|bangalore|bengaluru|india|indonesia|pakistan|"
    r"philippines|japan|singapore|australia|brazil|mexico|nigeria|egypt)\b",
    re.I,
)
_EU_COUNTRY = re.compile(
    r"\b(poland|germany|france|spain|portugal|italy|netherlands|belgium|austria|"
    r"switzerland|sweden|norway|denmark|finland|ireland|united kingdom|uk|"
    r"czech|romania|bulgaria|greece|cyprus|malta|estonia|latvia|lithuania|"
    r"hungary|slovakia|slovenia|croatia|ukraine|georgia)\b",
    re.I,
)


def plain(html_or_text: str) -> str:
    text = _STRIP.sub(" ", html_or_text or "")
    return _SPACE.sub(" ", text).strip()


def _score(text: str, fam: list[tuple[str, float]]) -> tuple[float, list[str]]:
    total = 0.0
    hits = []
    for pattern, weight in fam:
        found = re.search(pattern, text, re.I | re.S)
        if found:
            total += weight
            snippet = text[max(0, found.start() - 40) : found.end() + 40]
            hits.append(_SPACE.sub(" ", snippet).strip()[:120])
    return total, hits[:4]


def decide_from_text(
    title: str = "",
    location: str = "",
    html: str = "",
    structured_workplace: str = "",
) -> DeepVerdict:
    body = plain(f"{title}\n{location}\n{html}")
    low = body.lower()
    structured = (structured_workplace or "").strip().lower()

    remote_s, remote_e = _score(body, _REMOTE_FAM)
    office_s, office_e = _score(body, _OFFICE_FAM)
    hybrid_s, hybrid_e = _score(body, _HYBRID_FAM)
    eu_s, eu_e = _score(body, _EU_FAM)
    bad_s, bad_e = _score(body, _BAD_LOCK)

    if structured in {"remote", "hybrid", "onsite"}:
        bump = 2.5
        if structured == "remote":
            remote_s += bump
            remote_e = [f"structured:{structured}"] + remote_e
        elif structured == "hybrid":
            hybrid_s += bump
            hybrid_e = [f"structured:{structured}"] + hybrid_e
        else:
            office_s += bump
            office_e = [f"structured:{structured}"] + office_e

    head = f"{location} {title}"
    poland_loc = bool(_PL.search(head))
    poland_body = bool(_PL.search(body[:2500]))
    poland = poland_loc or (poland_body and not _FOREIGN_LOC.search(location or ""))
    europe_loc = bool(_EU_COUNTRY.search(head)) or poland_loc
    foreign_loc = bool(_FOREIGN_LOC.search(location or ""))
    europe_fit = (europe_loc or (eu_s >= 2.0 and not foreign_loc) or poland) and not (
        foreign_loc and not poland_loc and eu_s < 3.5
    )

    if foreign_loc and not poland_loc and not europe_loc and eu_s < 3.5:
        if hybrid_s >= remote_s and hybrid_s >= office_s and hybrid_s >= 1.2:
            return DeepVerdict("hybrid", False, "hybrid-foreign-location", 0.8, False, False, hybrid_e)
        if remote_s >= 1.2 and eu_s < 2.0:
            return DeepVerdict("remote", False, "remote-foreign-location", 0.8, False, False, remote_e)
        if office_s >= 1.2:
            return DeepVerdict("onsite", False, "onsite-foreign-location", 0.85, False, False, office_e)

    if bad_s >= 3.5 and not poland and remote_s < office_s:
        return DeepVerdict("onsite", False, "foreign-office-lock", 0.85, europe_fit, poland, bad_e)

    scores = {"remote": remote_s, "hybrid": hybrid_s, "onsite": office_s}
    mode = max(scores, key=scores.get)
    top = scores[mode]
    second = sorted(scores.values(), reverse=True)[1]
    conf = min(0.95, 0.35 + (top - second) * 0.12 + top * 0.05)
    evidence = {"remote": remote_e, "hybrid": hybrid_e, "onsite": office_e}[mode]

    if top < 1.2:
        if poland_loc:
            return DeepVerdict("unknown", True, "unclear-poland-keep-for-review", 0.4, True, True, evidence)
        if europe_fit and remote_s >= 0.8 and not foreign_loc:
            return DeepVerdict("remote", True, "weak-remote-europe", 0.45, True, poland, remote_e)
        return DeepVerdict("unknown", False, "unclear-no-europe-signal", 0.35, europe_fit, poland, evidence)

    if mode == "remote":
        if bad_s >= 3.5 and "united states" in low and "europe" not in low and "emea" not in low and not poland:
            return DeepVerdict("remote", False, "us-remote-without-europe", conf, False, poland, bad_e + evidence)
        keep = (europe_fit or poland or eu_s >= 2.0 or "worldwide" in low) and not (
            foreign_loc and not poland_loc and eu_s < 2.5
        )
        if not keep and "remote" in low:
            keep = eu_s >= 2.0 and not foreign_loc
        # Boards like djinni/dou often stamp location="Remote" with no country.
        # Keep for manual review instead of silent drop (still reject explicit foreign locks).
        loc_only = (location or "").strip().lower()
        if (
            not keep
            and not foreign_loc
            and loc_only in {"remote", "remotely", "remote work", "worldwide", "anywhere"}
        ):
            return DeepVerdict("remote", True, "remote-unspecified-region", conf, europe_fit, poland, evidence)
        return DeepVerdict("remote", keep, "remote-scored" if keep else "remote-outside-region", conf, europe_fit, poland, evidence)

    if mode == "hybrid":
        if poland_loc or (poland and not foreign_loc):
            return DeepVerdict("hybrid", True, "hybrid-poland", conf, True, True, evidence)
        return DeepVerdict("hybrid", False, "hybrid-outside-poland", conf, europe_fit, False, evidence)

    if poland_loc or (poland and not foreign_loc):
        return DeepVerdict("onsite", True, "onsite-poland", conf, True, True, evidence)
    return DeepVerdict("onsite", False, "onsite-outside-poland", conf, europe_fit, False, evidence)


_ATS_HOSTS = (
    "greenhouse", "lever.co", "ashbyhq", "workable", "smartrecruiters",
    "teamtailor", "bamboohr", "recruitee", "personio", "join.com",
    "breezy", "softgarden", "pinpointhq", "elevato", "jobvite", "icims",
    "successfactors", "oraclecloud", "myworkdayjobs", "taleo", "applytojob",
)


def extract_apply_destinations(html: str) -> list[str]:
    links = []
    blob = html or ""
    for match in re.finditer(
        r"""href=["'](https?://[^"'\s<>]+)["']""",
        blob,
        re.I,
    ):
        raw = match.group(1)
        if "&lt;" in raw or "<" in raw or " " in raw:
            continue
        url = raw.split("?")[0].rstrip(").,;")
        low = url.lower()
        if "linkedin.com" in low or "dou.ua" in low:
            continue
        if any(host in low for host in _ATS_HOSTS):
            links.append(url)
            continue
        if re.search(r"https?://(?:www\.)?(?:jobs|careers|apply)\.", low):
            links.append(url)
    return list(dict.fromkeys(links))[:12]
