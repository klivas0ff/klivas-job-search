#!/usr/bin/env python3
"""Per-channel A/B iteration runner (isolated). See docs/AB-CHANNEL-ITER-PROTOCOL.md."""

from __future__ import annotations

import argparse
import json
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from scout.http_client import HttpClient
from scout.jobs_fresh import url_key
from scout.qa_match import load_role
from scout.search_b import collect_boards, collect_linkedin, deep_enrich, filter_keep, load_cursor_posts
from scout.v2_match import dropped, is_software_tester


def _stamp():
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def _keys(rows):
    out = set()
    for row in rows:
        k = url_key(row.get("url")) or f"{row.get('title')}|{row.get('company')}"
        if k:
            out.add(k)
    return out


def channelize(job):
    sources = " ".join(str(s) for s in (job.get("sources") or [])).lower()
    url = (job.get("url") or "").lower()
    if job.get("ats") or job.get("channel") == "ats":
        return "ats"
    if "linkedin.com/jobs" in url or ("linkedin" in sources and "post" not in sources):
        return "linkedin"
    if job.get("kind") == "post" or "post" in (job.get("via") or "") or "cursor-vld" in (job.get("via") or ""):
        return "posts"
    return "boards"


def collect_ats_channel():
    from scout.v3_ats import collect_filtered

    client = HttpClient(timeout=8, per_host=4)
    kept, _meta = collect_filtered(client=client, google=False, workers=16)
    return kept


def score_channel(name, a_rows, b_rows):
    a, b = _keys(a_rows), _keys(b_rows)
    if not a:
        recall = 1.0
    else:
        recall = round(len(a & b) / len(a), 4)
    promote = (len(b) >= len(a)) and (recall >= 0.999 or not a)
    return {
        "a": len(a),
        "b": len(b),
        "a_only": len(a - b),
        "b_only": len(b - a),
        "overlap": len(a & b),
        "recall_of_a": recall,
        "promote": promote,
        "notes": "" if promote else ("count regress" if len(b) < len(a) else "lost prior finds"),
    }


def run_arm_jobs(label, posts_path=None, deep_limit=80, skip_li=False):
    client = HttpClient(timeout=15, per_host=1)
    role = load_role()
    print(f"=== {label} boards ===", flush=True)
    boards, br = collect_boards(client, role)
    li, lr = [], []
    if not skip_li:
        print(f"=== {label} linkedin ===", flush=True)
        li, lr = collect_linkedin(client, role)
    print(f"=== {label} ats ===", flush=True)
    ats = collect_ats_channel()
    jobs = boards + li + ats
    jobs, destinations, deep_checked = deep_enrich(client, jobs, limit=deep_limit)
    kept = []
    seen = set()
    for row in jobs:
        item = filter_keep(row)
        if not item:
            # keep unknown poland-style for review if deep_keep True was stripped — filter_keep already handles
            continue
        item["channel"] = channelize(item)
        key = url_key(item.get("url")) or f"{item.get('title')}|{item.get('company')}"
        if key in seen:
            continue
        seen.add(key)
        kept.append(item)
    if posts_path:
        from scout import search_b
        search_b.POSTS_FILE = Path(posts_path)
    posts = load_cursor_posts()
    for p in posts:
        p["channel"] = "posts"
        p["kind"] = "post"
    by = {"boards": [], "linkedin": [], "ats": [], "posts": posts}
    for j in kept:
        by.setdefault(j.get("channel") or "boards", []).append(j)
    meta = {
        "boards_raw": len(boards),
        "linkedin_raw": len(li),
        "ats_raw": len(ats),
        "deep_checked": deep_checked,
        "apply_destinations": len(destinations),
        "board_tail": br[-8:],
        "li_tail": lr[-8:],
    }
    return by, meta


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--iter", type=int, required=True)
    ap.add_argument("--skip-li", action="store_true", help="Skip LinkedIn jobs (use for posts/ATS-focused fair boards+ats)")
    ap.add_argument("--deep-limit", type=int, default=80)
    args = ap.parse_args()
    out = ROOT / "out" / "ab" / f"iter{args.iter}"
    out.mkdir(parents=True, exist_ok=True)
    posts_b = out / "cursor-posts.json"
    # A uses round4 posts file if present else empty; B uses iter posts
    posts_a = ROOT / "out" / "ab" / "round4" / "cursor-posts.json"
    if not posts_a.exists():
        posts_a = posts_b

    print("known-ish start", _stamp(), flush=True)
    # For fairness on boards+ats in one night: run A then B sequentially; LI optional
    a_by, a_meta = run_arm_jobs("A", posts_path=posts_a, deep_limit=args.deep_limit, skip_li=args.skip_li)
    (out / "arm-a.json").write_text(json.dumps({k: v for k, v in a_by.items()}, ensure_ascii=False, indent=2), encoding="utf-8")
    b_by, b_meta = run_arm_jobs("B", posts_path=posts_b if posts_b.exists() else posts_a, deep_limit=args.deep_limit, skip_li=args.skip_li)
    (out / "arm-b.json").write_text(json.dumps({k: v for k, v in b_by.items()}, ensure_ascii=False, indent=2), encoding="utf-8")

    channels = {}
    promote = []
    for name in ("boards", "linkedin", "posts", "ats"):
        card = score_channel(name, a_by.get(name) or [], b_by.get(name) or [])
        channels[name] = card
        if card["promote"] and card["b"] > card["a"]:
            promote.append(name)
        print(json.dumps({"channel": name, **card}, ensure_ascii=False), flush=True)

    scorecard = {
        "iteration": args.iter,
        "champion": "search_b@baseline",
        "challenger": f"iter{args.iter}",
        "started": _stamp(),
        "channels": channels,
        "meta": {"a": a_meta, "b": b_meta},
        "fairness": "sequential A then B; same deep limit; posts file path differs for B when present",
        "decision": f"promote: {promote}",
    }
    (out / "scorecard.json").write_text(json.dumps(scorecard, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(scorecard, ensure_ascii=False, indent=2), flush=True)
    print("DONE iter", args.iter, flush=True)


if __name__ == "__main__":
    main()
