"""Primary search path (variant B): EU LinkedIn matrix, expanded boards, deep workplace."""

from __future__ import annotations

import json
import re
import time
from datetime import datetime, timezone
from pathlib import Path

from scout import board_enrich
from scout.boards_extra import arbeitnow_api_qa, nofluff_qa, remoteyeah_qa, seed_direct_urls, sponsorapply_qa, workable_slug_qa, wttj_company_jobs
from scout.cycle import BOARDS, _feeds, _pack
from scout.http_client import HttpClient
from scout.job_boards import djinni_qa, dou_qa
from scout.pipeline.queries import BASE_LI_WORDS, EXTENSION_LI_WORDS
from scout.qa_match import load_role
from scout.v2_linkedin import search as li_search
from scout.v2_match import dropped, is_software_tester
from scout.v2_open import _rows
from scout.workplace_deep import decide_from_text, extract_apply_destinations

ROOT = Path(__file__).resolve().parents[1]
POSTS_FILE = ROOT / "out" / "ab" / "iter5" / "cursor-posts.json"

BOARDS_B = BOARDS + (
    ("Remotive QA", "https://remotive.com/remote-jobs/qa"),
    ("RemoteOK QA", "https://remoteok.com/remote-qa-jobs"),
    ("EU Remote Jobs QA", "https://euremotejobs.com/?s=QA"),
    ("Just Join remote", "https://justjoin.it/job-offers/all-locations/testing?workplace=remote"),
    ("No Fluff remote", "https://nofluffjobs.com/pl/testing?criteria=jobWorkingType%3Dfully_remote"),
    ("Landing.jobs QA remote", "https://landing.jobs/jobs/for/qa/remote"),
    ("WTTJ Flosum", "https://www.welcometothejungle.com/en/companies/flosum/jobs"),
    ("GR8 Tech vacancies", "https://gr8.tech/vacancies/"),
    ("LeoVegas Group careers", "https://www.leovegasgroup.com/careers/"),
    ("PlayStation careers", "https://careers.playstation.com/"),
    ("Keywords Studios careers", "https://www.keywordsstudios.com/en/careers/browse-careers/"),
)

LI_EU = (
    "Norway", "Israel", "Poland", "Remote", "Germany", "Netherlands",
    "Portugal", "Spain", "Czech Republic", "Romania", "Ireland", "United Kingdom",
    "Sweden", "Denmark", "Finland", "Switzerland", "Austria", "Belgium",
    "France", "Cyprus", "Ukraine", "Estonia", "Latvia", "Lithuania",
    "Italy", "Greece", "Malta", "Luxembourg", "Georgia",
    "United Arab Emirates", "United States", "Canada",
)
def _li_words():
    try:
        from scout.role_filter import linkedin_words

        return linkedin_words()
    except Exception:
        return BASE_LI_WORDS + tuple(w for w in EXTENSION_LI_WORDS if w in ("Manual QA", "Game Tester"))


LI_WORDS = BASE_LI_WORDS + tuple(w for w in EXTENSION_LI_WORDS if w in ("Manual QA", "Game Tester"))
LI_PRIORITY = ("Norway", "Israel", "Poland")

_AGG_COMPANY = re.compile(
    r"^(remotive|remoteok|eu remote jobs|landing\.jobs|sponsorapply|remoteyeah|himalayas|"
    r"working nomads|we work remotely|cyprus work|emploive)\b",
    re.I,
)


def _stamp():
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def _clean_title(title: str) -> str:
    text = re.sub(r"<[^>]+>", "", title or "")
    return re.sub(r"\s+", " ", text).strip()


def collect_boards(client, role):
    from scout.role_filter import is_qa_mode

    rows, report = [], []
    feed_rows, feed_report = _feeds(client, role)
    rows.extend(feed_rows)
    report.extend(feed_report)
    if not is_qa_mode():
        # The legacy catalog and extra collectors point at QA-only categories.
        # PM feeds and the role-aware LinkedIn/ATS channels have their own queries.
        return rows, report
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
    for collector in (remoteyeah_qa, sponsorapply_qa, nofluff_qa, arbeitnow_api_qa):
        extra, card = collector(client)
        report.append(card)
        print(json.dumps(card, ensure_ascii=False), flush=True)
        rows.extend(extra)
    for slug, label in (("testronic", "Testronic"), ("flosum", "Flosum"),):
        extra, card = workable_slug_qa(client, slug, label)
        report.append(card)
        print(json.dumps(card, ensure_ascii=False), flush=True)
        rows.extend(extra)
    for slug, label in (("flosum", "Flosum"),):
        extra, card = wttj_company_jobs(client, slug, label)
        report.append(card)
        print(json.dumps(card, ensure_ascii=False), flush=True)
        rows.extend(extra)
    return rows, report


def collect_linkedin(client, role, places=None, words=None):
    # words default follows active role pack (QA or PM)
    rows, report = [], []
    consecutive_429 = 0
    throttled = 0
    started = time.monotonic()
    places = tuple(places) if places else LI_EU
    words = tuple(words) if words else _li_words()
    ordered = [p for p in LI_PRIORITY if p in places] + [p for p in places if p not in LI_PRIORITY]
    for place in ordered:
        priority = place in LI_PRIORITY
        # priority: remote + all (covers hybrid/onsite); others: remote first, then all
        modes = ((True, None), (False, None), (False, "hybrid"), (False, "onsite")) if priority else ((True, None), (False, None))
        place_words = words if priority else words[:2]
        starts = (0, 25) if priority else (0,)
        for word in place_words:
            stop_place = False
            for remote, workplace in modes:
                for start in starts:
                    # Guest search must not hold up every other source for hours.
                    if time.monotonic() - started > 120:
                        report.append({"stop_reason": "time_budget", "seconds": 120})
                        return rows, report
                    found, status = li_search(
                        client, role, place, word, remote=remote, start=start, workplace=workplace,
                    )
                    mode_label = workplace or ("remote" if remote else "all")
                    label = f"{word}@{place} {mode_label}" + (f" p{start}" if start else "")
                    report.append({"query": label, "http": status, "qa": len(found), "place": place})
                    print(json.dumps(report[-1], ensure_ascii=False), flush=True)
                    for row in found:
                        packed = _pack(
                            row.get("title"), row.get("url"), row.get("company"),
                            row.get("location"), "LinkedIn", remote or workplace == "remote",
                        )
                        if packed:
                            if row.get("workplace"):
                                packed["workplace"] = row["workplace"]
                            if row.get("geo"):
                                packed["geo"] = row["geo"]
                            packed["needs_deep"] = True
                            rows.append(packed)
                    if status in (429, 999):
                        throttled += 1
                        if throttled >= 2:
                            report.append({"stop_reason": "rate_limited", "http": status})
                            return rows, report
                        consecutive_429 += 1
                        wait = 5
                        time.sleep(wait)
                        stop_place = True
                        break
                    consecutive_429 = max(0, consecutive_429 - 1)
                    time.sleep(1.4 if priority else 1.1)
                if stop_place:
                    break
            if stop_place and consecutive_429 >= 3:
                break
        if consecutive_429 >= 5:
            break
    return rows, report


def deep_enrich(client, jobs, limit=120):
    out, destinations, checked = [], [], 0
    for job in jobs:
        item = dict(job)
        need = item.pop("needs_deep", False) or (item.get("workplace") in ("", None, "unknown"))
        html = item.get("blurb") or ""
        if need and item.get("url") and checked < limit:
            checked += 1
            page = client.get(item["url"], limit=280_000, timeout=12)
            if page.get("status") == 200:
                html = page.get("body") or html
                for dest in extract_apply_destinations(html):
                    destinations.append({"from": item.get("url"), "to": dest, "title": item.get("title")})
            time.sleep(0.2)
        verdict = decide_from_text(
            item.get("title") or "",
            item.get("location") or "",
            html,
            item.get("workplace") or "",
        )
        item["title"] = _clean_title(item.get("title") or "")
        item["workplace"] = verdict.workplace
        item["deep_keep"] = verdict.keep
        item["deep_reason"] = verdict.reason
        item["deep_confidence"] = round(verdict.confidence, 3)
        item["europe_fit"] = verdict.europe_fit
        if html and not item.get("blurb"):
            item["blurb"] = html[:2000]
        out.append(item)
    return out, destinations, checked


def filter_keep(job):
    title = _clean_title(job.get("title") or "")
    if dropped(title) or not is_software_tester(title):
        return None
    if job.get("deep_keep") is False:
        return None
    company = (job.get("company") or "").strip()
    if _AGG_COMPANY.search(company):
        return None
    item = dict(job)
    item["title"] = title
    try:
        from scout.role_filter import job_kind_label

        item["kind"] = job_kind_label()
    except Exception:
        item["kind"] = "qa"
    item["foundAt"] = _stamp()
    item.pop("blurb", None)
    item.pop("needs_deep", None)
    item.pop("deep_evidence", None)
    return item


def collect_jobs(client=None, role=None, deep_limit=120, include_ats=True):
    client = client or HttpClient(timeout=15, per_host=1)
    role = role or load_role()
    from scout.channels.contract import ChannelContext
    from scout.channels import boards as ch_boards
    from scout.channels import linkedin as ch_linkedin
    from scout.channels import ats as ch_ats

    home = ROOT / "out" / "ab" / "live-home"
    home.mkdir(parents=True, exist_ok=True)
    ctx = ChannelContext(home=home, role=role, client=client)
    client.progress_channel = "aggregators"
    b_res = ch_boards.collect(ctx)
    client.progress_channel = "linkedin"
    li_res = ch_linkedin.collect(ctx)
    boards = b_res.jobs + b_res.unknown
    li = li_res.jobs + li_res.unknown
    br, lr = b_res.report, li_res.report
    ats_rows = []
    if include_ats:
        client.progress_channel = "ats"
        a_res = ch_ats.collect(ctx)
        ats_rows = a_res.jobs + a_res.unknown
    jobs = boards + li + ats_rows
    from scout.role_filter import is_qa_mode
    client.progress_channel = "linkedin"
    from scout.run_control import publish_progress
    publish_progress(channel="linkedin", done=0, label="Проверка найденных вакансий")
    jobs, destinations, deep_checked = deep_enrich(client, jobs, limit=deep_limit if is_qa_mode() else min(deep_limit, 8))
    kept, report_drop = [], 0
    seen = set()
    for row in jobs:
        item = filter_keep(row)
        if not item:
            # keep unknown for manual review when deep_keep True
            if row.get("deep_keep") and (row.get("workplace") or "unknown") == "unknown":
                item = dict(row)
                item["title"] = _clean_title(item.get("title") or "")
                item["kind"] = "qa"
                item["foundAt"] = _stamp()
                item.pop("blurb", None)
            else:
                report_drop += 1
                continue
        key = (item.get("url") or "").split("?")[0].rstrip("/").lower()
        if not key or key in seen:
            continue
        seen.add(key)
        kept.append(item)
    meta = {
        "boards": len(boards),
        "linkedin": len(li),
        "ats": len(ats_rows),
        "deep_checked": deep_checked,
        "apply_destinations": len(destinations),
        "dropped": report_drop,
        "kept": len(kept),
        "board_report_tail": br[-12:],
        "li_tail": lr[-12:],
        "channels": "scout.channels.*",
    }
    return kept, meta


def _post_open_url(row):
    """Prefer real post URLs. Never invent LinkedIn search links as if they were posts."""
    url = (row.get("url") or "").strip()
    if url.startswith("linkedin-post://") or not url:
        return "", True
    if "linkedin.com/search/results/content" in url:
        return "", True
    return url, False


def _post_asia_blocked(row):
    from scout.author_screen import indian_author

    text = f"{row.get('text') or ''} {row.get('title') or ''} {row.get('location') or ''}".lower()
    author = row.get("author") or ""
    if row.get("drop_hint") == "asia":
        return True
    if indian_author(author):
        return True
    asia = any(
        x in text
        for x in (
            "india", "indonesia", "bangalore", "bengaluru", "ahmedabad", "pune", "mumbai",
            "noida", "hyderabad", "gurugram", "gurgaon", "chennai", "delhi", "kolkata",
            "philippines", "pakistan", "lahore", "karachi", "nigeria", "lagos",
        )
    )
    if not asia:
        return False
    # Mention of Poland/Europe must not rescue an India-targeted post.
    india_lock = any(x in text for x in ("india", "bangalore", "bengaluru", "pune", "mumbai", "noida", "hyderabad", "gurugram", "chennai"))
    if india_lock:
        return True
    return True


def load_cursor_posts():
    if not POSTS_FILE.exists():
        return []
    payload = json.loads(POSTS_FILE.read_text(encoding="utf-8"))
    rows = []
    for row in payload.get("posts") or []:
        if _post_asia_blocked(row):
            continue
        item = dict(row)
        open_url, missing = _post_open_url(item)
        if missing:
            item["url_original"] = item.get("url") or ""
            item["url_missing"] = True
            item["url"] = ""
        else:
            item["url"] = open_url
        item["via"] = item.get("via") or "cursor-vld-klv"
        item["foundAt"] = _stamp()
        rows.append(item)
    return rows
