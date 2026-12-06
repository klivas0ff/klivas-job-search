#!/usr/bin/env python3
"""Fair ATS seed A vs B compare with parallel fetch + progress (no silent hang)."""

from __future__ import annotations

import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from scout.http_client import HttpClient
from scout.jobs_fresh import url_key
from scout.v3_ats import SEEDS, collect_filtered


def _keys(rows):
    out = set()
    for row in rows:
        k = url_key(row.get("url")) or f"{row.get('title')}|{row.get('company')}"
        if k:
            out.add(k)
    return out


def run_with_seeds(seeds, label, out_dir: Path):
    backup = SEEDS.read_text(encoding="utf-8") if SEEDS.exists() else ""
    SEEDS.write_text(json.dumps(seeds, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    cache = ROOT / "out" / "scout" / "v3-ats-slugs.json"
    if cache.exists():
        cache.unlink()
    t0 = time.monotonic()
    print(f"=== ATS arm {label} start ===", flush=True)
    try:
        client = HttpClient(timeout=8, per_host=4)
        rows, meta = collect_filtered(client=client, google=False, workers=16)
    finally:
        SEEDS.write_text(backup, encoding="utf-8")
    keys = _keys(rows)
    print(f"=== ATS arm {label} done jobs={len(rows)} unique={len(keys)} {time.monotonic()-t0:.0f}s ===", flush=True)
    (out_dir / f"ats-arm-{label.lower()}.json").write_text(
        json.dumps({"jobs": rows, "meta": meta, "keys": sorted(keys)}, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    return rows, keys


def main():
    out = ROOT / "out" / "ab" / "iter1"
    out.mkdir(parents=True, exist_ok=True)
    b_seeds = json.loads(SEEDS.read_text(encoding="utf-8"))
    a_path = Path("/tmp/ats_seeds_a.json")
    if not a_path.exists():
        # reconstruct A = current minus known iter1 adds
        adds = {
            "workable": {"frontiers-media", "pavago", "testronic", "pepperstone", "seargin", "intellias"},
            "ashby": {"playson", "trust-wallet"},
            "greenhouse": {"clariticloudinc", "veeva", "kahoot"},
            "lever": {"nordsecurity", "revolut"},
        }
        a_seeds = {k: list(v) for k, v in b_seeds.items()}
        for ats, slugs in adds.items():
            a_seeds[ats] = [s for s in a_seeds.get(ats, []) if s.lower() not in {x.lower() for x in slugs}]
        a_path.write_text(json.dumps(a_seeds, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    else:
        a_seeds = json.loads(a_path.read_text(encoding="utf-8"))

    a_rows, a_keys = run_with_seeds(a_seeds, "A", out)
    b_rows, b_keys = run_with_seeds(b_seeds, "B", out)
    recall = len(a_keys & b_keys) / max(len(a_keys), 1)
    card = {
        "channel": "ats",
        "a": len(a_keys),
        "b": len(b_keys),
        "overlap": len(a_keys & b_keys),
        "a_only": len(a_keys - b_keys),
        "b_only": len(b_keys - a_keys),
        "recall_of_a": round(recall, 4),
        "promote": bool(len(b_keys) >= len(a_keys) and recall >= 0.999),
        "transport": "parallel_workers_16_timeout_8",
        "hang_fix": "was sequential 887 boards silent; now ThreadPool+progress",
    }
    (out / "ats-compare.json").write_text(json.dumps(card, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    (out / "ats-b-jobs.json").write_text(json.dumps(b_rows, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(card, ensure_ascii=False, indent=2), flush=True)
    print("DONE ats fair compare", flush=True)


if __name__ == "__main__":
    main()
