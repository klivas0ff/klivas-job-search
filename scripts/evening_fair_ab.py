#!/usr/bin/env python3
"""Evening fair A/B: legacy variant A vs current iter5 champion B — isolated parallel arms."""

from __future__ import annotations

import importlib.util
import json
import sys
import time
from datetime import datetime, timezone
from multiprocessing import Process, Queue
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from scout.jobs_fresh import url_key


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
    via = (job.get("via") or "").lower()
    if job.get("ats") or job.get("channel") == "ats":
        return "ats"
    if job.get("kind") == "post" or "post" in via or "cursor-vld" in via or job.get("channel") == "posts":
        return "posts"
    if "linkedin.com/jobs" in url or ("linkedin" in sources and "post" not in sources):
        return "linkedin"
    return "boards"


def bucket(rows):
    by = {"boards": [], "linkedin": [], "ats": [], "posts": []}
    for row in rows:
        ch = channelize(row)
        item = dict(row)
        item["channel"] = ch
        by.setdefault(ch, []).append(item)
    return by


def score(a_rows, b_rows):
    a, b = _keys(a_rows), _keys(b_rows)
    recall = 1.0 if not a else round(len(a & b) / len(a), 4)
    return {
        "a": len(a),
        "b": len(b),
        "overlap": len(a & b),
        "a_only": len(a - b),
        "b_only": len(b - a),
        "recall_of_a": recall,
        "b_ge_a": len(b) >= len(a),
        "inclusion_ok": recall >= 0.999 or not a,
    }


def run_arm_a(out_dir: Path, q: Queue):
    """Legacy A from backup/search-variant-a — no live merge, no seed writes."""
    try:
        out_dir.mkdir(parents=True, exist_ok=True)
        t0 = time.monotonic()
        print("=== ARM A start (legacy backup) ===", flush=True)
        path = ROOT / "backup" / "search-variant-a" / "cycle.py"
        spec = importlib.util.spec_from_file_location("legacy_cycle_a", path)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        from scout.http_client import HttpClient
        from scout.qa_match import load_role

        client = HttpClient(timeout=15, per_host=1)
        role = load_role()
        jobs, job_report = mod._jobs(client, role)
        posts, post_report = mod._posts(client)
        for p in posts:
            p["kind"] = "post"
            p["channel"] = "posts"
        by = bucket(jobs)
        by["posts"] = posts
        payload = {
            "arm": "A",
            "label": "legacy backup/search-variant-a",
            "stamp": _stamp(),
            "elapsed_s": round(time.monotonic() - t0, 1),
            "channels": {k: len(v) for k, v in by.items()},
            "job_report_tail": (job_report or [])[-20:],
            "post_report_tail": (post_report or [])[-12:],
        }
        (out_dir / "arm.json").write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        (out_dir / "by-channel.json").write_text(json.dumps(by, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print("=== ARM A done ===", payload["channels"], payload["elapsed_s"], "s", flush=True)
        q.put({"ok": True, "arm": "A", "payload": payload})
    except Exception as exc:
        print("ARM A FAIL", exc, flush=True)
        q.put({"ok": False, "arm": "A", "error": repr(exc)})


def run_arm_b(out_dir: Path, q: Queue):
    """Current champion B (search_b + ATS channels + iter5 posts) — isolated home, no live merge."""
    try:
        out_dir.mkdir(parents=True, exist_ok=True)
        t0 = time.monotonic()
        print("=== ARM B start (iter5 champion) ===", flush=True)
        from scout.http_client import HttpClient
        from scout.qa_match import load_role
        from scout import search_b

        search_b.POSTS_FILE = ROOT / "out" / "ab" / "iter5" / "cursor-posts.json"
        # isolate channel home so B doesn't clash with live-home
        search_b.ROOT = ROOT
        client = HttpClient(timeout=12, per_host=2)
        role = load_role()
        jobs, meta = search_b.collect_jobs(client, role, deep_limit=80, include_ats=True)
        posts = search_b.load_cursor_posts()
        for p in posts:
            p["kind"] = "post"
            p["channel"] = "posts"
        by = bucket(jobs)
        by["posts"] = posts
        payload = {
            "arm": "B",
            "label": "search_b + channels + ATS parallel + NoFluff/Arbeitnow + iter5 posts",
            "stamp": _stamp(),
            "elapsed_s": round(time.monotonic() - t0, 1),
            "channels": {k: len(v) for k, v in by.items()},
            "meta": meta,
        }
        (out_dir / "arm.json").write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        (out_dir / "by-channel.json").write_text(json.dumps(by, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print("=== ARM B done ===", payload["channels"], payload["elapsed_s"], "s", flush=True)
        q.put({"ok": True, "arm": "B", "payload": payload})
    except Exception as exc:
        print("ARM B FAIL", exc, flush=True)
        q.put({"ok": False, "arm": "B", "error": repr(exc)})


def main():
    out = ROOT / "out" / "ab" / "evening-fair"
    out.mkdir(parents=True, exist_ok=True)
    qa, qb = Queue(), Queue()
    pa = Process(target=run_arm_a, args=(out / "arm-a", qa))
    pb = Process(target=run_arm_b, args=(out / "arm-b", qb))
    print("evening fair parallel start", _stamp(), flush=True)
    pa.start()
    pb.start()
    pa.join()
    pb.join()
    ra, rb = qa.get(), qb.get()
    if not ra.get("ok") or not rb.get("ok"):
        (out / "error.json").write_text(json.dumps({"a": ra, "b": rb}, indent=2), encoding="utf-8")
        print("FAILED", ra, rb, flush=True)
        sys.exit(1)

    a_by = json.loads((out / "arm-a" / "by-channel.json").read_text(encoding="utf-8"))
    b_by = json.loads((out / "arm-b" / "by-channel.json").read_text(encoding="utf-8"))
    channels = {}
    for name in ("boards", "linkedin", "posts", "ats"):
        channels[name] = score(a_by.get(name) or [], b_by.get(name) or [])
        print(json.dumps({"channel": name, **channels[name]}, ensure_ascii=False), flush=True)

    scorecard = {
        "kind": "evening-fair-parallel",
        "stamp": _stamp(),
        "a": ra["payload"],
        "b": rb["payload"],
        "channels": channels,
        "fairness": "two Process() arms; A=backup legacy; B=current search_b; no live merge; separate out dirs",
        "note": "Saturday evening market snapshot — volume may be thin",
    }
    (out / "scorecard.json").write_text(json.dumps(scorecard, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(scorecard, ensure_ascii=False, indent=2), flush=True)
    print("DONE evening fair", flush=True)


if __name__ == "__main__":
    main()
