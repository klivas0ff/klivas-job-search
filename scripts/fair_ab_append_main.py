"""Fair A (legacy) then B (search_b) collect → append-only novel on live board. No purge."""

from __future__ import annotations

import hashlib
import json
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from scout.http_client import HttpClient
from scout.jobs_append import append_novel
from scout.jobs_fresh import url_key
from scout.qa_match import load_role
from scout.v2_page import write_v2, load_v2_payload

OUT = ROOT / "out" / "ab" / "fair-ab-main-2026-11-29"


def _stamp():
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def _sha_board():
    path = ROOT / "out" / "scout" / "v2-data.json"
    return hashlib.sha256(path.read_bytes()).hexdigest() if path.exists() else ""


def _known_urls(payload):
    return {url_key(j.get("url")) for j in (payload.get("jobs") or []) if j.get("url")}


def _collect_a(client, role):
    """Legacy A: backup cycle._jobs (feeds+boards+LI places) — no merge/purge."""
    bak = str(ROOT / "backup" / "search-variant-a")
    sys.path.insert(0, bak)
    import cycle as cycle_a  # noqa: WPS433

    try:
        jobs, _report = cycle_a._jobs(client, role)  # noqa: SLF001
    except Exception as exc:  # noqa: BLE001
        print("A _jobs error", exc, flush=True)
        jobs = []
    while bak in sys.path:
        sys.path.remove(bak)
    if "cycle" in sys.modules and getattr(sys.modules["cycle"], "__file__", "").startswith(bak):
        del sys.modules["cycle"]
    clean = []
    for j in jobs or []:
        if not isinstance(j, dict):
            continue
        row = dict(j)
        row.setdefault("channel", "boards")
        row["via"] = "fair-A"
        src = [s for s in (row.get("sources") or []) if s]
        if "fair-A" not in src:
            src.append("fair-A")
        row["sources"] = src or ["fair-A"]
        clean.append(row)
    return clean


def _collect_b(client, role):
    from scout import search_b

    jobs, meta = search_b.collect_jobs(client, role, deep_limit=80)
    for j in jobs:
        j.setdefault("via", "fair-B")
        src = list(j.get("sources") or [])
        if "fair-B" not in src:
            src.append("fair-B")
        j["sources"] = src
    return jobs, meta


def _novel(jobs, known):
    out = []
    seen = set()
    for job in jobs:
        key = url_key(job.get("url"))
        if not key or key in known or key in seen:
            continue
        seen.add(key)
        out.append(job)
    return out


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    sha0 = _sha_board()
    live = load_v2_payload(ROOT / "out" / "scout")
    known = _known_urls(live)
    live_n = len(live.get("jobs") or [])
    role = load_role()
    client = HttpClient(timeout=12, per_host=6)

    t0 = time.monotonic()
    print("=== A collect start ===", flush=True)
    a_jobs = _collect_a(client, role)
    a_novel = _novel(a_jobs, known)
    a_sec = round(time.monotonic() - t0, 1)
    (OUT / "arm-a-jobs.json").write_text(json.dumps(a_jobs, ensure_ascii=False, indent=2), encoding="utf-8")
    (OUT / "arm-a-novel.json").write_text(json.dumps(a_novel, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"=== A done raw={len(a_jobs)} novel={len(a_novel)} {a_sec}s ===", flush=True)

    t1 = time.monotonic()
    print("=== B collect start ===", flush=True)
    b_jobs, b_meta = _collect_b(client, role)
    b_novel = _novel(b_jobs, known)
    a_keys = {url_key(j.get("url")) for j in a_novel}
    b_only = [j for j in b_novel if url_key(j.get("url")) not in a_keys]
    b_sec = round(time.monotonic() - t1, 1)
    (OUT / "arm-b-jobs.json").write_text(json.dumps(b_jobs, ensure_ascii=False, indent=2), encoding="utf-8")
    (OUT / "arm-b-novel.json").write_text(json.dumps(b_novel, ensure_ascii=False, indent=2), encoding="utf-8")
    (OUT / "arm-b-meta.json").write_text(json.dumps(b_meta, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"=== B done raw={len(b_jobs)} novel={len(b_novel)} b_only_vs_a={len(b_only)} {b_sec}s ===", flush=True)

    # append union novel (B first so fair-B source visible; then A-only)
    b_keys = {url_key(j.get("url")) for j in b_novel}
    a_only = [j for j in a_novel if url_key(j.get("url")) not in b_keys]
    to_add = b_novel + a_only
    for j in to_add:
        j["foundAt"] = _stamp()
    result = append_novel(to_add)
    sha1 = _sha_board()

    summary = {
        "generated": _stamp(),
        "live_jobs_before": live_n,
        "sha_before": sha0,
        "sha_after": sha1,
        "purged": 0,
        "A": {"raw": len(a_jobs), "novel_vs_live": len(a_novel), "seconds": a_sec},
        "B": {
            "raw": len(b_jobs),
            "novel_vs_live": len(b_novel),
            "only_vs_A": len(b_only),
            "seconds": b_sec,
            "meta": b_meta,
        },
        "append": result,
        "b_only_titles": [j.get("title") for j in b_only[:30]],
        "a_only_titles": [j.get("title") for j in a_only[:30]],
    }
    (OUT / "SUMMARY.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(summary, ensure_ascii=False, indent=2), flush=True)
    return summary


if __name__ == "__main__":
    main()
