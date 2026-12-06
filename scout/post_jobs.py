import re
from html import unescape
from time import sleep
from urllib.parse import quote

from scout.http_client import HttpClient


_GUEST = "https://www.linkedin.com/jobs-guest/jobs/api/seeMoreJobPostings/search"
_CARD = re.compile(r'class="base-card[^"]*job-search-card".*?(?=<li\b|$)', re.S)
_TITLE = re.compile(r'base-search-card__title"[^>]*>\s*([^<]+)')
_COMPANY = re.compile(r'base-search-card__subtitle".*?>\s*([^<]+?)\s*</a>', re.S)
_PLACE = re.compile(r'job-search-card__location"[^>]*>\s*([^<]+)')
_LINK = re.compile(r'href="(https://www\.linkedin\.com/jobs/view/[^"?]+)')


QUERIES = (
    "QA Engineer",
    "Senior QA",
    "QA Lead",
    "Manual QA",
    "Software Tester",
)


def parse_cards(html):
    rows = []
    for chunk in re.findall(r"<li\b.*?</li>", html or "", flags=re.S):
        title = _TITLE.search(chunk)
        link = _LINK.search(chunk)
        if not title or not link:
            continue
        company = _COMPANY.search(chunk)
        place = _PLACE.search(chunk)
        rows.append({
            "title": unescape(re.sub(r"\s+", " ", title.group(1))).strip(),
            "company": unescape(re.sub(r"\s+", " ", company.group(1))).strip() if company else "",
            "place": unescape(re.sub(r"\s+", " ", place.group(1))).strip() if place else "",
            "url": link.group(1),
        })
    return rows


def _row(card, query, start, remote):
    title = card["title"]
    place = card["place"]
    text = "\n".join(part for part in (
        title,
        card["company"],
        place,
        "We're hiring",
        "Remote" if remote or re.search(r"\bremote\b", place, re.I) else "",
    ) if part)
    return {
        "author": card["company"] or title,
        "url": card["url"],
        "text": text,
        "query": query,
        "start": start,
        "via": "linkedin-jobs",
    }


def collect(client=None, queries=QUERIES, page_step=10, page_cap=30, remote_only=False):
    client = client or HttpClient(timeout=20, per_host=2)
    found = []
    report = []
    for query in queries:
        empty = 0
        got = 0
        for step in range(page_cap):
            start = step * page_step
            params = f"keywords={quote(query)}&f_TPR=r2592000&start={start}"
            if remote_only:
                params += "&f_WT=2"
            fetched = client.get(f"{_GUEST}?{params}")
            status = fetched.get("status") or 0
            if status == 429:
                report.append({"query": query, "start": start, "status": 429, "n": 0})
                sleep(8)
                fetched = client.get(f"{_GUEST}?{params}")
                status = fetched.get("status") or 0
                if status == 429:
                    report.append({"query": query, "start": start, "status": 429, "n": 0, "stopped": True})
                    break
            cards = parse_cards(fetched.get("body") or "") if status == 200 else []
            got += len(cards)
            report.append({"query": query, "start": start, "status": status, "n": len(cards)})
            if len(cards) < 5:
                empty += 1
            else:
                empty = 0
            for card in cards:
                found.append(_row(card, query, start, remote_only))
            sleep(0.2)
            if empty >= 2:
                break
        report.append({"query": query, "pages": got})
    return found, report


def check():
    sample = """
    <li><div class="base-card job-search-card">
      <a class="base-card__full-link" href="https://www.linkedin.com/jobs/view/senior-qa-engineer-at-acme-123">x</a>
      <h3 class="base-search-card__title"> Senior QA Engineer </h3>
      <h4 class="base-search-card__subtitle"><a class="hidden-nested-link" href="https://www.linkedin.com/company/acme"> Acme </a></h4>
      <span class="job-search-card__location"> Remote </span>
    </div></li>
    """
    rows = parse_cards(sample)
    if len(rows) != 1 or rows[0]["title"] != "Senior QA Engineer" or rows[0]["company"] != "Acme":
        return rows
    if "jobs/view/senior-qa-engineer" not in rows[0]["url"] or rows[0]["place"] != "Remote":
        return rows
    return []
