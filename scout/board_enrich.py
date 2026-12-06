"""Обогащение вакансий с агрегаторов (Remote Rocketship и похожие)."""

import re
from urllib.parse import unquote

from scout.post_screen import language_must
from scout.us_place import us_place
from scout.v2_match import _ENTRY_LEVEL, _MIDDLE_LEVEL, _SENIOR_LEVEL, _plain

_RR_HOST = re.compile(r"remoterocketship\.com", re.I)
_RR_COMPANY = re.compile(
    r"/(?:publicjobs/)?(?:[a-z]{2}/)?company/([^/]+)/jobs/",
    re.I,
)
_AT_COMPANY = re.compile(
    r"\bat\s+(.+?)\s*[-–—]\s*(?:worldwide|[A-Za-z].*remote|.+)$",
    re.I,
)
_CARD_ENTRY = re.compile(r"entry[\s-]*level|(?<![a-z])junior(?![a-z])", re.I)
_FOREIGN_BADGE = re.compile(
    r"(?:french|german|spanish|portuguese|italian|dutch|polish|arabic|"
    r"hebrew|turkish|swedish|norwegian|danish|finnish|japanese|korean|"
    r"chinese|mandarin|cantonese|deutsch|fran[cç]ais|espa[nñ]ol|"
    r"portugu[eê]s|italiano)\s+required|"
    r"required\s*:?\s*(?:french|german|spanish|portuguese|italian|dutch|polish|arabic)",
    re.I,
)


def is_rocketship(url="", source=""):
    blob = f"{url or ''} {source or ''}"
    return bool(_RR_HOST.search(blob))


def is_aggregator(url="", source=""):
    blob = f"{url or ''} {source or ''}".lower()
    return "remoterocketship" in blob or "emploive.com" in blob or "emploive" in blob


def company_from_rocketship(url, title=""):
    text = _plain(title)
    hit = _AT_COMPANY.search(text)
    if hit:
        name = hit.group(1).strip(" ·|-–—")
        if name and len(name) < 80:
            return name
    match = _RR_COMPANY.search(unquote(url or ""))
    if not match:
        return ""
    slug = match.group(1)
    slug = re.sub(r"-(de|uk|us|pl|fr|ch|nl|es|it|ie|pt|be|at|se|no|dk|fi)$", "", slug, flags=re.I)
    parts = []
    for part in slug.split("-"):
        if not part:
            continue
        low = part.lower()
        if low in {"gmbh", "ag", "inc", "llc", "ltd", "sa", "bv", "oy", "ab", "plc"}:
            parts.append(low.upper())
        elif low.startswith("gmbh"):
            parts.append(part.upper())
        else:
            parts.append(part[:1].upper() + part[1:])
    return " ".join(parts)


def card_window(html, url):
    if not html or not url:
        return ""
    needle = (url or "").split("?")[0]
    path = re.sub(r"^https?://[^/]+", "", needle)
    alts = [needle, path]
    if "/publicjobs/" in needle:
        alts.append(needle.replace("/publicjobs/", "/"))
        alts.append(path.replace("/publicjobs/", "/"))
    else:
        alts.append(needle.replace("/company/", "/publicjobs/company/"))
        alts.append(path.replace("/company/", "/publicjobs/company/"))
    body = html
    best = ""
    best_score = -1
    for item in dict.fromkeys(a for a in alts if a):
        start = 0
        while True:
            idx = body.find(item, start)
            if idx < 0:
                break
            window = body[idx:idx + 3200]
            score = 0
            if _CARD_ENTRY.search(window):
                score += 3
            if _FOREIGN_BADGE.search(window):
                score += 3
            if re.search(r"mid[\s-]*level|(?<![a-z])senior(?![a-z])", window, re.I):
                score += 1
            if '"@type":"ListItem"' in window[:180]:
                score -= 2
            if score > best_score:
                best_score = score
                best = window
            start = idx + len(item)
    return best


def level_reject_blurb(text):
    from scout.v2_match import level_out

    body = text or ""
    return bool(level_out(body))


def language_reject_blurb(text):
    body = text or ""
    if _FOREIGN_BADGE.search(body):
        return True
    # На полной HTML-странице language_must даёт ложные срабатывания (меню языков и т.п.).
    if len(body) > 8000:
        return False
    return bool(language_must(body))


def _geo_focus(url="", title="", location="", blurb=""):
    parts = [url or "", title or "", location or ""]
    body = blurb or ""
    if len(body) <= 8000:
        parts.append(body)
        return "\n".join(parts)
    # Полные HTML-страницы RR содержат «United States» в навигации — не кормим их целиком.
    if is_rocketship(url):
        start = 0
        low = body.lower()
        for marker in ("where this job comes from", "apply now", "job description"):
            idx = low.find(marker)
            if idx > 0:
                start = max(0, idx - 2500)
                break
        chunk = body[start:start + 6000]
        parts.append(chunk)
        parts.append(re.sub(r"<[^>]+>", " ", body[start:start + 6000])[:2000])
        return "\n".join(parts)
    parts.append(body[:6000])
    return "\n".join(parts)


def should_drop(title="", url="", source="", blurb="", location=""):
    if us_place(_geo_focus(url, title, location, blurb)):
        return "us"
    blob = " ".join(part for part in (title, blurb) if part)
    if level_reject_blurb(blob):
        return "junior"
    if language_reject_blurb(blob):
        return "language"
    return ""


def company_from_ingame(url, html=""):
    text = (url or "").lower()
    if "ingamejob.com" not in text and "ingamejob.com" not in (html or "").lower():
        return ""
    if html:
        from scout.v2_ingame import company_from_ingame_html
        return company_from_ingame_html(html)
    return ""


_SKILLSHOT_BOARD = {"skillshot", "skillshot qa", "skillshot.pl"}
_SKILLSHOT_FOR = re.compile(
    r"""for\s*</span>\s*<b>\s*<a\s+href=["']/users/\d+["'][^>]*>\s*([^<]+?)\s*</a>""",
    re.I,
)
_SKILLSHOT_FOR_PLAIN = re.compile(
    r"""for\s+<a\s+href=["'][^"']*/users/\d+[^"']*["'][^>]*>\s*([^<]+?)\s*</a>""",
    re.I,
)
_SKILLSHOT_TITLE = re.compile(r"<title>\s*(.+?)\s+for\s+(.+?)\s*/\s*Skillshot", re.I)
_SKILLSHOT_SLUG = re.compile(r"/jobs/\d+-[^/]*?-at-([^/?#]+)", re.I)


def _skillshot_slug_company(url):
    match = _SKILLSHOT_SLUG.search(unquote(url or ""))
    if not match:
        return ""
    parts = []
    for part in match.group(1).split("-"):
        if not part:
            continue
        low = part.lower()
        if low in {"sa", "s", "a", "sp", "zoo", "z", "o", "o.o", "gmbh", "ltd", "llc", "inc"}:
            if low in {"sa", "gmbh", "ltd", "llc", "inc"}:
                parts.append(low.upper() if low != "sa" else "S.A.")
            elif low == "s" and parts and parts[-1].endswith("."):
                continue
            elif low in {"sp", "z", "o", "zoo"}:
                if low == "sp":
                    parts.append("Sp.")
                elif low == "zoo":
                    parts.append("z o.o.")
                elif low == "z":
                    parts.append("z")
                elif low == "o":
                    if parts and parts[-1] == "z":
                        parts[-1] = "z o.o."
            else:
                parts.append(part.upper())
            continue
        parts.append(part[:1].upper() + part[1:])
    name = " ".join(parts)
    name = re.sub(r"\s+S\.?\s*A\.?\s*$", " S.A.", name, flags=re.I)
    name = re.sub(r"\s+Sp\.?\s*z\s*o\.?\s*o\.?\s*$", " Sp. z o.o.", name, flags=re.I)
    return name.strip(" .")


def company_from_skillshot(url, title="", html=""):
    blob = f"{url or ''} {html or ''}".lower()
    if "skillshot.pl" not in blob and "skillshot" not in (url or "").lower():
        return ""
    for pattern in (_SKILLSHOT_FOR, _SKILLSHOT_FOR_PLAIN):
        hit = pattern.search(html or "")
        if hit:
            name = re.sub(r"\s+", " ", hit.group(1)).strip()
            if name and name.lower() not in _SKILLSHOT_BOARD:
                return name
    title_hit = _SKILLSHOT_TITLE.search(html or "")
    if title_hit:
        name = re.sub(r"\s+", " ", title_hit.group(2)).strip()
        if name and name.lower() not in _SKILLSHOT_BOARD:
            return name
    text = _plain(title or "")
    m = re.search(r"\bfor\s+(.+?)\s*$", text, re.I)
    if m:
        name = m.group(1).strip(" ·|-–—")
        if name and name.lower() not in _SKILLSHOT_BOARD and len(name) < 80:
            return name
    return _skillshot_slug_company(url)


def location_from_skillshot(html=""):
    if not html:
        return ""
    hit = re.search(
        r""">\s*in\s*</span>\s*([^<\n]{2,80})""",
        html,
        re.I,
    )
    if hit:
        place = re.sub(r"\s+", " ", hit.group(1)).strip(" \t.,;")
        if place and "skillshot" not in place.lower() and "gamedev" not in place.lower():
            return place
    hit = re.search(
        r"""in\s*<a\s+href=["'][^"']*["'][^>]*>\s*([^<]+?)\s*</a>""",
        html,
        re.I,
    )
    if hit:
        place = re.sub(r"\s+", " ", hit.group(1)).strip()
        if place and "skillshot" not in place.lower() and "gamedev" not in place.lower():
            return place
    return ""


def enrich_company(url, company, title="", source="", html=""):
    current = (company or "").strip()
    low = current.lower()
    boardish = low in {"ingame job", "ingamejob"} or low in _SKILLSHOT_BOARD
    if current and not boardish:
        return current
    if is_rocketship(url, source):
        fixed = company_from_rocketship(url, title)
        if fixed:
            return fixed
    if "ingamejob.com" in (url or "").lower() or "ingame" in (source or "").lower():
        fixed = company_from_ingame(url, html)
        if fixed:
            return fixed
    if "skillshot.pl" in (url or "").lower() or "skillshot" in (source or "").lower():
        fixed = company_from_skillshot(url, title, html)
        if fixed:
            return fixed
    return current or ""
