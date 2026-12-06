#!/usr/bin/env python3
"""Fair AB/C round 2: one shared harvest, three filters, isolated from live board."""

from __future__ import annotations

import json
import re
import sys
import time
from datetime import date, datetime, timezone
from pathlib import Path
from urllib.parse import quote_plus, unquote, urlparse

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from scout import board_enrich
from scout.cycle import BOARDS, _feeds, _pack
from scout.http_client import HttpClient
from scout.job_boards import djinni_qa, dou_qa
from scout.jobs_fresh import url_key
from scout.place_gate import decide, remote_marker, poland_blob
from scout.qa_match import load_role
from scout.v2_linkedin import search as li_search
from scout.v2_match import dropped, is_software_tester
from scout.v2_open import _rows
from scout.v2_places import country_in, outside_region
from scout.v2_posts import _bing, _keep
from scout.workplace_infer import infer


ROUND = ROOT / "out" / "ab" / "round2"
KNOWN = ROOT / "out" / "ab" / "round1" / "known-baseline.json"
CURSOR_HARVEST = ROOT / "out" / "ab" / "round1" / "chrome-li" / "harvest.json"

# Compact shared matrix — same for everyone; paced to limit 429; target <20 min harvest
LI_PLACES = ("Poland", "Remote", "Cyprus", "Malta", "Germany", "United Kingdom")
LI_WORDS = ("QA", "Manual QA", "Senior QA", "Game Tester")
LI_STARTS = (0, 25)
POST_QUERIES = (
    "ищем QA",
    "шукаємо QA",
    '"hiring" "QA engineer"',
    '"we\'re hiring" QA',
    '"вакансия" QA',
    "шукаємо тестувальника",
    "#hiring #QA",
    '"looking for" "senior QA"',
)
SLEEP = 0.9
SLEEP_429 = 9.0


def _stamp():
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def _now():
    return time.time()


def load_known():
    if not KNOWN.exists():
        return set()
    return set(json.loads(KNOWN.read_text(encoding="utf-8")).get("urls") or [])


def collect_boards(client, role):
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
            packed = _pack(
                row.get("title"),
                row.get("url"),
                row.get("company"),
                row.get("location"),
                name,
                row.get("remote"),
            )
            if packed:
                rows.append(packed)
    for name, url in BOARDS:
        if url.rstrip("/").endswith(".json") or "teamtailor.com/jobs.json" in url:
            from scout.boards import teamtailor_feed_jobs

            found = teamtailor_feed_jobs(client, url)
            body, status = "", (200 if found else 0)
        else:
            fetched = client.get(url, limit=400_000, timeout=15)
            body, status = fetched.get("body") or "", fetched.get("status")
            found = _rows(body, fetched.get("url") or url, name, role)
        report.append({"source": name, "http": status, "qa": len(found)})
        for row in found:
            job_url = row.get("url") or ""
            blurb = board_enrich.card_window(body, job_url) if body else ""
            if (board_enrich.is_rocketship(job_url, name) or "skillshot" in name.lower() or not blurb) and job_url:
                detail = client.get(job_url, limit=180_000, timeout=12)
                blurb = detail.get("body") or blurb or ""
            location = row.get("location") or ""
            if not location and "skillshot.pl" in (job_url or "").lower():
                location = board_enrich.location_from_skillshot(blurb)
            packed = _pack(
                row.get("title"),
                job_url,
                row.get("company") or name,
                location,
                name,
                blurb=blurb,
            )
            if packed:
                packed["blurb"] = (blurb or "")[:1500]
                rows.append(packed)
        print(json.dumps(report[-1], ensure_ascii=False), flush=True)
    return rows, report


def collect_linkedin(client, role):
    rows = []
    report = []
    for place in LI_PLACES:
        remotes = (False, True) if place == "Poland" else (True,)
        for word in LI_WORDS:
            for remote in remotes:
                skip_rest = False
                for start in LI_STARTS:
                    if skip_rest:
                        break
                    found, status = li_search(client, role, place, word, remote=remote, start=start)
                    label = f"{word}@{place}" + (" remote" if remote else "") + (f" p{start}" if start else "")
                    report.append({"query": label, "http": status, "qa": len(found)})
                    print(json.dumps(report[-1], ensure_ascii=False), flush=True)
                    for row in found:
                        packed = _pack(
                            row.get("title"),
                            row.get("url"),
                            row.get("company"),
                            row.get("location"),
                            "LinkedIn",
                            row.get("workplace") == "remote",
                        )
                        if packed:
                            if row.get("workplace") in ("remote", "hybrid", "onsite"):
                                packed["workplace"] = row["workplace"]
                            if row.get("geo"):
                                packed["geo"] = row["geo"]
                            packed["channel"] = "linkedin"
                            rows.append(packed)
                    if status in (429, 999):
                        time.sleep(SLEEP_429)
                        skip_rest = True
                    else:
                        time.sleep(SLEEP)
    return rows, report


def collect_posts(client):
    today = date.today()
    rows = []
    seen = set()
    report = []
    for phrase in POST_QUERIES:
        fetched, urls = _bing(client, phrase)
        report.append({"via": "bing", "query": phrase, "http": fetched.get("status"), "urls": len(urls)})
        print(json.dumps(report[-1], ensure_ascii=False), flush=True)
        for url, window in urls:
            key = url.split("?")[0].rstrip("/")
            if key in seen:
                continue
            seen.add(key)
            row = {
                "title": phrase.strip('"'),
                "url": key,
                "author": "",
                "text": window[:500],
                "via": "bing",
                "kind": "post",
                "foundAt": _stamp(),
            }
            if _keep(row, today):
                rows.append(row)
        q = "site:linkedin.com/posts " + phrase
        ddg = client.get("https://html.duckduckgo.com/html/?q=" + quote_plus(q), limit=300_000, timeout=15)
        body = ddg.get("body") or ""
        n = 0
        for match in re.finditer(
            r"uddg=([^&\"']+)|href=\"(https?://[^\"]*linkedin\.com/(?:posts|feed/update)[^\"]*)\"",
            body,
        ):
            raw = unquote(match.group(1) or match.group(2) or "")
            if "linkedin.com" not in raw:
                continue
            key = raw.split("?")[0].rstrip("/")
            if key in seen:
                continue
            seen.add(key)
            n += 1
            rows.append(
                {
                    "title": phrase.strip('"'),
                    "url": key,
                    "author": "",
                    "text": phrase,
                    "via": "ddg",
                    "kind": "post",
                    "foundAt": _stamp(),
                }
            )
        report.append({"via": "ddg", "query": phrase, "http": ddg.get("status"), "urls": n})
        print(json.dumps(report[-1], ensure_ascii=False), flush=True)
        time.sleep(SLEEP)
    if CURSOR_HARVEST.exists():
        payload = json.loads(CURSOR_HARVEST.read_text(encoding="utf-8"))
        added = 0
        for row in payload.get("posts") or []:
            key = url_key(row.get("url") or "") or (row.get("text") or "")[:60]
            if not key or key in seen:
                continue
            seen.add(key)
            item = dict(row)
            item["via"] = "cursor-vld-klv"
            item["kind"] = "post"
            item.setdefault("foundAt", _stamp())
            rows.append(item)
            added += 1
        for row in payload.get("jobs") or []:
            # jobs from cursor harvest fold into job raw later
            pass
        report.append({"via": "cursor-vld-klv", "posts": added})
        print(json.dumps(report[-1], ensure_ascii=False), flush=True)
    return rows, report


def collect_ats():
    from collections import Counter

    from scout.company_suppress import load as load_suppress
    from scout.company_suppress import seed_from_applications
    from scout.job_identity import company_key, title_key
    from scout.v3_ats import (
        ATS,
        _BAD_PLACE,
        _company_from_slug,
        _keep_title,
        _onsite_ok,
        _pack as ats_pack,
        _us_lock,
        already,
        collect_slugs,
        fetch_board,
        load_marked,
    )

    client = HttpClient(timeout=12, per_host=2)
    slugs, _ = collect_slugs(client, google=False)
    seed_from_applications()
    suppress = load_suppress()
    urls, names, applications = load_marked()
    kept = []
    stats = {}
    for ats, label, _ in ATS:
        board_slugs = slugs.get(ats) or []
        raw = 0
        reasons = Counter()
        accepted = []
        for slug in board_slugs:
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
                if _us_lock(location, title, company):
                    reasons["us-location"] += 1
                    continue
                if _BAD_PLACE.search(place_blob) or outside_region(row.get("url") or "", place_blob):
                    reasons["outside-region"] += 1
                    continue
                firm = (row.get("company") or "").strip() or company
                job = ats_pack(ats, label, firm, row)
                if ats == "ashby":
                    parts = urlparse(row.get("url") or "").path.strip("/").split("/")
                    if parts:
                        job["company"] = _company_from_slug(parts[0]) or parts[0].replace("-", " ").title()
                if not _onsite_ok(job):
                    reasons["onsite-outside-pl"] += 1
                    continue
                dup = already(job, urls, names, applications, suppress)
                if dup:
                    reasons[dup] += 1
                    continue
                key = url_key(job["url"])
                if key:
                    urls.add(key)
                firm_k = company_key(job["company"])
                role_k = title_key(job["title"])
                if firm_k and role_k:
                    names.add((firm_k, role_k))
                job["channel"] = "ats"
                accepted.append(job)
        stats[ats] = {"raw": raw, "kept": len(accepted), "dropped": dict(reasons)}
        kept.extend(accepted)
    return kept, stats


def harvest():
    ROUND.mkdir(parents=True, exist_ok=True)
    started = _stamp()
    t0 = _now()
    client = HttpClient(timeout=15, per_host=1)
    role = load_role()
    print("=== SHARED HARVEST start", started, "===", flush=True)
    boards, board_report = collect_boards(client, role)
    print("boards_raw", len(boards), flush=True)
    linkedin, li_report = collect_linkedin(client, role)
    print("linkedin_raw", len(linkedin), flush=True)
    posts, post_report = collect_posts(client)
    print("posts_raw", len(posts), flush=True)
    ats, ats_stats = collect_ats()
    print("ats_raw", len(ats), flush=True)

    cursor_jobs = []
    if CURSOR_HARVEST.exists():
        payload = json.loads(CURSOR_HARVEST.read_text(encoding="utf-8"))
        for row in payload.get("jobs") or []:
            item = dict(row)
            item["channel"] = "linkedin"
            item["via"] = "cursor-vld-klv"
            cursor_jobs.append(item)

    jobs = []
    seen = set()
    for row in boards + linkedin + ats + cursor_jobs:
        row = dict(row)
        sources = row.get("sources") or []
        if row.get("ats") or row.get("channel") == "ats":
            row["channel"] = "ats"
        elif any("linkedin" in str(s).lower() for s in sources) or "linkedin.com" in (row.get("url") or "").lower() or row.get("via") == "cursor-vld-klv":
            row["channel"] = "linkedin"
        else:
            row.setdefault("channel", "boards")
        key = url_key(row.get("url")) or f"{row.get('title')}|{row.get('company')}"
        if key in seen:
            continue
        seen.add(key)
        jobs.append(row)

    ended = _stamp()
    duration = round(_now() - t0, 1)
    raw = {
        "started_at": started,
        "ended_at": ended,
        "duration_sec": duration,
        "jobs": jobs,
        "posts": posts,
        "meta": {
            "boards": len(boards),
            "linkedin_http": len(linkedin),
            "cursor_jobs": len(cursor_jobs),
            "ats": len(ats),
            "posts": len(posts),
            "unique_jobs": len(jobs),
            "board_report": board_report[-20:],
            "li_report_tail": li_report[-30:],
            "post_report": post_report,
            "ats_stats_keys": list(ats_stats.keys()),
            "http_200": sum(1 for r in li_report if r.get("http") == 200),
            "http_429": sum(1 for r in li_report if r.get("http") == 429),
        },
    }
    (ROUND / "raw.json").write_text(json.dumps(raw, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"harvest_jobs": len(jobs), "harvest_posts": len(posts), "duration_sec": duration}, ensure_ascii=False), flush=True)
    return raw


def filter_a(job):
    title = job.get("title") or ""
    if dropped(title) or not is_software_tester(title):
        return None, "title"
    place = f"{job.get('location') or ''} {job.get('title') or ''} {job.get('geo') or ''}"
    if outside_region(job.get("url") or "", place):
        return None, "outside"
    item = dict(job)
    item.setdefault("workplace", job.get("workplace") or "unknown")
    return item, ""


def filter_c(job):
    item, why = filter_a(job)
    if not item:
        return None, why
    mode = infer(
        item.get("title") or "",
        item.get("location") or "",
        item.get("geo") or "",
        item.get("blurb") or item.get("text") or "",
    )
    if mode != "unknown":
        item["workplace"] = mode
    elif (item.get("workplace") or "unknown") == "unknown":
        item["workplace"] = "unknown"
    return item, ""


def filter_b(job):
    title = job.get("title") or ""
    if dropped(title) or not is_software_tester(title):
        return None, "title"
    blurb = job.get("blurb") or job.get("text") or ""
    keep, reason, norm = decide(
        title,
        job.get("location") or "",
        job.get("geo") or "",
        blurb,
        job.get("workplace") or "",
        job.get("url") or "",
    )
    if not keep:
        return None, reason
    if norm in ("", "unknown"):
        # product rule for B: no grey workplace
        if poland_blob(title, job.get("location") or "", job.get("geo") or "", blurb):
            if remote_marker(blurb, job.get("location") or ""):
                norm = "remote"
            else:
                return None, "unknown-workplace"
        elif remote_marker(blurb, job.get("location") or "", title):
            norm = "remote"
        else:
            return None, "unknown-workplace"
    item = dict(job)
    item["workplace"] = norm
    if not item.get("geo"):
        item["geo"] = country_in(f"{item.get('location') or ''} {title}") or (
            "Remote" if norm == "remote" else ("Poland" if poland_blob(item.get("location") or "") else "")
        )
    return item, ""


FILTERS = {"a": filter_a, "b": filter_b, "c": filter_c}


def run_arm(arm: str, raw: dict, known: set):
    started = _stamp()
    t0 = _now()
    fn = FILTERS[arm]
    kept_jobs = []
    dropped = []
    seen = set()
    for row in raw.get("jobs") or []:
        gated, why = fn(row)
        if not gated:
            dropped.append({"title": row.get("title"), "url": row.get("url"), "reason": why})
            continue
        key = url_key(gated.get("url")) or f"{gated.get('title')}|{gated.get('company')}"
        if key in seen:
            continue
        seen.add(key)
        gated["novel"] = key not in known
        kept_jobs.append(gated)

    kept_posts = []
    seen_p = set()
    for row in raw.get("posts") or []:
        text = row.get("text") or ""
        if arm == "b":
            ok, why, _ = decide("", "", "", text, "", row.get("url") or "")
            if not ok and why in {"onsite-outside-pl", "hybrid-outside-pl", "remote-unverified"}:
                if "india" in text.lower() or "ernakulam" in text.lower():
                    continue
                if why != "remote-unverified":
                    continue
        key = url_key(row.get("url")) or (text[:80])
        if key in seen_p:
            continue
        seen_p.add(key)
        item = dict(row)
        item["novel"] = (url_key(row.get("url")) or "") not in known
        kept_posts.append(item)

    novel_jobs = [j for j in kept_jobs if j.get("novel")]
    novel_posts = [p for p in kept_posts if p.get("novel")]
    ended = _stamp()
    duration = round(_now() - t0, 3)
    workplace = {}
    channels = {}
    for j in novel_jobs:
        w = j.get("workplace") or "unknown"
        workplace[w] = workplace.get(w, 0) + 1
        c = j.get("channel") or "boards"
        channels[c] = channels.get(c, 0) + 1
    summary = {
        "arm": arm,
        "started_at": started,
        "ended_at": ended,
        "duration_sec": duration,
        "known_baseline": len(known),
        "jobs_kept": len(kept_jobs),
        "jobs_novel": len(novel_jobs),
        "posts_kept": len(kept_posts),
        "posts_novel": len(novel_posts),
        "dropped": len(dropped),
        "by_channel": channels,
        "workplace_novel": workplace,
        "unknown_novel": workplace.get("unknown", 0),
    }
    out = ROUND / f"arm-{arm}"
    out.mkdir(parents=True, exist_ok=True)
    (out / "jobs.json").write_text(json.dumps(kept_jobs, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    (out / "jobs-novel.json").write_text(json.dumps(novel_jobs, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    (out / "posts-novel.json").write_text(json.dumps(novel_posts, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    (out / "dropped-sample.json").write_text(json.dumps(dropped[:300], ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    (out / "report.json").write_text(json.dumps({"summary": summary}, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(summary, ensure_ascii=False, indent=2), flush=True)
    return summary


def compare(summaries):
    sets = {}
    for arm in ("a", "b", "c"):
        rows = json.loads((ROUND / f"arm-{arm}" / "jobs-novel.json").read_text(encoding="utf-8"))
        sets[arm] = {url_key(j.get("url")) or f"{j.get('title')}|{j.get('company')}" for j in rows}
    result = {
        "jobs": {
            arm: {
                "novel": len(sets[arm]),
                "only_vs_a": len(sets[arm] - sets["a"]) if arm != "a" else None,
                "only_vs_b": len(sets[arm] - sets["b"]) if arm != "b" else None,
            }
            for arm in ("a", "b", "c")
        },
        "overlap_ab": len(sets["a"] & sets["b"]),
        "a_only": len(sets["a"] - sets["b"]),
        "b_only": len(sets["b"] - sets["a"]),
        "c_only_vs_a": len(sets["c"] - sets["a"]),
        "timings": {s["arm"]: {"started_at": s["started_at"], "ended_at": s["ended_at"], "duration_sec": s["duration_sec"]} for s in summaries},
        "quality": {
            s["arm"]: {
                "unknown_novel": s.get("unknown_novel"),
                "workplace_novel": s.get("workplace_novel"),
                "by_channel": s.get("by_channel"),
            }
            for s in summaries
        },
    }
    (ROUND / "compare.json").write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(result, ensure_ascii=False, indent=2), flush=True)
    return result


def main():
    known = load_known()
    print("known_baseline", len(known), flush=True)
    raw_path = ROUND / "raw.json"
    if "--reuse-raw" in sys.argv and raw_path.exists():
        raw = json.loads(raw_path.read_text(encoding="utf-8"))
        print("reusing raw", raw.get("duration_sec"), "sec", flush=True)
    else:
        raw = harvest()
    summaries = []
    for arm in ("a", "b", "c"):
        summaries.append(run_arm(arm, raw, known))
    harvest_timing = {
        "started_at": raw.get("started_at"),
        "ended_at": raw.get("ended_at"),
        "duration_sec": raw.get("duration_sec"),
        "meta": raw.get("meta"),
    }
    (ROUND / "harvest-timing.json").write_text(json.dumps(harvest_timing, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    compare(summaries)
    analysis = {
        "fairness": "Same raw harvest for A/B/C; only filters differ",
        "posts_note": "Harness posts via Bing/DDG; Cursor VLD KLV posts/jobs from round1 harvest folded into raw if present",
        "workplace_unknown": "A may keep unknown; B drops unknown unless PL/remote resolved; C infers when possible",
        "harvest_timing": harvest_timing,
        "arms": summaries,
    }
    (ROUND / "ANALYSIS.json").write_text(json.dumps(analysis, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print("DONE round2", flush=True)


if __name__ == "__main__":
    main()
