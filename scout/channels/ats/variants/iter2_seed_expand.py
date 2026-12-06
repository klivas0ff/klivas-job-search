"""Iter2 challenger: expanded ATS seeds (apply-dest + EU probes). Uses parallel collect_filtered."""

from __future__ import annotations

import json
from pathlib import Path

from scout.channels.contract import ChannelContext, ChannelResult
from scout.http_client import HttpClient

ROOT = Path(__file__).resolve().parents[4]
SEEDS_B = ROOT / "out" / "ab" / "iter2" / "seeds-b.json"
SEEDS = ROOT / "data" / "scout" / "v3_ats_seeds.json"


def collect(ctx: ChannelContext) -> ChannelResult:
    from scout.v3_ats import collect_filtered

    backup = SEEDS.read_text(encoding="utf-8") if SEEDS.exists() else ""
    try:
        if SEEDS_B.exists():
            SEEDS.write_text(SEEDS_B.read_text(encoding="utf-8"), encoding="utf-8")
        client = ctx.client or HttpClient(timeout=8, per_host=4)
        jobs, meta = collect_filtered(client=client, google=False, workers=16, frozen_known=ctx.frozen_known)
    finally:
        if backup:
            SEEDS.write_text(backup, encoding="utf-8")
    kept, unknown = [], []
    for job in jobs:
        if (job.get("workplace") or "unknown") == "unknown":
            unknown.append(job)
        else:
            kept.append(job)
    return ChannelResult(
        jobs=kept,
        unknown=unknown,
        report=[{"variant": "iter2_seed_expand", "slugs": meta.get("slugs")}],
        meta={"raw": len(kept) + len(unknown), "slugs": meta.get("slugs") or {}},
    )
