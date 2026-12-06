"""DEFAULT_A linkedin jobs — guest HTTP matrix via search_b.collect_linkedin."""

from __future__ import annotations

from scout.channels.contract import ChannelContext, ChannelResult
from scout.http_client import HttpClient
from scout.qa_match import load_role
from scout.search_b import collect_linkedin


def collect(ctx: ChannelContext) -> ChannelResult:
    client = ctx.client or HttpClient(timeout=15, per_host=1)
    role = ctx.role or load_role()
    rows, report = collect_linkedin(client, role)
    known, unknown = [], []
    for row in rows:
        row = dict(row)
        row["channel"] = "linkedin"
        if (row.get("workplace") or "unknown") == "unknown":
            unknown.append(row)
        else:
            known.append(row)
    return ChannelResult(
        jobs=known,
        unknown=unknown,
        report=report or [],
        meta={"transport": "guest_http", "raw": len(rows)},
    )
