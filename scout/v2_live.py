import json
from pathlib import Path

from scout.http_client import HttpClient
from scout.qa_match import load_role
from scout.v2_match import job_kind
from scout.v2_open import EXTRA, open_one
from scout.v2_run import _job


OUT = Path(__file__).resolve().parents[1] / "out" / "scout"
FEEDS = (
    ("Remote OK", "https://remoteok.com/api"),
    ("Remotive", "https://remotive.com/api/remote-jobs?search=qa"),
    ("Arbeitnow", "https://www.arbeitnow.com/api/job-board-api"),
)
BOARDS = EXTRA + (
    ("Himalayas QA", "https://himalayas.app/jobs/qa", "international"),
    ("Working Nomads QA", "https://www.workingnomads.com/jobs?search=qa", "international"),
    ("We Work Remotely QA", "https://weworkremotely.com/remote-jobs/search?term=qa", "international"),
    ("Cyprus Work QA", "https://www.cypruswork.com/jobs/?filter-title=QA", "national"),
    ("Xing testers", "https://www.xing.com/jobs/t-software-tester", "national"),
    ("Jobindex QA", "https://www.jobindex.dk/jobsoegning?q=qa", "national"),
)


def _from_feed(name, item, role):
    if not isinstance(item, dict):
        return None
    title = item.get("position") or item.get("title") or ""
    url = item.get("url") or item.get("apply_url") or ""
    company = item.get("company_name") or item.get("company") or ""
    location = item.get("candidate_required_location") or item.get("location") or item.get("candidate_required_location") or "Remote"
    if isinstance(location, list):
        location = ", ".join(str(part) for part in location)
    return _job(title, url, company if isinstance(company, str) else "", str(location or "Remote"), name, role)


def feeds(client, role):
    from scout.role_filter import is_qa_mode

    active_feeds = FEEDS if is_qa_mode() else tuple(
        (name, url.replace("search=qa", "search=manager")) for name, url in FEEDS
    )
    rows = []
    report = []
    for name, url in active_feeds:
        fetched = client.get(url, limit=2_000_000, timeout=20)
        body = fetched.get("body") or ""
        parsed = []
        if fetched["status"] == 200 and body[:1] in "[{":
            try:
                payload = json.loads(body)
            except json.JSONDecodeError:
                payload = None
            if isinstance(payload, list):
                parsed = payload
            elif isinstance(payload, dict):
                parsed = payload.get("jobs") or payload.get("data") or []
        kept = []
        for item in parsed:
            built = _from_feed(name, item, role)
            if built and built["kind"] in ("qa", "pm"):
                kept.append(built)
        report.append({"name": name, "http": fetched["status"], "qa": len(kept)})
        rows.extend(kept)
        print(f"feed {fetched['status']} qa={len(kept)} {name}", flush=True)
    return rows, report


def boards(role):
    rows = []
    report = []
    for index, (name, url, category) in enumerate(BOARDS):
        card, jobs = open_one({"name": name, "url": url, "category": category}, role, index % 4)
        report.append(card)
        rows.extend(jobs)
        print(f"board {card['status']} via={card.get('via')} qa={card.get('qa')} {name}", flush=True)
    return rows, report


def main():
    role = load_role()
    client = HttpClient(timeout=20, per_host=1)
    feed_rows, feed_report = feeds(client, role)
    board_rows, board_report = boards(role)
    rows = feed_rows + board_rows
    (OUT / "v2-refresh-jobs.json").write_text(json.dumps(rows, ensure_ascii=False), encoding="utf-8")
    (OUT / "v2-refresh.json").write_text(json.dumps({"feeds": feed_report, "boards": board_report}, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({"jobs": len(rows), "feeds": feed_report}, ensure_ascii=False), flush=True)


if __name__ == "__main__":
    main()
