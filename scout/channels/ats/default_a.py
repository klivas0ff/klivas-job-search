"""DEFAULT_A ATS — parallel v3 board crawl (google=False)."""

from __future__ import annotations

from scout.channels.contract import ChannelContext, ChannelResult
from scout.http_client import HttpClient


def collect(ctx: ChannelContext) -> ChannelResult:
    from scout.role_filter import is_qa_mode
    if not is_qa_mode():
        from scout.pm_ats import collect as collect_pm
        return collect_pm()

    from scout.v3_ats import collect_filtered

    client = ctx.client or HttpClient(timeout=8, per_host=4)
    jobs, meta = collect_filtered(
        client=client,
        google=False,
        workers=16,
        frozen_known=ctx.frozen_known,
    )
    kept, unknown = [], []
    for job in jobs:
        if (job.get("workplace") or "unknown") == "unknown":
            unknown.append(job)
        else:
            kept.append(job)
    report = meta.get("report") or {}
    return ChannelResult(
        jobs=kept,
        unknown=unknown,
        report=[report] if isinstance(report, dict) else (report or []),
        meta={"raw": len(kept) + len(unknown), "slugs": meta.get("slugs") or {}},
    )
