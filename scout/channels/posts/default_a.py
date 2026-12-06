"""DEFAULT_A posts — load Cursor VLD KLV harvest file (search_b.load_cursor_posts)."""

from __future__ import annotations

from pathlib import Path

from scout.channels.contract import ChannelContext, ChannelResult
from scout import search_b


def collect(ctx: ChannelContext) -> ChannelResult:
    posts_path = (ctx.budget or {}).get("posts_file")
    if posts_path:
        search_b.POSTS_FILE = Path(posts_path)
    rows = search_b.load_cursor_posts()
    jobs = []
    for row in rows:
        item = dict(row)
        item["channel"] = "posts"
        item["kind"] = "post"
        jobs.append(item)
    return ChannelResult(
        jobs=jobs,
        report=[{"via": "cursor-vld-klv", "posts": len(jobs)}],
        meta={"transport": "vld_klv_file", "raw": len(jobs)},
    )
