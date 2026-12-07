"""ATS run: registry → every board read in full → raw → documents → decisions → new boards.

Usage (from ats_search):
  python3 -m claude_scout.runner.run_ats --seeds runs/seeds-cc.json [--skip-hours 24] [--max-boards 40000]
"""

from __future__ import annotations

import argparse
import json
import os
import time
from collections import Counter, deque
from concurrent.futures import ThreadPoolExecutor, wait, FIRST_COMPLETED
from datetime import datetime, timedelta, timezone
from pathlib import Path

from claude_scout.channels.ats import ADAPTERS, DETAIL_ADAPTERS, boards_in
from claude_scout.core.contracts import Document, RawCandidate, SearchTask
from claude_scout.core.db import Store
from claude_scout.fetch.http import HttpClient
from claude_scout.policy.decide import POLICY_VERSION, decide
from claude_scout.policy.signals import NOT_QA_TITLE, QA_TITLE
from claude_scout import progress

ROOT = Path(__file__).resolve().parents[2]


def qa_family(title: str) -> bool:
    """Is this title in the role family being searched (QA by default, see policy/role.py)."""
    return bool(QA_TITLE.search(title or "")) and not NOT_QA_TITLE.search(title or "")


role_family = qa_family


THROTTLE_LIMIT = 8


def recently_read(db_path: Path, hours: float) -> set[tuple[str, str]]:
    store = Store(db_path)
    since = (datetime.now(timezone.utc) - timedelta(hours=hours)).strftime("%Y-%m-%dT%H:%M:%S")
    rows = store.conn.execute("SELECT platform, slug FROM ats_board WHERE status IN ('active','empty') AND last_checked >= ?",
                              (since,)).fetchall()
    store.conn.close()
    return {(r[0], r[1]) for r in rows}


def interleave(seeds: list) -> list:
    """Alternate platforms, so no single ATS host receives a long unbroken series of requests."""
    seen: Counter = Counter()
    keyed = []
    for item in dict.fromkeys(seeds):
        keyed.append((seen[item[0]], item[0], item))
        seen[item[0]] += 1
    return [item for _, _, item in sorted(keyed, key=lambda k: (k[0], k[1]))]


def prioritize_unread(seeds, db_path):
    store = Store(db_path)
    try:
        checked = {(row[0], row[1]) for row in store.conn.execute('SELECT platform,slug FROM ats_board')}
    finally:
        store.conn.close()
    # Keep failed boards in the crawl, but do not retry them ahead of new companies.
    return (interleave([item for item in seeds if item[:2] not in checked])
            + interleave([item for item in seeds if item[:2] in checked]))


def completed_boards(queue, reader, workers, limit):
    """Bound the backlog while keeping workers busy across slow boards."""
    submitted = 0
    pending = set()
    with ThreadPoolExecutor(max_workers=workers) as pool:
        while pending or queue:
            while queue and len(pending) < workers * 2 and submitted < limit:
                pending.add(pool.submit(reader, queue.popleft()))
                submitted += 1
            if not pending:
                break
            ready, _ = wait(pending, return_when=FIRST_COMPLETED)
            for future in ready:
                pending.remove(future)
                yield future.result()


def run(seeds: list[tuple[str, str, str]], db_path: Path, max_boards: int, workers: int = 4, pause: float = 1.0) -> dict:
    # two runs started in the same second must not share a number (2026-12-04)
    run_id = "ats-" + datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ") + f"-{os.getpid()}"
    out_dir = ROOT / "runs" / run_id
    out_dir.mkdir(parents=True, exist_ok=True)
    store = Store(db_path)
    store.start_run(run_id, POLICY_VERSION, "ats channel")
    client = HttpClient(timeout=20, per_host=2)

    queue = deque()
    known = set()
    for platform, slug, via in seeds:
        if platform in ADAPTERS and (platform, slug) not in known:
            known.add((platform, slug))
            queue.append((platform, slug, via))
    stats = Counter()
    decisions = Counter()
    accepted, uncertain = [], []
    board_rows = []
    throttled = Counter()  # consecutive 429 answers per platform

    def read_board(item):
        platform, slug, via = item
        time.sleep(pause)  # small pauses between requests
        if throttled[platform] >= THROTTLE_LIMIT:
            return item, ([], "skipped: platform keeps answering 429")
        extra = (qa_family,) if platform in DETAIL_ADAPTERS else ()
        try:
            return item, ADAPTERS[platform](client, slug, *extra)
        except Exception as exc:  # one malformed board must not end a run over thousands
            return item, ([], f"adapter: {type(exc).__name__}: {exc}"[:200])

    done = 0
    for (platform, slug, via), (postings, err) in completed_boards(queue, read_board, workers, max_boards):
        done += 1
        if done % 10 == 0:
            progress.process("ats_run", done, len(known), "running", "reading ATS boards", "Terminal tab")
        if err.startswith("skipped:"):
            stats["boards_skipped_429"] += 1
            continue
        throttled[platform] = throttled[platform] + 1 if "429" in err else 0
        status = "error" if err else ("active" if postings else "empty")
        task = SearchTask(run_id, "ats", f"{platform}:{slug}", "*", reported_total=len(postings),
                          pages_visited=1, cards_seen=len(postings), unique_ids=len({p.job_id for p in postings}),
                          stop_reason="error" if err else "exhausted", error=err)
        stats[f"boards_{status}"] += 1
        if via != "seed":
            stats["boards_new"] += 1
        qa_on_board = 0
        store.add_raw_many(
            RawCandidate(run_id, f"{platform}:{slug}", p.job_id, p.url, p.title, p.company,
                         p.location, "job", {"workplace": p.workplace, "posted_at": p.posted_at})
            for p in postings)
        for p in postings:
            stats["postings"] += 1
            for board in boards_in(p.text) - known:
                known.add(board)
                queue.append((board[0], board[1], f"apply-link:{platform}:{slug}"))
                stats["boards_discovered_from_text"] += 1
            if not qa_family(p.title):
                continue
            qa_on_board += 1
            stats["qa_candidates"] += 1
            doc = Document(p.url, p.title, p.company, p.location, p.text, "job", f"{platform}:{slug}",
                           {"workplace": p.workplace} if p.workplace else {})
            doc_id = store.add_document(doc)
            dec = decide(doc)
            store.add_decision(doc_id, dec)
            decisions[dec.code] += 1
            row = {"title": p.title, "company": p.company, "location": p.location, "url": p.url,
                   "code": dec.code, "evidence": dec.evidence[0].quote[:200], "board": f"{platform}:{slug}"}
            if dec.decision == "accepted":
                accepted.append(row)
            elif dec.decision == "uncertain":
                uncertain.append(row)
        if qa_on_board and via != "seed":
            stats["qa_found_on_new_boards"] += qa_on_board
        # Mark a board complete only after every candidate and decision is saved.
        store.record_task(task)
        store.upsert_board(platform, slug, status, via, len(postings), err)
        board_rows.append({"board": f"{platform}:{slug}", "via": via, "status": status, "jobs": len(postings),
                           "qa": qa_on_board, "error": err})
    stats["boards_known"] = len(known)
    stats["boards_not_read_cap"] = len(queue)
    run_status = store.finish_run(run_id)
    progress.process("ats_run", done, len(known), "done", f"qa={stats['qa_candidates']} accepted={sum(v for k, v in decisions.items() if k.startswith('accepted'))}")
    report = {"run_id": run_id, "status": run_status if not queue else "partial", "policy_version": POLICY_VERSION,
              "stats": dict(stats), "decisions": dict(decisions.most_common()),
              "accepted": accepted, "uncertain": uncertain, "boards": board_rows}
    (out_dir / "report.json").write_text(json.dumps(report, ensure_ascii=False, indent=1), encoding="utf-8")
    store.conn.close()
    return report


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--seeds", default=str(ROOT / "seeds" / "ats_seeds.json"))
    ap.add_argument("--db", default=str(ROOT / "state" / "scout.sqlite"))
    ap.add_argument("--skip-hours", type=float, default=0, help="skip boards read successfully within this many hours")
    ap.add_argument("--max-boards", type=int, default=400)
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--pause", type=float, default=1.0, help="seconds each worker waits before a board")
    args = ap.parse_args()
    seeds = [(s["platform"], s["slug"], "seed") for s in json.loads(Path(args.seeds).read_text())["boards"]]
    if args.skip_hours:
        recent = recently_read(Path(args.db), args.skip_hours)
        seeds = [x for x in seeds if (x[0], x[1]) not in recent]
        seeds = prioritize_unread(seeds, Path(args.db))
    else:
        seeds = interleave(seeds)
    print(json.dumps({"boards_to_read": len(seeds)}), flush=True)
    report = run(seeds, Path(args.db), args.max_boards, args.workers, args.pause)
    print(json.dumps({k: report[k] for k in ("run_id", "status", "stats", "decisions")}, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
