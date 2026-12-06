"""DEFAULT_A boards — thin facade over scout.search_b.collect_boards (parity)."""

from __future__ import annotations

from scout.channels.contract import ChannelContext, ChannelResult
from scout.http_client import HttpClient
from scout.qa_match import load_role
from scout.search_b import collect_boards


def collect(ctx: ChannelContext) -> ChannelResult:
    client = ctx.client or HttpClient(timeout=15, per_host=1)
    role = ctx.role or load_role()
    rows, report = collect_boards(client, role)
    known, unknown, dropped = [], [], []
    for row in rows:
        row = dict(row)
        row["channel"] = "boards"
        wp = row.get("workplace") or "unknown"
        if wp == "unknown":
            unknown.append(row)
        else:
            known.append(row)
    return ChannelResult(jobs=known, unknown=unknown, dropped=dropped, report=report or [], meta={"raw": len(rows)})
