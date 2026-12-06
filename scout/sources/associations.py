import html
import re
from urllib.parse import urlparse

from scout.sources.common import blank, host_of, junk_host


ROOT = "https://thetechisland.org/our-members"
SOURCE = "TechIsland members"


def _sector(name, domain):
    blob = f"{name} {domain}".lower()
    if re.search(r"\b(casino|betting|igaming|i-gaming|slots?)\b", blob):
        return "gambling"
    if re.search(r"\b(games?|gaming)\b", blob):
        return "gaming"
    if re.search(r"\b(crypto|blockchain|web3)\b", blob):
        return "crypto"
    if re.search(r"\b(bank|broker|forex|fintech|payments?|trading)\b", blob):
        return "fintech"
    return "software"


def _name(alt, domain):
    text = html.unescape(alt or "")
    text = re.sub(r"[_\s.-]*(logo|image|img).*$", "", text, flags=re.I)
    text = re.sub(r"[_-]+", " ", text).strip()
    if len(text) < 2:
        text = domain.split(".")[0].replace("-", " ")
    return text[:80]


def _cards(page):
    parts = re.split(r'<div class="[^"]*views-row">', page)
    rows = []
    for part in parts[1:]:
        image = re.search(r"<img\b[^>]*>", part, re.I)
        link = re.search(r'href="(https?://[^"]+)"[^>]*>\s*visit website', part, re.I)
        if not image or not link:
            continue
        alt = re.search(r'alt="([^"]*)"', image.group(0), re.I)
        rows.append(((alt.group(1) if alt else ""), link.group(1)))
    return rows


def techisland_rows(client):
    rows = []
    seen = set()
    empty = 0
    for index in range(0, 45):
        url = ROOT if index == 0 else f"{ROOT}?page={index}"
        fetched = client.get(url, limit=400_000)
        if fetched["status"] != 200:
            empty += 1
            if empty >= 2:
                break
            continue
        cards = _cards(fetched["body"])
        if not cards:
            empty += 1
            if empty >= 2:
                break
            continue
        empty = 0
        added = 0
        for alt, site in cards:
            host = host_of(site)
            if not host or host in seen or junk_host(host) or host.endswith("thetechisland.org"):
                continue
            if host.split(".")[-1] in {"png", "jpg", "jpeg", "svg", "webp"}:
                continue
            seen.add(host)
            added += 1
            name = _name(alt, host)
            rows.append(blank(name, host, _sector(name, host), "office", SOURCE, url))
        if added == 0 and index > 0:
            break
        if "load more" not in fetched["body"].lower() and index > 0:
            break
    return rows
