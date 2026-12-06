import json
import re
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
QUERIES = ROOT / "data" / "scout" / "discovery_queries.json"


def directory_pages():
    payload = json.loads(QUERIES.read_text(encoding="utf-8"))
    pages = []
    for item in payload["directories"]:
        if "fliarbi.com/companies/" not in item["url"]:
            continue
        pages.append((item["url"], item["sector"]))
    return pages


def _names(html):
    found = re.findall(r"https://fliarbi\.com/company/([a-z0-9-]+)/[a-z0-9]+/?", html, re.I)
    return list(dict.fromkeys(found))


def _pretty(slug):
    return " ".join(part.capitalize() for part in slug.split("-"))


def directory_names(client):
    pending = []
    seen = set()
    for url, sector in directory_pages():
        page = client.get(url, limit=250_000)
        names = _names(page["body"]) if page["status"] == 200 else []
        print(f"  directory {sector} names {len(names)}", flush=True)
        for slug in names:
            if slug in seen:
                continue
            seen.add(slug)
            pending.append(
                {
                    "name": _pretty(slug),
                    "sector": sector,
                    "evidence": url,
                    "source": "Fliarbi Cyprus directory",
                }
            )
    return pending


def voice_names(client):
    page = client.get("https://igamingvoice.com/", limit=500_000)
    if page["status"] != 200:
        return []
    lines = [re.sub(r"<[^>]+>", " ", line) for line in page["body"].splitlines()]
    lines = [re.sub(r"\s+", " ", line).strip() for line in lines]
    names = []
    for index, line in enumerate(lines):
        if "cyprus" not in line.lower() or index == 0:
            continue
        previous = lines[index - 1]
        if 2 < len(previous) < 40 and previous[:1].isupper():
            names.append(previous)
    return list(dict.fromkeys(names))
