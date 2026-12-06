#!/usr/bin/env python3
"""Isolated A/B search runner. Does not merge into live v2 board."""

from __future__ import annotations

import json
import re
import sys
import time
from datetime import date, datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from scout import board_enrich
from scout.cycle import BOARDS, _feeds, _pack
from scout.http_client import HttpClient
from scout.job_boards import djinni_qa, dou_qa
from scout.jobs_fresh import url_key
from scout.place_gate import decide, verify_remote_html, remote_marker
from scout.qa_match import load_role
from scout.v2_linkedin import search as li_search
from scout.v2_match import is_software_tester, dropped
from scout.v2_open import _rows
from scout.v2_places import country_in
from scout.v2_posts import QUERIES as POST_QUERIES_A, _bing, _google, _keep


AB = ROOT / "out" / "ab"
KNOWN = AB / "known-baseline.json"


def _stamp():
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def snapshot_known():
    AB.mkdir(parents=True, exist_ok=True)
    urls = set()
    from scout.jobs_fresh import load_page

    page = load_page()
    for job in (page.get("jobs") or []) + (page.get("playtests") or []):
        key = url_key(job.get("url"))
        if key:
            urls.add(key)
    for post in page.get("posts") or []:
        key = url_key(post.get("url"))
        if key:
            urls.add(key)
    v3 = ROOT / "out" / "scout" / "v3-jobs.json"
    if v3.exists():
        payload = json.loads(v3.read_text(encoding="utf-8"))
        for job in payload.get("jobs") or []:
            key = url_key(job.get("url"))
            if key:
                urls.add(key)
    marks = ROOT / "data" / "scout" / "board-marks.json"
    if marks.exists():
        payload = json.loads(marks.read_text(encoding="utf-8"))
        for link in payload.get("dismissed_urls") or []:
            key = url_key(link)
            if key:
                urls.add(key)
    data = {"generated": _stamp(), "count": len(urls), "urls": sorted(urls)}
    KNOWN.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return data


def load_known():
    if not KNOWN.exists():
        return set()
    payload = json.loads(KNOWN.read_text(encoding="utf-8"))
    return set(payload.get("urls") or [])


LI_PLACES_A = ("Remote", "Poland", "Germany", "United Kingdom", "United Arab Emirates")
LI_WORDS_A = ("QA",)
LI_PLACES_B = (
    "Poland",
    "Remote",
    "Cyprus",
    "Malta",
    "France",
    "Norway",
    "Germany",
    "United Kingdom",
    "Netherlands",
    "Portugal",
    "Spain",
    "Romania",
    "Czech Republic",
    "Estonia",
    "Lithuania",
    "Ukraine",
    "Georgia",
    "United Arab Emirates",
)
LI_WORDS_B = (
    "QA",
    "Senior QA",
    "Manual QA",
    "Mobile QA",
    "Game Tester",
    "Quality Assurance",
    "Test Engineer",
)
POST_QUERIES_B = (
    "ищем QA",
    '"ищем" тестировщика',
    '"ищем" "senior QA"',
    '"вакансия" QA',
    '"требуется" тестировщик',
    '"открыта вакансия" QA',
    '"в команду" тестировщик',
    '"мы в поиске" QA',
    "шукаємо QA",
    "шукаємо тестувальника",
    '"вакансія" QA',
    '"ми в пошуку" QA',
    '"hiring" "QA engineer"',
    '"hiring" "manual QA"',
    '"we\'re hiring" QA',
    '"we are looking for" "QA engineer"',
    '"looking for" "senior QA"',
    '"join our team" "QA engineer"',
    '"now hiring" QA',
    "#hiring #QA",
    "#qaengineer",
    "#manualqa hiring",
)


def _gate_job(job, arm, client=None):
    if dropped(job.get("title") or ""):
        return None, "title-drop"
    if not is_software_tester(job.get("title") or ""):
        return None, "not-qa"
    job = dict(job)
    if arm == "a":
        return job, ""
    blurb = job.get("blurb") or job.get("text") or ""
    mode = job.get("workplace") or ""
    keep, reason, norm = decide(
        job.get("title") or "",
        job.get("location") or "",
        job.get("geo") or "",
        blurb,
        mode,
        job.get("url") or "",
    )
    if not keep:
        return None, reason
    if norm == "remote" and client and job.get("url"):
        url = job["url"]
        if any(host in url for host in ("linkedin.com/jobs", "smartrecruiters.com", "greenhouse", "ashbyhq", "lever.co")):
            page = client.get(url, limit=220_000, timeout=12)
            body = page.get("body") or ""
            if body:
                if verify_remote_html(body):
                    job["remote_verified"] = True
                elif not remote_marker(blurb, job.get("location") or "", job.get("title") or ""):
                    return None, "remote-page-fail"
    job["workplace"] = norm or job.get("workplace") or "unknown"
    if not job.get("geo"):
        job["geo"] = country_in(f"{job.get('location') or ''} {job.get('title') or ''}") or (
            "Remote" if job["workplace"] == "remote" else ""
        )
    return job, ""


def collect_boards(client, role, arm):
    rows = []
    report = []
    feed_rows, feed_report = _feeds(client, role)
    rows.extend(feed_rows)
    report.extend(feed_report)
    djinni_pages = 2 if arm == "b" else 1
    dou_extra = 2 if arm == "b" else 1
    for name, reader in (
        ("djinni", lambda: djinni_qa(client, role, pages=djinni_pages)),
        ("dou", lambda: dou_qa(client, role, extra_pages=dou_extra)),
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
            need_detail = (
                board_enrich.is_rocketship(job_url, name)
                or "skillshot" in name.lower()
                or "skillshot.pl" in (job_url or "").lower()
                or (arm == "b" and not blurb)
            )
            if need_detail and job_url:
                detail = client.get(job_url, limit=220_000, timeout=12)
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
                packed["blurb"] = (blurb or "")[:1200]
                rows.append(packed)
    return rows, report


def collect_linkedin(client, role, arm):
    rows = []
    report = []
    places = LI_PLACES_B if arm == "b" else LI_PLACES_A
    words = LI_WORDS_B if arm == "b" else LI_WORDS_A
    starts = (0, 25, 50) if arm == "b" else (0, 25)
    for place in places:
        for word in words:
            remotes = (False, True) if arm == "b" and place == "Poland" else (True,)
            if arm == "b" and place == "Poland":
                remotes = (False, True)
            elif arm == "b" and place == "Remote":
                remotes = (True,)
            elif arm == "a":
                remotes = (True,)
            else:
                remotes = (True,)
            for remote in remotes:
                for start in starts:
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
                            rows.append(packed)
                    time.sleep(0.55 if arm == "a" else 0.7)
                    if status in (429, 999):
                        time.sleep(10 if arm == "a" else 14)
                        if arm == "b":
                            continue
                        return rows, report
    return rows, report



def collect_posts_ddg(client, phrases):
    from urllib.parse import quote_plus, unquote
    rows=[]
    seen=set()
    report=[]
    for phrase in phrases:
        q = f'site:linkedin.com/posts {phrase}'
        url = "https://html.duckduckgo.com/html/?q=" + quote_plus(q)
        fetched = client.get(url, limit=400_000, timeout=20)
        body = fetched.get("body") or ""
        urls=[]
        for match in re.finditer(r'uddg=([^&"\']+)|href=\"(https?://[^\"]*linkedin\.com/(?:posts|feed/update)[^\"]*)\"', body):
            raw = unquote(match.group(1) or match.group(2) or "")
            if "linkedin.com" not in raw:
                continue
            key = raw.split("?")[0].rstrip("/")
            if key in seen:
                continue
            seen.add(key)
            urls.append(key)
            rows.append({
                "title": phrase.strip('"'),
                "url": key,
                "author": "",
                "when": "",
                "text": phrase,
                "via": "ddg",
                "foundAt": _stamp(),
                "kind": "post",
            })
        report.append({"via":"ddg","query":phrase,"http":fetched.get("status"),"urls":len(urls)})
        print(json.dumps(report[-1], ensure_ascii=False), flush=True)
        time.sleep(0.35)
    return rows, report

def collect_posts(client, arm):
    today = date.today()
    phrases = POST_QUERIES_B if arm == "b" else tuple(POST_QUERIES_A)[:40]
    rows = []
    seen = set()
    report = []
    for phrase in phrases:
        for name, reader in (("google", _google), ("bing", _bing)):
            fetched, urls = reader(client, phrase)
            report.append({"via": name, "query": phrase, "http": fetched.get("status"), "urls": len(urls)})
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
                    "when": "",
                    "text": window[:500],
                    "via": name,
                    "foundAt": _stamp(),
                    "kind": "post",
                }
                if arm == "b":
                    from scout.post_harvest import _reason

                    why = _reason(row)
                    if why:
                        continue
                if _keep(row, today):
                    rows.append(row)
            time.sleep(0.2)
    if arm == "b":
        extra, extra_report = collect_posts_ddg(client, phrases)
        report.extend(extra_report)
        for row in extra:
            key = (row.get("url") or "").split("?")[0].rstrip("/")
            if key and key not in seen:
                seen.add(key)
                rows.append(row)
    return rows, report


def collect_ats(arm):
    """Collect ATS candidates without rewriting live v3.html."""
    from collections import Counter
    from urllib.parse import urlparse

    from scout.company_suppress import load as load_suppress
    from scout.company_suppress import seed_from_applications
    from scout.job_identity import company_key, title_key
    from scout.v2_places import outside_region
    from scout.v3_ats import (
        ATS,
        _company_from_slug,
        _keep_title,
        _onsite_ok,
        _pack as ats_pack,
        _us_lock,
        _BAD_PLACE,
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
    limit = 0 if arm == "b" else 0
    for ats, label, _ in ATS:
        board_slugs = slugs.get(ats) or []
        if limit:
            board_slugs = board_slugs[:limit]
        raw = 0
        reasons = Counter()
        accepted = []
        for slug in board_slugs:
            rows = fetch_board(client, ats, slug)
            company = _company_from_slug(slug)
            for row in rows:
                raw += 1
                title = row.get("title") or ""
                why = _keep_title(title)
                if why:
                    reasons[why] += 1
                    continue
                location = row.get("location") or ""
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


def run_arm(arm: str):
    assert arm in {"a", "b"}
    known = load_known()
    out = AB / f"arm-{arm}"
    out.mkdir(parents=True, exist_ok=True)
    client = HttpClient(timeout=15, per_host=1)
    role = load_role()
    print(f"=== ARM {arm.upper()} start {_stamp()} ===", flush=True)

    board_rows, board_report = collect_boards(client, role, arm)
    print("boards_raw", len(board_rows), flush=True)
    li_rows, li_report = collect_linkedin(client, role, arm)
    print("linkedin_raw", len(li_rows), flush=True)
    post_rows, post_report = collect_posts(client, arm)
    print("posts_raw", len(post_rows), flush=True)
    ats_rows, ats_stats = collect_ats(arm)
    print("ats_raw", len(ats_rows), flush=True)

    kept_jobs = []
    dropped = []
    seen = set()
    for row in board_rows + li_rows + ats_rows:
        row = dict(row)
        sources = row.get("sources") or []
        if row.get("ats") or row.get("channel") == "ats":
            row["channel"] = "ats"
        elif any("linkedin" in str(s).lower() for s in sources) or "linkedin.com" in (row.get("url") or "").lower():
            row["channel"] = "linkedin"
        else:
            row.setdefault("channel", "boards")
        gated, why = _gate_job(row, arm, client if arm == "b" else None)
        if not gated:
            dropped.append({"title": row.get("title"), "url": row.get("url"), "reason": why})
            continue
        key = url_key(gated.get("url"))
        if not key or key in seen:
            continue
        seen.add(key)
        gated["novel"] = key not in known
        kept_jobs.append(gated)

    kept_posts = []
    seen_p = set()
    for row in post_rows:
        key = url_key(row.get("url"))
        if not key or key in seen_p:
            continue
        seen_p.add(key)
        row = dict(row)
        row["novel"] = key not in known
        if arm == "b":
            ok, why, _ = decide("", "", "", row.get("text") or "", "", row.get("url") or "")
            if not ok and why in {"onsite-outside-pl", "hybrid-outside-pl"}:
                continue
        kept_posts.append(row)

    novel_jobs = [j for j in kept_jobs if j.get("novel")]
    novel_posts = [p for p in kept_posts if p.get("novel")]
    summary = {
        "arm": arm,
        "stamp": _stamp(),
        "known_baseline": len(known),
        "jobs_kept": len(kept_jobs),
        "jobs_novel": len(novel_jobs),
        "posts_kept": len(kept_posts),
        "posts_novel": len(novel_posts),
        "dropped": len(dropped),
        "by_channel": {
            "boards": sum(1 for j in novel_jobs if j.get("channel") == "boards"),
            "linkedin": sum(1 for j in novel_jobs if j.get("channel") == "linkedin"),
            "ats": sum(1 for j in novel_jobs if j.get("channel") == "ats"),
        },
        "workplace_novel": {},
    }
    for j in novel_jobs:
        w = j.get("workplace") or "unknown"
        summary["workplace_novel"][w] = summary["workplace_novel"].get(w, 0) + 1

    (out / "jobs.json").write_text(json.dumps(kept_jobs, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    (out / "jobs-novel.json").write_text(json.dumps(novel_jobs, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    (out / "posts.json").write_text(json.dumps(kept_posts, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    (out / "posts-novel.json").write_text(json.dumps(novel_posts, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    (out / "dropped.json").write_text(json.dumps(dropped[:500], ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    (out / "report.json").write_text(
        json.dumps(
            {
                "summary": summary,
                "boards": board_report,
                "linkedin": li_report,
                "posts": post_report[:80],
                "ats_stats_keys": list((ats_stats or {}).keys())[:20],
            },
            ensure_ascii=False,
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )
    print(json.dumps(summary, ensure_ascii=False, indent=2), flush=True)
    return summary


def compare():
    a = json.loads((AB / "arm-a" / "jobs-novel.json").read_text(encoding="utf-8"))
    b = json.loads((AB / "arm-b" / "jobs-novel.json").read_text(encoding="utf-8"))
    pa = json.loads((AB / "arm-a" / "posts-novel.json").read_text(encoding="utf-8"))
    pb = json.loads((AB / "arm-b" / "posts-novel.json").read_text(encoding="utf-8"))
    sa = {url_key(j.get("url")) for j in a}
    sb = {url_key(j.get("url")) for j in b}
    spa = {url_key(j.get("url")) for j in pa}
    spb = {url_key(j.get("url")) for j in pb}
    result = {
        "jobs": {
            "a": len(sa),
            "b": len(sb),
            "intersection": len(sa & sb),
            "a_only": len(sa - sb),
            "b_only": len(sb - sa),
            "b_minus_a": len(sb) - len(sa),
        },
        "posts": {
            "a": len(spa),
            "b": len(spb),
            "intersection": len(spa & spb),
            "a_only": len(spa - spb),
            "b_only": len(spb - spa),
            "b_minus_a": len(spb) - len(spa),
        },
        "b_only_job_titles": [
            {"title": j.get("title"), "company": j.get("company"), "workplace": j.get("workplace"), "url": j.get("url")}
            for j in b
            if url_key(j.get("url")) in (sb - sa)
        ][:40],
        "a_only_job_titles": [
            {"title": j.get("title"), "company": j.get("company"), "workplace": j.get("workplace"), "url": j.get("url")}
            for j in a
            if url_key(j.get("url")) in (sa - sb)
        ][:40],
    }
    (AB / "compare.json").write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(result, ensure_ascii=False, indent=2), flush=True)
    return result


if __name__ == "__main__":
    cmd = (sys.argv[1] if len(sys.argv) > 1 else "help").lower()
    if cmd == "snapshot":
        data = snapshot_known()
        print(json.dumps({"known": data["count"]}, ensure_ascii=False))
    elif cmd in {"a", "b"}:
        if not KNOWN.exists():
            snapshot_known()
        run_arm(cmd)
    elif cmd == "compare":
        compare()
    else:
        print("usage: ab_search_run.py snapshot|a|b|compare", flush=True)
        sys.exit(2)
