import json
import re
from datetime import datetime, timezone
from pathlib import Path

from scout import board_enrich
from scout.http_client import HttpClient
from scout.job_boards import djinni_qa, dou_qa
from scout.jobs_fresh import OUT, merge
from scout.place_fill import fill
from scout.qa_match import load_role
from scout.v2_linkedin import search
from scout.v2_match import is_software_tester, workplace
from scout.v2_places import country_in, outside_region
from scout.v2_posts import QUERIES, _bing, _google, _keep


PLACES = (
    "Norway", "Israel", "Poland", "Remote", "Germany", "Netherlands",
    "United Kingdom", "Ireland", "Sweden", "Portugal", "Spain",
    "Czech Republic", "Romania", "United Arab Emirates", "Cyprus",
)
BOARDS = (
    ("Himalayas QA", "https://himalayas.app/jobs/qa"),
    ("Working Nomads QA", "https://www.workingnomads.com/jobs?search=qa"),
    ("We Work Remotely QA", "https://weworkremotely.com/remote-jobs/search?term=qa"),
    ("Cyprus Work QA", "https://www.cypruswork.com/jobs/?filter-title=QA"),
    ("InGame Job", "https://cy.ingamejob.com/en/jobs/p/manual-qa-engineer"),
    ("Remote Rocketship QA", "https://www.remoterocketship.com/jobs/qa-engineer/"),
    ("Remote Rocketship Europe QA", "https://www.remoterocketship.com/country/europe/jobs/qa-engineer/"),
    ("Emploive QA remote", "https://emploive.com/jobs/role/qa-engineer/remote"),
    ("Just Join IT testing", "https://justjoin.it/job-offers/all-locations/testing"),
    ("No Fluff Jobs testing", "https://nofluffjobs.com/pl/testing"),
    ("Pracuj QA", "https://www.pracuj.pl/praca/qa;kw"),
    ("Skillshot QA", "https://skillshot.pl/?s=QA"),
    ("Simple Life App", "https://jobs.simple.life/jobs.json"),
    ("Dripify", "https://career.dripify.com/jobs.json"),
    ("Paysend", "https://paysend.teamtailor.com/jobs.json"),
    ("Physitrack", "https://physitrack.teamtailor.com/jobs.json"),
    ("Twin Harbour", "https://twinharbour.teamtailor.com/jobs.json"),
)
FRESH = OUT / "fresh-cycle.json"


def _stamp():
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def _board_url_ok(url, source=""):
    text = (url or "").lower()
    name = (source or "").lower()
    if "remoterocketship" in name or "remoterocketship.com" in text:
        return bool(re.search(r"/company/[^/]+/jobs/[^/?#]+", text) or "/publicjobs/company/" in text)
    if "emploive" in name or "emploive.com" in text:
        return bool(re.search(r"/jobs/\d+/", text))
    return True


def _pack(title, url, company, location, source, remote=False, blurb=""):
    if not is_software_tester(title):
        return None
    if not _board_url_ok(url, source):
        return None
    if board_enrich.should_drop(title, url, source, blurb, location):
        return None
    if outside_region(url, f"{location or ''} {title or ''}"):
        return None
    firm = board_enrich.enrich_company(url, company, title, source, html=blurb)
    mode = "remote" if remote else workplace(title, location)
    geo = country_in(f"{location or ''} {title or ''}")
    if mode == "remote" and not geo:
        geo = "Remote"
    clean_url = (url or "").split("#")[0].split("?")[0]
    if board_enrich.is_rocketship(clean_url, source):
        clean_url = clean_url.replace("/publicjobs/company/", "/company/")
    nice_title = title or ""
    if board_enrich.is_rocketship(clean_url, source) and nice_title and nice_title.lower() == nice_title and "-" not in nice_title:
        pass
    if board_enrich.is_rocketship(clean_url, source) and re.fullmatch(r"[a-z0-9]+(?: [a-z0-9]+){3,}", (nice_title or "").strip()):
        # slug-like title from weak HTML parse — prefer humanized path tail later if needed
        nice_title = re.sub(r"[-_]+", " ", clean_url.rstrip("/").split("/")[-1]).strip()
        nice_title = " ".join(part.capitalize() for part in nice_title.split())
    job = {
        "title": nice_title,
        "url": clean_url,
        "company": firm or "",
        "location": location or "",
        "workplace": mode,
        "kind": "qa",
        "sources": [source],
        "geo": geo or "",
        "foundAt": _stamp(),
    }
    fill(job)
    return job


def _jobs(client, role):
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
        print(json.dumps(card, ensure_ascii=False), flush=True)
    for name, url in BOARDS:
        if url.rstrip("/").endswith(".json") or "teamtailor.com/jobs.json" in url:
            from scout.boards import teamtailor_feed_jobs
            found = teamtailor_feed_jobs(client, url)
            body = ""
            status = 200 if found else 0
        else:
            fetched = client.get(url, limit=400_000, timeout=15)
            from scout.v2_open import _rows
            body = fetched.get("body") or ""
            status = fetched.get("status")
            found = _rows(body, fetched.get("url") or url, name, role)
        report.append({"source": name, "http": status, "qa": len(found)})
        for row in found:
            job_url = row.get("url") or ""
            blurb = board_enrich.card_window(body, job_url) if body else ""
            need_detail = (
                board_enrich.is_rocketship(job_url, name)
                or "skillshot" in name.lower()
                or "skillshot.pl" in (job_url or "").lower()
                or not blurb
            )
            if need_detail and job_url:
                detail = client.get(job_url, limit=220_000, timeout=12)
                blurb = detail.get("body") or blurb or ""
            location = row.get("location") or ""
            if not location and "skillshot.pl" in (job_url or "").lower():
                location = board_enrich.location_from_skillshot(blurb)
            packed = _pack(
                row.get("title"), job_url, row.get("company") or name, location,
                name, blurb=blurb,
            )
            if packed:
                rows.append(packed)
        print(json.dumps(report[-1], ensure_ascii=False), flush=True)
    for place in PLACES:
        found, status = search(client, role, place, "QA", remote=True, start=0)
        report.append({"source": "linkedin", "place": place, "http": status, "qa": len(found)})
        print(json.dumps(report[-1], ensure_ascii=False), flush=True)
        if status in (429, 999):
            break
        for row in found:
            packed = _pack(row.get("title"), row.get("url"), row.get("company"), row.get("location"), "LinkedIn", row.get("workplace") == "remote")
            if packed:
                if row.get("workplace") in ("remote", "hybrid", "onsite"):
                    packed["workplace"] = row["workplace"]
                if row.get("geo"):
                    packed["geo"] = row["geo"]
                rows.append(packed)
    return rows, report


def _feeds(client, role):
    from scout.v2_live import feeds
    found, report = feeds(client, role)
    rows = []
    for row in found:
        packed = _pack(row.get("title"), row.get("url"), row.get("company"), row.get("location"), (row.get("sources") or ["feed"])[0], True)
        if packed:
            rows.append(packed)
    return rows, report


def _posts(client):
    import time
    from scout.role_filter import is_qa_mode, post_queries
    from datetime import date
    today = date.today()
    rows = []
    seen = set()
    report = []
    started = time.monotonic()
    queries = QUERIES if is_qa_mode() else post_queries()[:4]
    for phrase in queries:
        for name, reader in (("google", _google), ("bing", _bing)):
            if time.monotonic() - started > 60:
                return rows, report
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
                    "text": window[:360],
                    "via": name,
                    "foundAt": _stamp(),
                }
                if _keep(row, today):
                    rows.append(row)
    return rows, report


def _publish_posts(rows):
    from scout.author_screen import indian_author
    from scout.fresh import known_skip, _load_posts, _post_key
    from scout.job_identity import load_applications
    from scout.jobs_fresh import load_page
    from scout.v2_page import write_v2
    payload = load_page()
    current = _load_posts()
    known = {_post_key(row) for row in (payload.get("posts") or [])}
    known.update(_post_key(row) for row in current.get("posts") or [])
    applications = load_applications()
    added = []
    from scout.us_place import us_place
    for row in rows:
        if indian_author(row.get("author") or ""):
            continue
        if us_place(row.get("location") or "", row.get("text") or "", row.get("title") or "", row.get("author") or ""):
            continue
        if known_skip(row, known, applications):
            continue
        known.add(_post_key(row))
        added.append(row)
    if added:
        payload["posts"] = added + (payload.get("posts") or [])
        current["posts"] = added + (current.get("posts") or [])
    current["refreshed"] = _stamp()
    current["note"] = f"Посты LinkedIn. Свежий проход добавил {len(added)}. Ищущие работу отсеяны."
    payload["post_note"] = current["note"]
    (OUT / "v2-posts.json").write_text(json.dumps(current, ensure_ascii=False, indent=2), encoding="utf-8")
    write_v2(OUT / "v2.html", payload)
    return added


def run():
    """Primary path = variant B (EU deep search). Legacy A lives in backup/search-variant-a/."""
    from scout.role_filter import role_id
    if role_id() == "delivery_program":
        from scout.full_search import run as full_run
        return full_run()

    from scout import run_control
    from scout.v2_page import load_v2_payload, write_v2

    # A clean checkout has no persisted page for merge()/ATS deduplication.
    if not (OUT / "v2.html").exists():
        write_v2(OUT / "v2.html", load_v2_payload(OUT))

    client = HttpClient(timeout=20, per_host=1)
    role = load_role()
    from scout import search_b

    run_control.publish_progress(channel="aggregators", done=0, label="Агрегаторы + LinkedIn")
    jobs, meta = search_b.collect_jobs(client, role, deep_limit=120)
    boards_n = int(meta.get("boards") or 0)
    linkedin_n = int(meta.get("linkedin") or 0)
    deep_n = int(meta.get("deep_checked") or 0)
    run_control.publish_progress(
        channel="linkedin",
        done=deep_n,
        total=max(deep_n, linkedin_n) or None,
        label=f"LinkedIn · deep {deep_n} / boards {boards_n}",
    )
    job_report = {
        "variant": "B",
        "meta": {k: meta[k] for k in ("boards", "linkedin", "deep_checked", "kept", "dropped") if k in meta},
        "board_report_tail": meta.get("board_report_tail") or [],
        "li_tail": meta.get("li_tail") or [],
    }
    FRESH.write_text(json.dumps({"jobs": jobs, "variant": "B"}, ensure_ascii=False), encoding="utf-8")
    added_jobs = merge()
    run_control.publish_progress(channel="posts", done=0, label="Посты")
    client.progress_channel = "posts"
    posts = search_b.load_cursor_posts()
    post_report = [{"via": "cursor-vld-klv", "posts": len(posts)}]
    if not posts:
        posts, post_report = _posts(client)
    added_posts = _publish_posts(posts)
    run_control.publish_progress(channel="posts", done=len(posts), total=len(posts) or None, label=f"Посты · {len(posts)}")
    from scout.live_check import backfill_workplaces
    from scout.live_check import purge as purge_inactive

    workplace = backfill_workplaces()
    run_control.publish_progress(channel="ats", done=0, total=450, label="Проверка ссылок")
    client.progress_channel = "ats"
    stale = purge_inactive(limit=450, include_linkedin=True, client=client)
    checked = int(stale.get("checked") or 0)
    run_control.publish_progress(channel="ats", done=checked, total=450, label=f"Проверка ссылок · {checked}/450")
    stale["workplace_backfill"] = workplace.get("updated") or 0
    summary = {
        "candidates": len(jobs),
        "added_jobs": len(added_jobs),
        "added_posts": len(added_posts),
        "posts_seen": len(posts),
        "stale_checked": stale.get("checked") or 0,
        "stale_removed": stale.get("removed_jobs") or 0,
        "stale_posts_removed": stale.get("removed_posts") or 0,
        "report": job_report,
        "post_report": post_report,
        "stale": stale,
    }
    (OUT / "cycle-last.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    print(
        json.dumps(
            {
                key: summary[key]
                for key in (
                    "candidates",
                    "added_jobs",
                    "added_posts",
                    "posts_seen",
                    "stale_checked",
                    "stale_removed",
                )
            },
            ensure_ascii=False,
        ),
        flush=True,
    )
    return summary


if __name__ == "__main__":
    run()
