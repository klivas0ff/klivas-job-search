import html
import json
import re
from pathlib import Path

from scout.qa_match import load_role
from scout.v2_match import dropped
from scout.v2_open import _chrome
from scout.v2_places import outside_region
from scout.v2_run import _job


OUT = Path(__file__).resolve().parents[1] / "out" / "scout"
LISTS = (
    "https://hitmarker.net/jobs?keyword=QA&remote=only",
    "https://hitmarker.net/jobs?keyword=QA",
)
PAGE_SIZE = 40
MAX_PAGES = 30
_ARTICLE = re.compile(r'<article class="job-feed-card.*?</article>', re.S)
_HREF = re.compile(r'href="(https://hitmarker\.net/jobs/[^"]+)"')
_LABEL = re.compile(r'aria-label="([^"]+)"')
_TEXT = re.compile(r">([^<]{2,80})<")
_AGO = re.compile(r"\d+\s+(?:hour|day|week|month|year)s?\s+ago", re.I)
_MONEY = re.compile(r"[$€£]|zł|\b(?:USD|EUR|GBP|PLN)\b|/ year|/ month", re.I)
_CONTRACT = {"full time", "part time", "contract", "freelance", "internship", "temporary", "permanent"}
_SKIP = re.compile(r"^\+\d+\s+location", re.I)


def _page_url(base, page):
    if page <= 1:
        return base
    return f"{base}&page={page}"


def _place(parts, company, title):
    places = []
    for part in parts:
        text = part.strip()
        low = text.lower()
        if not text or text == company or text == title:
            continue
        if low in _CONTRACT or _AGO.search(text) or _SKIP.search(text) or _MONEY.search(text):
            continue
        if not (text.startswith("Remote") or "," in text):
            continue
        if text not in places:
            places.append(text)
    return ", ".join(places)


def _cards(body):
    rows = []
    for article in _ARTICLE.findall(body or ""):
        href = _HREF.search(article)
        label = _LABEL.search(article)
        if not href or not label:
            continue
        parts = [html.unescape(part).strip() for part in _TEXT.findall(article)]
        parts = [part for part in parts if part]
        title = html.unescape(label.group(1)).strip()
        company = parts[0] if parts else ""
        rows.append({
            "title": title,
            "url": href.group(1).split("?")[0],
            "company": company,
            "location": _place(parts, company, title),
        })
    return rows


def _keep(card, role):
    if dropped(card["title"]):
        return None
    if outside_region(card["url"], f"{card['location']} {card['title']}"):
        return None
    return _job(card["title"], card["url"], card["company"], card["location"], "Hitmarker", role)


def collect():
    role = load_role()
    seen = {}
    report = []
    for base in LISTS:
        for page in range(1, MAX_PAGES + 1):
            status, _final, body, error = _chrome(_page_url(base, page), page % 2)
            cards = _cards(body)
            fresh = 0
            for card in cards:
                if card["url"] in seen:
                    continue
                seen[card["url"]] = card
                fresh += 1
            report.append({"url": _page_url(base, page), "http": status, "cards": len(cards), "fresh": fresh, "error": error})
            print(f"hitmarker {status} cards={len(cards)} fresh={fresh} {_page_url(base, page)}", flush=True)
            if status != 200 or len(cards) < PAGE_SIZE or fresh == 0:
                break
    jobs = []
    for card in seen.values():
        built = _keep(card, role)
        if built and built["kind"] == "qa":
            jobs.append(built)
    (OUT / "v2-hitmarker-jobs.json").write_text(json.dumps(jobs, ensure_ascii=False), encoding="utf-8")
    sources_path = OUT / "v2-sources.json"
    sources = json.loads(sources_path.read_text(encoding="utf-8"))
    for source in sources:
        if source.get("name") != "Hitmarker":
            continue
        source["url"] = LISTS[1]
        source["status"] = "readable" if jobs else "verified_zero"
        source["http"] = 200
        source["qa"] = len(jobs)
        source["seen"] = len(seen)
        source["via"] = "chrome"
        source["opened_url"] = LISTS[1]
        source["error"] = ""
    sources_path.write_text(json.dumps(sources, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({"cards": len(seen), "qa": len(jobs), "pages": report}, ensure_ascii=False), flush=True)
    return jobs


if __name__ == "__main__":
    collect()
