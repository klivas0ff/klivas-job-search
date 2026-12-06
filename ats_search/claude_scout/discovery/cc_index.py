"""Enumerate ATS board slugs from the public Common Crawl URL index (KF-3 source c).

Every result page of several recent monthly indexes is read: a single limited query returns captures in
alphabetical order and silently drops most employers. One request at a time, with a pause. The found list is
saved after every page, so an interrupted run keeps what it has.

Usage (from ats_search): python3 -m claude_scout.discovery.cc_index [--indexes 6]
"""

from __future__ import annotations

import argparse
import json
from collections import deque
from pathlib import Path

from claude_scout.channels.ats import boards_in
from claude_scout.fetch.http import HttpClient

ROOT = Path(__file__).resolve().parents[2]
# "host/*" = a path prefix; a bare domain = every subdomain (the subdomain is the employer)
HOST_PATTERNS = {
    "greenhouse": ["boards.greenhouse.io/*", "job-boards.greenhouse.io/*", "job-boards.eu.greenhouse.io/*"],
    "ashby": ["jobs.ashbyhq.com/*"],
    "lever": ["jobs.lever.co/*", "jobs.eu.lever.co/*"],
    "workable": ["apply.workable.com/*"],
    "smartrecruiters": ["jobs.smartrecruiters.com/*"],
    "recruitee": ["recruitee.com"],
    "personio": ["jobs.personio.de", "jobs.personio.com"],
    "bamboohr": ["bamboohr.com"],
    "teamtailor": ["teamtailor.com"],
    "breezy": ["breezy.hr"],
    "pinpoint": ["pinpointhq.com"],
    "zoho": ["zohorecruit.com", "zohorecruit.eu"],
    "jazzhr": ["applytojob.com"],
    "manatal": ["www.careers-page.com/*"],
    "comeet": ["www.comeet.com/jobs/*"],
    "workday": ["myworkdayjobs.com"],
}


def index_ids(client: HttpClient, count: int) -> list[str]:
    r = client.get("https://index.commoncrawl.org/collinfo.json")
    return [x["id"] for x in r.json()[:count]] if r.ok else []


def slugs(client: HttpClient, indexes: int = 6, out: Path | None = None, attempts: int = 4, pause: float = 2.0,
          log=print, platforms: set | None = None) -> tuple[set[tuple[str, str]], list[dict]]:
    """Read every page; a page the index refuses goes to the back of the line, with the reason logged.
    Pages already read are remembered beside `out`, so a restart continues instead of repeating."""
    done_path = out.with_name(out.stem + "-done.json") if out else None
    found: set[tuple[str, str]] = set()
    done: set[str] = set()
    if done_path and done_path.is_file() and out.is_file():
        done = set(json.loads(done_path.read_text(encoding="utf-8")))
        found = {(b["platform"], b["slug"]) for b in json.loads(out.read_text(encoding="utf-8"))["boards"]}
    ids = index_ids(client, indexes)
    if not ids:
        return found, [{"error": "collinfo unavailable"}]
    report: list[dict] = []
    # newest index of every platform first, then older ones: an early stop still covers all platforms
    queue = deque(("count", index, platform, pattern, 0, 0) for index in ids
                  for platform, patterns in HOST_PATTERNS.items() if not platforms or platform in platforms for pattern in patterns)
    while queue:
        what, index, platform, pattern, page, tried = queue.popleft()
        key = f"{index} {pattern} {page}"
        if what == "page" and key in done:
            continue
        domain = "" if pattern.endswith("/*") else "&matchType=domain"
        base = f"https://index.commoncrawl.org/{index}-index?url={pattern}{domain}&output=json"
        url = base + "&showNumPages=true" if what == "count" else f"{base}&fl=url&filter=status:200&page={page}"
        r = client.get(url, limit=40_000_000)
        client.sleep(pause)
        if not r.ok:
            row = {"index": index, "pattern": pattern, "page": page if what == "page" else "count", "error": r.error[:80],
                   "try": tried + 1}
            log(json.dumps(row), flush=True)
            if tried + 1 < attempts and r.status != 404:
                queue.append((what, index, platform, pattern, page, tried + 1))
                client.sleep(pause * 5)
            else:
                report.append(row)
            continue
        if what == "count":
            # read this pattern's pages next, before counting the following pattern
            queue.extendleft(("page", index, platform, pattern, n, 0) for n in reversed(range(r.json().get("pages", 0))))
            continue
        before = len(found)
        for line in r.body.splitlines():
            try:
                found |= {b for b in boards_in(json.loads(line).get("url", "")) if b[0] == platform}
            except ValueError:
                continue
        done.add(key)
        if out:
            save(found, out)
            done_path.write_text(json.dumps(sorted(done)), encoding="utf-8")
        log(json.dumps({"index": index, "pattern": pattern, "page": page, "new": len(found) - before, "total": len(found)}),
            flush=True)
    return found, report


def save(found: set[tuple[str, str]], out: Path) -> None:
    tmp = out.with_suffix(".tmp")
    tmp.write_text(json.dumps({"boards": [{"platform": p, "slug": s} for p, s in sorted(found)]}), encoding="utf-8")
    tmp.replace(out)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--indexes", type=int, default=6)
    ap.add_argument("--out", default=str(ROOT / "runs" / "seeds-cc.json"))
    ap.add_argument("--platforms", default="", help="comma-separated; all when empty")
    args = ap.parse_args()
    found, report = slugs(HttpClient(timeout=90, retries=1, backoff=8), args.indexes, Path(args.out),
                          platforms={x for x in args.platforms.split(",") if x} or None)
    save(found, Path(args.out))
    print(json.dumps({"boards": len(found), "pages_given_up": len(report)}))


if __name__ == "__main__":
    main()
