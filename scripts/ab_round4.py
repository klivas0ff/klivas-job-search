#!/usr/bin/env python3
"""Round 4: B-only expansion — geo fixes + new boards + Cursor posts + paced LI.
Compare against Round3 B baseline (quality: remote + hybrid_PL).
"""

from __future__ import annotations

import json
import sys
import time
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from scout import board_enrich
from scout.boards_extra import remoteyeah_qa, seed_direct_urls, sponsorapply_qa, workable_slug_qa
from scout.cycle import BOARDS, _feeds, _pack
from scout.http_client import HttpClient
from scout.job_boards import djinni_qa, dou_qa
from scout.jobs_fresh import url_key
from scout.qa_match import load_role
from scout.v2_linkedin import search as li_search
from scout.v2_match import dropped, is_software_tester
from scout.v2_open import _rows
from scout.workplace_deep import decide_from_text, extract_apply_destinations

ROUND = ROOT / "out" / "ab" / "round4"
ROUND3 = ROOT / "out" / "ab" / "round3"
KNOWN = ROOT / "out" / "ab" / "round1" / "known-baseline.json"
POSTS_FILE = ROUND / "cursor-posts.json"

BOARDS_B = BOARDS + (
    ("Remotive QA", "https://remotive.com/remote-jobs/qa"),
    ("RemoteOK QA", "https://remoteok.com/remote-qa-jobs"),
    ("EU Remote Jobs QA", "https://euremotejobs.com/?s=QA"),
    ("Just Join remote", "https://justjoin.it/job-offers/all-locations/testing?workplace=remote"),
    ("No Fluff remote", "https://nofluffjobs.com/pl/testing?criteria=jobWorkingType%3Dfully_remote"),
    ("Landing.jobs QA remote", "https://landing.jobs/jobs/for/qa/remote"),
)

LI_EU = (
    "Poland", "Remote", "Germany", "Netherlands", "Portugal", "Spain",
    "Czech Republic", "Romania", "Ireland", "United Kingdom",
)
LI_WORDS = ("QA", "Manual QA", "Senior QA", "Game Tester")

SEED_URLS = (
    ("Frontiers Senior QE", "https://apply.workable.com/frontiers-media/"),
    ("Viber Automation QA", "https://careers.viber.com/"),
    ("Renesas Staff QA RY", "https://remoteyeah.com/jobs/remote-staff-qa-engineer-renesas-electronics"),
)


def _stamp():
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def load_known():
    return set(json.loads(KNOWN.read_text(encoding="utf-8")).get("urls") or []) if KNOWN.exists() else set()


def channelize(job):
    sources = job.get("sources") or []
    if job.get("ats") or job.get("channel") == "ats":
        job["channel"] = "ats"
    elif any("linkedin" in str(s).lower() for s in sources) or "linkedin.com" in (job.get("url") or "").lower():
        job["channel"] = "linkedin"
    else:
        job.setdefault("channel", "boards")
    return job


def collect_boards(client, role):
    rows, report = [], []
    feed_rows, feed_report = _feeds(client, role)
    rows.extend(feed_rows)
    report.extend(feed_report)
    for name, reader in (
        ("djinni", lambda: djinni_qa(client, role, pages=1)),
        ("dou", lambda: dou_qa(client, role, extra_pages=1)),
    ):
        found, card = reader()
        report.append(card)
        for row in found:
            packed = _pack(row.get("title"), row.get("url"), row.get("company"), row.get("location"), name, row.get("remote"))
            if packed:
                packed["needs_deep"] = True
                rows.append(packed)

    for name, url in BOARDS_B:
        if url.rstrip("/").endswith(".json") or "teamtailor.com/jobs.json" in url:
            from scout.boards import teamtailor_feed_jobs
            found = teamtailor_feed_jobs(client, url)
            body, status = "", (200 if found else 0)
        else:
            fetched = client.get(url, limit=400_000, timeout=15)
            body, status = fetched.get("body") or "", fetched.get("status")
            found = _rows(body, fetched.get("url") or url, name, role)
        report.append({"source": name, "http": status, "qa": len(found)})
        print(json.dumps(report[-1], ensure_ascii=False), flush=True)
        for row in found:
            job_url = row.get("url") or ""
            blurb = board_enrich.card_window(body, job_url) if body else ""
            if job_url and (not blurb or "skillshot" in name.lower() or board_enrich.is_rocketship(job_url, name)):
                detail = client.get(job_url, limit=200_000, timeout=12)
                blurb = detail.get("body") or blurb or ""
            location = row.get("location") or ""
            if not location and "skillshot.pl" in job_url.lower():
                location = board_enrich.location_from_skillshot(blurb)
            packed = _pack(row.get("title"), job_url, row.get("company") or name, location, name, blurb=blurb)
            if packed:
                packed["blurb"] = (blurb or "")[:4000]
                packed["needs_deep"] = True
                rows.append(packed)

    for collector in (remoteyeah_qa, sponsorapply_qa):
        extra, card = collector(client)
        report.append(card)
        print(json.dumps(card, ensure_ascii=False), flush=True)
        rows.extend(extra)

    for slug, label in (("testronic", "Testronic"), ("pepperstone", "Pepperstone")):
        extra, card = workable_slug_qa(client, slug, label)
        report.append(card)
        print(json.dumps(card, ensure_ascii=False), flush=True)
        rows.extend(extra)

    seeded, seed_rep = seed_direct_urls(client, SEED_URLS)
    report.extend(seed_rep)
    for card in seed_rep:
        print(json.dumps(card, ensure_ascii=False), flush=True)
    rows.extend(seeded)
    return rows, report


def collect_linkedin_b(client, role):
    rows, report = [], []
    consecutive_429 = 0
    for place in LI_EU:
        modes = (False, True) if place == "Poland" else (True,)
        for word in LI_WORDS:
            for remote in modes:
                starts = (0, 25) if place == "Poland" else (0,)
                for start in starts:
                    found, status = li_search(client, role, place, word, remote=remote, start=start)
                    label = f"{word}@{place}" + (" remote" if remote else "") + (f" p{start}" if start else "")
                    report.append({"query": label, "http": status, "qa": len(found)})
                    print(json.dumps(report[-1], ensure_ascii=False), flush=True)
                    for row in found:
                        packed = _pack(row.get("title"), row.get("url"), row.get("company"), row.get("location"), "LinkedIn", remote)
                        if packed:
                            if row.get("workplace"):
                                packed["workplace"] = row["workplace"]
                            packed["needs_deep"] = True
                            rows.append(packed)
                    if status in (429, 999):
                        consecutive_429 += 1
                        wait = min(45, 12 + consecutive_429 * 6)
                        print(json.dumps({"backoff_sec": wait, "after": label}, ensure_ascii=False), flush=True)
                        time.sleep(wait)
                        break
                    consecutive_429 = max(0, consecutive_429 - 1)
                    time.sleep(1.1)
    return rows, report


def collect_posts_b():
    rows = []
    if POSTS_FILE.exists():
        payload = json.loads(POSTS_FILE.read_text(encoding="utf-8"))
        for row in payload.get("posts") or []:
            item = dict(row)
            item["via"] = "cursor-vld-klv"
            item["kind"] = "post"
            item.setdefault("foundAt", _stamp())
            rows.append(item)
    return rows, [{"via": "cursor-vld-klv", "posts": len(rows)}]


def collect_ats():
    from collections import Counter as C
    from scout.company_suppress import load as load_suppress, seed_from_applications
    from scout.job_identity import company_key, title_key
    from scout.v2_places import outside_region
    from scout.v3_ats import (
        ATS, _BAD_PLACE, _company_from_slug, _keep_title, _onsite_ok,
        _pack as ats_pack, _us_lock, already, collect_slugs, fetch_board, load_marked,
    )
    client = HttpClient(timeout=12, per_host=2)
    slugs, _ = collect_slugs(client, google=False)
    seed_from_applications()
    suppress = load_suppress()
    urls, names, applications = load_marked()
    kept, stats = [], {}
    for ats, label, _ in ATS:
        reasons = C()
        accepted = []
        raw = 0
        for slug in slugs.get(ats) or []:
            for row in fetch_board(client, ats, slug):
                raw += 1
                title = row.get("title") or ""
                why = _keep_title(title)
                if why:
                    reasons[why] += 1
                    continue
                location = row.get("location") or ""
                company = _company_from_slug(slug)
                place_blob = f"{location} {title} {company}"
                if _us_lock(location, title, company) or _BAD_PLACE.search(place_blob) or outside_region(row.get("url") or "", place_blob):
                    reasons["geo"] += 1
                    continue
                firm = (row.get("company") or "").strip() or company
                job = ats_pack(ats, label, firm, row)
                if not _onsite_ok(job):
                    reasons["onsite"] += 1
                    continue
                if already(job, urls, names, applications, suppress):
                    reasons["dup"] += 1
                    continue
                key = url_key(job["url"])
                if key:
                    urls.add(key)
                firm_k, role_k = company_key(job["company"]), title_key(job["title"])
                if firm_k and role_k:
                    names.add((firm_k, role_k))
                job["channel"] = "ats"
                job["needs_deep"] = True
                accepted.append(job)
        stats[ats] = {"raw": raw, "kept": len(accepted), "dropped": dict(reasons)}
        kept.extend(accepted)
    return kept, stats


def deep_enrich(client, jobs, limit=160):
    out, destinations, checked = [], [], 0
    for job in jobs:
        item = dict(job)
        need = item.pop("needs_deep", False) or (item.get("workplace") in ("", None, "unknown"))
        html = item.get("blurb") or ""
        if need and item.get("url") and checked < limit:
            page = client.get(item["url"], limit=280_000, timeout=12)
            if page.get("status") == 200:
                html = page.get("body") or html
                checked += 1
                for dest in extract_apply_destinations(html):
                    destinations.append({"from": item.get("url"), "to": dest, "title": item.get("title")})
            time.sleep(0.2)
        verdict = decide_from_text(
            item.get("title") or "",
            item.get("location") or "",
            html,
            item.get("workplace") or "",
        )
        item["workplace"] = verdict.workplace
        item["deep_keep"] = verdict.keep
        item["deep_reason"] = verdict.reason
        item["deep_confidence"] = round(verdict.confidence, 3)
        item["europe_fit"] = verdict.europe_fit
        item["deep_evidence"] = verdict.evidence
        if html and not item.get("blurb"):
            item["blurb"] = html[:2000]
        out.append(item)
    return out, destinations, checked


def filter_b(job):
    title = job.get("title") or ""
    if dropped(title) or not is_software_tester(title):
        return None, "title"
    if job.get("deep_keep") is False:
        return None, job.get("deep_reason") or "deep-reject"
    mode = job.get("workplace") or "unknown"
    if mode in {"remote", "hybrid", "onsite", "unknown"} and job.get("deep_keep"):
        return dict(job), ""
    return None, job.get("deep_reason") or "no-fit"


def post_keep(item):
    text = (item.get("text") or "").lower()
    asia = any(x in text for x in (
        "india", "bangalore", "bengaluru", "indonesia", "jakarta",
        "philippines", "pakistan", "vietnam", "ernakulam", "ahmedabad", "wfo",
    ))
    eu_ok = any(x in text for x in (
        "poland", "warsaw", "europe", "eu,", "eu ", "romania", "germany",
        "netherlands", "remote (eu", "cet", "cest",
    ))
    if asia and not eu_ok:
        return False
    if item.get("drop_hint") == "asia":
        return False
    return True


def quality_bucket(jobs):
    remote = sum(1 for j in jobs if j.get("workplace") == "remote")
    hybrid = sum(1 for j in jobs if j.get("workplace") == "hybrid")
    onsite = sum(1 for j in jobs if j.get("workplace") == "onsite")
    unknown = sum(1 for j in jobs if j.get("workplace") == "unknown")
    target = remote + hybrid
    return {"remote": remote, "hybrid": hybrid, "onsite": onsite, "unknown": unknown, "remote_plus_hybrid": target}


def rescore_round3_b():
    path = ROUND3 / "arm-b" / "jobs-novel.json"
    if not path.exists():
        return None
    jobs = json.loads(path.read_text(encoding="utf-8"))
    kept = []
    for job in jobs:
        verdict = decide_from_text(
            job.get("title") or "",
            job.get("location") or "",
            job.get("blurb") or "",
            job.get("workplace") or "",
        )
        if not verdict.keep:
            continue
        item = dict(job)
        item["workplace"] = verdict.workplace
        item["deep_keep"] = True
        item["deep_reason"] = verdict.reason
        kept.append(item)
    return {"novel": len(kept), "quality": quality_bucket(kept), "workplace": dict(Counter(j.get("workplace") for j in kept))}


def run_b(known: set):
    started = _stamp()
    t0 = time.time()
    client = HttpClient(timeout=15, per_host=1)
    role = load_role()
    print(f"=== ARM B start {started} ===", flush=True)
    boards, br = collect_boards(client, role)
    li, lr = collect_linkedin_b(client, role)
    posts, pr = collect_posts_b()
    ats, ar = collect_ats()
    jobs = boards + li + ats
    print(json.dumps({"stage": "pre-deep", "boards": len(boards), "li": len(li), "ats": len(ats)}, ensure_ascii=False), flush=True)
    jobs, destinations, deep_checked = deep_enrich(client, jobs, limit=160)

    kept, dropped_rows, seen = [], [], set()
    for row in jobs:
        row = channelize(dict(row))
        item, why = filter_b(row)
        if not item:
            dropped_rows.append({"title": row.get("title"), "url": row.get("url"), "reason": why})
            continue
        key = url_key(item.get("url")) or f"{item.get('title')}|{item.get('company')}"
        if key in seen:
            continue
        seen.add(key)
        item["novel"] = key not in known
        kept.append(item)

    kept_posts, seen_p = [], set()
    for row in posts:
        key = url_key(row.get("url")) or (row.get("text") or "")[:80]
        if not key or key in seen_p or not post_keep(row):
            continue
        seen_p.add(key)
        item = dict(row)
        item["novel"] = (url_key(row.get("url")) or "") not in known
        kept_posts.append(item)

    novel = [j for j in kept if j.get("novel")]
    novel_posts = [p for p in kept_posts if p.get("novel")]
    q = quality_bucket(novel)
    summary = {
        "arm": "b",
        "started_at": started,
        "ended_at": _stamp(),
        "duration_sec": round(time.time() - t0, 1),
        "jobs_kept": len(kept),
        "jobs_novel": len(novel),
        "posts_novel": len(novel_posts),
        "dropped": len(dropped_rows),
        "by_channel": dict(Counter(j.get("channel") or "boards" for j in novel)),
        "workplace_novel": dict(Counter(j.get("workplace") or "unknown" for j in novel)),
        "quality": q,
        "deep_checked": deep_checked,
        "apply_destinations": len(destinations),
        "ats_stats": {k: v.get("kept") for k, v in (ar or {}).items()} if isinstance(ar, dict) else {},
    }
    out = ROUND / "arm-b"
    out.mkdir(parents=True, exist_ok=True)
    (out / "jobs-novel.json").write_text(json.dumps(novel, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    (out / "posts-novel.json").write_text(json.dumps(novel_posts, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    (out / "apply-destinations.json").write_text(json.dumps(destinations, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    (out / "dropped-sample.json").write_text(json.dumps(dropped_rows[:300], ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    (out / "report.json").write_text(
        json.dumps({"summary": summary, "board_report_tail": br[-20:], "li_tail": lr[-25:], "post_report": pr}, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    print(json.dumps(summary, ensure_ascii=False, indent=2), flush=True)
    return summary, novel


def compare(sb, novel):
    r3 = rescore_round3_b()
    r3_raw = None
    r3_path = ROUND3 / "arm-b" / "jobs-novel.json"
    if r3_path.exists():
        r3_jobs = json.loads(r3_path.read_text(encoding="utf-8"))
        r3_raw = {"novel": len(r3_jobs), "quality": quality_bucket(r3_jobs)}
    b_keys = {url_key(j.get("url")) or j.get("title") for j in novel}
    r3_keys = set()
    if r3_path.exists():
        r3_keys = {url_key(j.get("url")) or j.get("title") for j in json.loads(r3_path.read_text())}
    q4 = sb.get("quality") or {}
    q3 = (r3 or {}).get("quality") or {}
    target4 = q4.get("remote_plus_hybrid") or 0
    target3 = q3.get("remote_plus_hybrid") or 0
    result = {
        "round4_b": {
            "novel": sb.get("jobs_novel"),
            "posts": sb.get("posts_novel"),
            "quality": q4,
            "channels": sb.get("by_channel"),
            "deep_checked": sb.get("deep_checked"),
            "apply_destinations": sb.get("apply_destinations"),
            "duration_sec": sb.get("duration_sec"),
        },
        "round3_b_raw": r3_raw,
        "round3_b_rescored": r3,
        "delta_vs_r3_rescored": {
            "novel_pct": round(100 * (sb.get("jobs_novel", 0) - (r3 or {}).get("novel", 0)) / max((r3 or {}).get("novel", 1), 1), 1),
            "remote_plus_hybrid_pct": round(100 * (target4 - target3) / max(target3, 1), 1),
            "remote_plus_hybrid_abs": target4 - target3,
        },
        "overlap_r3": len(b_keys & r3_keys),
        "only_r4": len(b_keys - r3_keys),
        "only_r3": len(r3_keys - b_keys),
        "success_gate": "pass" if target4 >= target3 * 1.15 or (target3 == 0 and target4 > 0) else "review",
    }
    (ROUND / "compare.json").write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(result, ensure_ascii=False, indent=2), flush=True)
    return result


def main():
    ROUND.mkdir(parents=True, exist_ok=True)
    known = load_known()
    print("known", len(known), flush=True)
    sb, novel = run_b(known)
    compare(sb, novel)
    print("DONE round4", flush=True)


if __name__ == "__main__":
    main()
