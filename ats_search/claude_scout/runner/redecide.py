"""Re-run the current policy over stored documents (no network) and preview the R7 board."""

from __future__ import annotations

import json
import sqlite3
from collections import Counter
from pathlib import Path

from claude_scout.core.contracts import Document
from claude_scout.core.db import Store
from claude_scout.policy.decide import POLICY_VERSION, decide
from claude_scout.publish.group import apply_r7

ROOT = Path(__file__).resolve().parents[2]


def main():
    store = Store(ROOT / "state" / "scout.sqlite")
    rows = store.conn.execute("SELECT * FROM document").fetchall()
    counts, accepted = Counter(), []
    for r in rows:
        doc = Document(r["url"], r["title"], r["company"], r["location"], r["text"], r["kind"], r["source"],
                       json.loads(r["structured_json"] or "{}"), r["http_status"])
        if doc.kind != "job":
            continue
        dec = decide(doc)
        store.add_decision(r["id"], dec)
        counts[dec.code] += 1
        if dec.decision == "accepted":
            accepted.append({"company": doc.company, "title": doc.title, "country": dec.country,
                             "location": doc.location, "code": dec.code, "url": doc.url})
    board = apply_r7(accepted)
    print(json.dumps({"policy_version": POLICY_VERSION, "documents": len(rows), "decisions": dict(counts.most_common()),
                      "accepted": len(accepted), "shown_after_r7": len(board)}, ensure_ascii=False, indent=1))
    for b in sorted(board, key=lambda x: (x["country"] != "Poland", x["company"])):
        print(f"{b['code']:38} | {b['company'][:16]:16} | {b['title'][:44]:44} | {b['country']:14} | group {b['group_size']} {b['group_countries'] if b['group_size'] > 1 else ''}")
    store.conn.close()


if __name__ == "__main__":
    main()
