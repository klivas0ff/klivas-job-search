#!/usr/bin/env python3
"""Round 3 A/B: A = legacy collector; B = deep-read + Europe remote + LI posts path + apply discovery.
Isolated from live board merge.
"""

from __future__ import annotations

import json
import re
import sys
import time
from datetime import date, datetime, timezone
from pathlib import Path
from urllib.parse import quote_plus, urlparse

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from scout import board_enrich
from scout.cycle import BOARDS, _feeds, _pack
from scout.http_client import HttpClient
from scout.job_boards import djinni_qa, dou_qa
from scout.jobs_fresh import url_key
from scout.qa_match import load_role
from scout.v2_linkedin import search as li_search
from scout.v2_match import dropped, is_software_tester
from scout.v2_open import _rows
from scout.v2_places import outside_region
from scout.v2_posts import _bing, _keep
from scout.workplace_deep import decide_from_text, extract_apply_destinations


ROUND = ROOT / "out" / "ab" / "round3"
KNOWN = ROOT / "out" / "ab" / "round1" / "known-baseline.json"
POSTS_FILE = ROUND / "cursor-posts.json"

BOARDS_B = BOARDS + (
    ("Remotive QA", "https://remotive.com/remote-jobs/qa"),
    ("RemoteOK QA", "https://remoteok.com/remote-qa-jobs"),
    ("EU Remote Jobs QA", "https://euremotejobs.com/?s=QA"),
    ("Just Join remote", "https://justjoin.it/job-offers/all-locations/testing?workplace=remote"),
    ("No Fluff remote", "https://nofluffjobs.com/pl/testing?criteria=jobWorkingType%3Dfully_remote"),
)

LI_EU = (
    "Poland", "Remote", "Germany", "Netherlands", "Portugal", "Spain",
    "Czech Republic", "Romania", "Cyprus", "Malta", "Ireland", "United Kingdom",
)
LI_WORDS = ("QA", "Manual QA", "Senior QA", "Game Tester")


def _stamp():
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def load_known():
    urls = set(json.loads(KNOWN.read_text(encoding="utf-8")).get("urls") or []) if KNOWN.exists() else set()
    # also applications + board marks if present in baseline already — known covers dismissed
    return urls


def channelize(job):
    sources = job.get("sources") or []
    if job.get("ats") or job.get("channel") == "ats":
        job["channel"] = "ats"
    elif any("linkedin" in str(s).lower() for s in sources) or "linkedin.com" in (job.get("url") or "").lower():
        job["channel"] = "linkedin"
    else:
        job.setdefault("channel", "boards")
    return job


def collect_boards(client, role, boards):
    rows = []
    report = []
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
                rows.append(packed)
    for name, url in boards:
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
                rows.append(packed)
    return rows, report


def collect_linkedin_a(client, role):
    rows, report = [], []
    for place in ("Remote", "Poland", "Germany", "United Kingdom", "United Arab Emirates"):
        found, status = li_search(client, role, place, "QA", remote=True, start=0)
        report.append({"query": f"QA@{place} remote", "http": status, "qa": len(found)})
        print(json.dumps(report[-1], ensure_ascii=False), flush=True)
        for row in found:
            packed = _pack(row.get("title"), row.get("url"), row.get("company"), row.get("location"), "LinkedIn", True)
            if packed:
                if row.get("workplace"):
                    packed["workplace"] = row["workplace"]
                rows.append(packed)
        if status in (429, 999):
            time.sleep(8)
            break
        time.sleep(0.7)
        found2, status2 = li_search(client, role, place, "QA", remote=True, start=25)
        report.append({"query": f"QA@{place} remote p25", "http": status2, "qa": len(found2)})
        for row in found2:
            packed = _pack(row.get("title"), row.get("url"), row.get("company"), row.get("location"), "LinkedIn", True)
            if packed:
                rows.append(packed)
        time.sleep(0.7)
    return rows, report


def collect_linkedin_b(client, role):
    rows, report = [], []
    for place in LI_EU:
        modes = (False, True) if place == "Poland" else (True,)
        for word in LI_WORDS:
            for remote in modes:
                skip = False
                for start in (0, 25):
                    if skip:
                        break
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
                        time.sleep(10)
                        skip = True
                    else:
                        time.sleep(0.85)
    return rows, report


def collect_posts_a(client):
    today = date.today()
    rows, report, seen = [], [], set()
    for phrase in ('"hiring" QA', "ищем QA", "шукаємо QA", '"we\'re hiring" QA'):
        fetched, urls = _bing(client, phrase)
        report.append({"via": "bing", "query": phrase, "http": fetched.get("status"), "urls": len(urls)})
        for url, window in urls:
            key = url.split("?")[0]
            if key in seen:
                continue
            seen.add(key)
            row = {"title": phrase, "url": key, "text": window[:400], "via": "bing", "kind": "post", "foundAt": _stamp()}
            if _keep(row, today):
                rows.append(row)
        time.sleep(0.4)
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
    from collections import Counter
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
        reasons = Counter()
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


def deep_enrich(client, jobs, limit=120):
    """Fetch JD pages for ambiguous/B jobs and apply deep workplace verdict."""
    out = []
    destinations = []
    checked = 0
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
            time.sleep(0.25)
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


def filter_a(job):
    title = job.get("title") or ""
    if dropped(title) or not is_software_tester(title):
        return None, "title"
    if outside_region(job.get("url") or "", f"{job.get('location') or ''} {title}"):
        return None, "outside"
    item = dict(job)
    item.setdefault("workplace", job.get("workplace") or "unknown")
    return item, ""


def filter_b(job):
    title = job.get("title") or ""
    if dropped(title) or not is_software_tester(title):
        return None, "title"
    if job.get("deep_keep") is False:
        return None, job.get("deep_reason") or "deep-reject"
    # Prefer remote Europe / hybrid|onsite Poland; allow unknown only if poland and kept by deep
    mode = job.get("workplace") or "unknown"
    if mode == "remote" and job.get("deep_keep"):
        return dict(job), ""
    if mode in {"hybrid", "onsite"} and job.get("deep_keep"):
        return dict(job), ""
    if mode == "unknown" and job.get("deep_keep"):
        return dict(job), ""
    return None, job.get("deep_reason") or "no-fit"


def run_arm(arm: str, known: set):
    started = _stamp()
    t0 = time.time()
    client = HttpClient(timeout=15, per_host=1)
    role = load_role()
    print(f"=== ARM {arm.upper()} start {started} ===", flush=True)

    if arm == "a":
        boards, br = collect_boards(client, role, BOARDS)
        li, lr = collect_linkedin_a(client, role)
        posts, pr = collect_posts_a(client)
        ats, ar = collect_ats()
        jobs = boards + li + ats
        destinations, deep_checked = [], 0
    else:
        boards, br = collect_boards(client, role, BOARDS_B)
        li, lr = collect_linkedin_b(client, role)
        posts, pr = collect_posts_b()
        ats, ar = collect_ats()
        jobs = boards + li + ats
        jobs, destinations, deep_checked = deep_enrich(client, jobs, limit=140)

    filt = filter_a if arm == "a" else filter_b
    kept, dropped, seen = [], [], set()
    for row in jobs:
        row = channelize(dict(row))
        item, why = filt(row)
        if not item:
            dropped.append({"title": row.get("title"), "url": row.get("url"), "reason": why})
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
        if not key or key in seen_p:
            continue
        seen_p.add(key)
        item = dict(row)
        item["novel"] = (url_key(row.get("url")) or "") not in known
        # light post geo: drop obvious India onsite hiring in B
        if arm == "b":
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
                continue
            if item.get("drop_hint") == "asia":
                continue
        kept_posts.append(item)

    novel = [j for j in kept if j.get("novel")]
    novel_posts = [p for p in kept_posts if p.get("novel")]
    ended = _stamp()
    duration = round(time.time() - t0, 1)
    from collections import Counter
    summary = {
        "arm": arm,
        "started_at": started,
        "ended_at": ended,
        "duration_sec": duration,
        "jobs_kept": len(kept),
        "jobs_novel": len(novel),
        "posts_novel": len(novel_posts),
        "dropped": len(dropped),
        "by_channel": dict(Counter(j.get("channel") or "boards" for j in novel)),
        "workplace_novel": dict(Counter(j.get("workplace") or "unknown" for j in novel)),
        "deep_checked": deep_checked if arm == "b" else 0,
        "apply_destinations": len(destinations) if arm == "b" else 0,
    }
    out = ROUND / f"arm-{arm}"
    out.mkdir(parents=True, exist_ok=True)
    (out / "jobs-novel.json").write_text(json.dumps(novel, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    (out / "posts-novel.json").write_text(json.dumps(novel_posts, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    (out / "report.json").write_text(json.dumps({"summary": summary, "board_report_tail": br[-15:], "li_tail": lr[-20:], "post_report": pr}, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    if arm == "b":
        (out / "apply-destinations.json").write_text(json.dumps(destinations, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        (out / "dropped-sample.json").write_text(json.dumps(dropped[:250], ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(summary, ensure_ascii=False, indent=2), flush=True)
    return summary


def compare(sa, sb):
    a = {url_key(j.get("url")) or f"{j.get('title')}" for j in json.loads((ROUND / "arm-a/jobs-novel.json").read_text())}
    b = {url_key(j.get("url")) or f"{j.get('title')}" for j in json.loads((ROUND / "arm-b/jobs-novel.json").read_text())}
    result = {
        "jobs": {
            "a": len(a), "b": len(b),
            "overlap": len(a & b),
            "a_only": len(a - b),
            "b_only": len(b - a),
            "b_vs_a_pct": round(100 * (len(b) - len(a)) / max(len(a), 1), 1),
        },
        "timings": {
            "a": {"start": sa["started_at"], "end": sa["ended_at"], "sec": sa["duration_sec"]},
            "b": {"start": sb["started_at"], "end": sb["ended_at"], "sec": sb["duration_sec"]},
        },
        "quality": {
            "a": {"workplace": sa.get("workplace_novel"), "channels": sa.get("by_channel"), "posts": sa.get("posts_novel")},
            "b": {"workplace": sb.get("workplace_novel"), "channels": sb.get("by_channel"), "posts": sb.get("posts_novel"), "deep_checked": sb.get("deep_checked"), "apply_destinations": sb.get("apply_destinations")},
        },
    }
    (ROUND / "compare.json").write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(result, ensure_ascii=False, indent=2), flush=True)
    return result


def main():
    ROUND.mkdir(parents=True, exist_ok=True)
    known = load_known()
    print("known", len(known), flush=True)
    # sequential A then B so LI rate limits don't collide; both use same known
    sa = run_arm("a", known)
    sb = run_arm("b", known)
    compare(sa, sb)
    print("DONE round3", flush=True)


if __name__ == "__main__":
    main()
