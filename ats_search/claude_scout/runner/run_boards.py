"""Aggregator run: every feed -> raw (every listing) -> full page for QA titles -> decision.

Usage (from ats_search):  python3 -m claude_scout.runner.run_boards [--only djinni,remotive]
"""

from __future__ import annotations

import argparse
import json
import re
import time
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

from claude_scout import progress
from claude_scout.channels import boards
from claude_scout.core.contracts import Document, RawCandidate, SearchTask
from claude_scout.core.db import Store
from claude_scout.fetch.http import HttpClient
from claude_scout.policy.decide import POLICY_VERSION, decide
from claude_scout.runner.run_ats import qa_family

ROOT = Path(__file__).resolve().parents[2]
SLUG_REFUSED = re.compile(r"(?<![a-z])(?:junior|intern|trainee|staz\w*|automation|automatyz\w*|penetration|pentest\w*|sdet)(?![a-z])")


def wanted(x: boards.Listing) -> bool:
    if x.extra.get("from_sitemap"):  # only the address is known before reading the page
        return not SLUG_REFUSED.search(x.url.rsplit("/", 1)[-1])
    return qa_family(x.title)


def run(store: Store, client: HttpClient, sources, run_id: str, pause: float = 1.0, log=print) -> dict:
    stats, decisions = Counter(), Counter()
    for source in sources:
        try:
            feed = source(client)
        except Exception as exc:
            # A malformed response in one adapter must not stop other sources.
            feed = boards.Feed(source.__name__, [], False, 0,
                               [f"{type(exc).__name__}: {exc}"[:500]])
        todo = []
        for x in feed.listings:
            store.add_raw(RawCandidate(run_id, feed.source, x.url, x.url, x.title, x.company, x.location, "job",
                                       {"posted_at": x.posted_at, "workplace": x.workplace}))
            if wanted(x):
                todo.append(x)
        failed = 0
        for n, x in enumerate(todo, 1):
            status = 200
            if x.detail:
                r = client.get(x.extra.get("read", x.url), limit=5_000_000)  # the link shown stays the page a person applies on
                time.sleep(pause)
                try:
                    read = r.ok and boards.parse_detail(x, r.body)
                except (AttributeError, TypeError, ValueError, KeyError) as exc:  # one odd page must not end the run
                    read = False
                    log(f"page not parsed: {x.url} ({type(exc).__name__})", flush=True)
                if not read:
                    failed += 1
                    status = r.status if not r.ok else 206  # feed text only: the page was not fully read
            if x.detail == "jsonld" and status != 200:
                x.text = ""
            if (x.extra.get("from_sitemap")) and status == 200 and not qa_family(x.title):
                continue
            facts = {"workplace": x.workplace} if x.workplace else {}
            if x.extra.get("expired"):
                facts |= {"closed": True, "closed_evidence": f"validThrough {x.extra['expired']}"}
            doc = Document(x.url, x.title, x.company, x.location, x.text, "job", x.source, facts,
                           200 if status in (200, 206) else status or None)
            dec = decide(doc)
            store.add_decision(store.add_document(doc), dec)
            decisions[dec.code] += 1
            if n % 20 == 0:
                progress.process("boards_run", n, len(todo), "running", f"{feed.source}: читаю описания", "background")
        stop = "error" if feed.errors and not feed.listings else "exhausted" if feed.complete else "cap_reached"
        store.record_task(SearchTask(run_id, "boards", feed.source, "QA", "", None, feed.requests, len(feed.listings),
                                     len({x.url for x in feed.listings}), stop, "; ".join(feed.errors[:3])))
        stats[feed.source] = len(feed.listings)
        stats[f"{feed.source}_qa"] = len(todo)
        stats["pages_not_read"] += failed
        log(f"[{datetime.now(timezone.utc):%H:%M:%S}Z] {feed.source}: {len(feed.listings)} listings, {len(todo)} to read, "
            f"{failed} pages not read, {stop} {feed.errors[:2]}", flush=True)
    return {"stats": dict(stats), "decisions": dict(decisions.most_common())}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--db", default=str(ROOT / "state" / "scout.sqlite"))
    ap.add_argument("--only", default="")
    ap.add_argument("--pause", type=float, default=1.0)
    args = ap.parse_args()
    only = {x for x in args.only.split(",") if x}
    sources = [s for s in boards.SOURCES if not only or s.__name__ in only]
    run_id = "boards-" + datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    store = Store(args.db)
    store.start_run(run_id, POLICY_VERSION, "job boards and aggregators")
    report = run(store, HttpClient(timeout=30, per_host=1, retries=3, backoff=4), sources, run_id, args.pause)
    report.update(run_id=run_id, status=store.finish_run(run_id))
    out = ROOT / "runs" / run_id
    out.mkdir(parents=True, exist_ok=True)
    (out / "report.json").write_text(json.dumps(report, ensure_ascii=False, indent=1), encoding="utf-8")
    store.conn.close()
    progress.process("boards_run", len(sources), len(sources), "done", "агрегаторы пройдены")
    print(json.dumps(report, ensure_ascii=False, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
