"""Does every vacancy link on the page open the vacancy itself?

Employer ATS rows are checked against the board's own current list (their pages are drawn by scripts).

Usage (from ats_search): python3 -m claude_scout.runner.check_links
"""

from __future__ import annotations

import argparse
import html
import json
import re
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.parse import urlparse

from claude_scout.channels.ats import ADAPTERS, DETAIL_ADAPTERS
from claude_scout.core.contracts import Document
from claude_scout.core.db import Store
from claude_scout.fetch.http import HttpClient
from claude_scout.policy.decide import decide
from claude_scout.web.server import board_payload, latest_decisions

ROOT = Path(__file__).resolve().parents[2]
NOT_ASKED: set[str] = set()
CLOSED = re.compile(r"no longer (?:active|accepting|available|open)|(?:job|position|vacancy|offer|listing) (?:ad |post(?:ing)? )?"
                    r"(?:is |has )?(?:been )?(?:closed|expired|filled|inactive)|this job is (?:closed|expired)|"
                    r"вакансія (?:неактивна|закрита)|вакансия (?:закрыта|неактивна)", re.I)


def visible(body: str) -> str:
    body = re.sub(r"<(script|style|template|noscript)\b.*?</\1>", " ", body, flags=re.S)
    return " ".join(html.unescape(re.sub(r"<[^>]+>", " ", body)).split())


def title_found(title: str, body: str) -> bool:
    words = [w for w in re.findall(r"\w{2,}", title.lower())][:6]
    text = html.unescape(body).lower()
    return bool(words) and sum(w in text for w in words) >= max(1, int(len(words) * 0.6))


def check_page(client: HttpClient, row: dict) -> dict:
    r = client.get(row["url"], limit=4_000_000, headers={"Accept": "text/html"})
    client.sleep(1.0)
    if r.status in (404, 410):
        return {"state": "gone", "note": f"http {r.status}"}
    if not r.ok:
        return {"state": "unknown", "note": r.error or f"http {r.status}"}
    if not r.body.lstrip().startswith("<"):
        return {"state": "not_a_page", "note": r.body[:60]}
    asked, got = urlparse(row["url"]).path.rstrip("/"), urlparse(r.url).path.rstrip("/")
    text = visible(r.body)
    if m := CLOSED.search(text):
        return {"state": "closed_text", "note": text[max(0, m.start() - 120): m.end() + 60], "final": r.url}
    if asked != got and not title_found(row["title"], r.body):
        return {"state": "redirected", "note": r.url}
    if not title_found(row["title"], r.body):
        return {"state": "title_missing", "note": text[:100]}
    return {"state": "ok", "final": r.url}


def check_boards(client: HttpClient, rows: list[dict]) -> dict:
    full = {d["url"]: d["source"] for d in latest_decisions()}  # "platform:slug"
    results, boards = {}, {}
    for row in rows:
        boards.setdefault(full.get(row["url"], ""), []).append(row)
    for board, members in boards.items():
        platform, _, slug = board.partition(":")
        if platform not in ADAPTERS or not slug:
            for row in members:
                results[row["url"]] = check_page(client, row)
            continue
        extra = ((lambda t: False),) if platform in DETAIL_ADAPTERS else ()
        postings, err = ADAPTERS[platform](client, slug, *extra)
        client.sleep(1.0)
        listed = {p.url for p in postings}
        ids = {p.job_id for p in postings if len(p.job_id) >= 6}  # a list without details has shorter addresses
        for row in members:
            results[row["url"]] = ({"state": "unknown", "note": err} if err else {"state": "ok"} if row["url"] in listed or any(i in row["url"] for i in ids)
                                   else {"state": "gone", "note": f"no longer on the board {board}"})
    return results


def close(found: list[dict], store: Store | None = None) -> int:
    """A closed ad gets a new version with the evidence; the earlier one stays in history (R12)."""
    store = store or Store(ROOT / "state" / "scout.sqlite")
    done = 0
    for row in found:
        d = store.conn.execute("SELECT * FROM document WHERE url=? ORDER BY id DESC", (row["url"],)).fetchone()
        if d is None:
            continue
        facts = json.loads(d["structured_json"] or "{}") | {"closed": True, "closed_evidence": row.get("note", row["state"])[:200]}
        doc = Document(d["url"], d["title"], d["company"], d["location"], d["text"] + "\n[link check: closed]", d["kind"],
                       d["source"], facts, d["http_status"])
        store.add_decision(store.add_document(doc), decide(doc))
        done += 1
    store.conn.close()
    return done


def main():
    client = HttpClient(timeout=25, per_host=1, retries=2, backoff=4)
    ap = argparse.ArgumentParser()
    ap.add_argument("--close", action="store_true", help="record ads found closed, with the evidence")
    args = ap.parse_args()
    rows = board_payload()["jobs"]
    results = {r["url"]: {"state": "not_checked"} for r in rows if r["sources"][0] in NOT_ASKED}
    ats = [r for r in rows if r["sources"][0] in ADAPTERS]
    pages = [r for r in rows if r["sources"][0] not in ADAPTERS and r["sources"][0] not in NOT_ASKED]
    by_host: dict[str, list] = {}
    for r in pages:
        by_host.setdefault(urlparse(r["url"]).netloc, []).append(r)
    with ThreadPoolExecutor(8) as pool:  # one request at a time per site
        for part in pool.map(lambda group: {r["url"]: check_page(client, r) for r in group}, by_host.values()):
            results.update(part)
    results.update(check_boards(client, ats))
    report = [{"source": r["sources"][0], "title": r["title"], "company": r["company"], "url": r["url"],
               **results[r["url"]]} for r in rows]
    (ROOT / "runs" / "link-check.json").write_text(json.dumps(report, ensure_ascii=False, indent=1), encoding="utf-8")
    if args.close:
        print("marked closed:", close([x for x in report if x["state"] in ("gone", "closed_text")]))
    count = Counter((x["source"], x["state"]) for x in report)
    for key, n in sorted(count.items()):
        print(*key, n)
    for x in report:
        if x["state"] not in ("ok", "not_checked"):
            print(f"- [{x['state']}] {x['source']} | {x['title'][:50]} | {x['url'][:90]} | {x.get('note', '')[:220]}")


if __name__ == "__main__":
    main()
