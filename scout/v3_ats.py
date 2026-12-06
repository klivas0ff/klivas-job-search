import json
import re
import time
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import quote_plus, unquote, urlparse

from scout.boards import (
    ashby_jobs,
    bamboohr_jobs,
    breezy_jobs,
    elevato_board_jobs,
    greenhouse_jobs,
    join_jobs,
    lever_jobs,
    personio_jobs,
    pinpoint_board_jobs,
    recruitee_jobs,
    smartrecruiters_jobs,
    softgarden_jobs,
    teamtailor_jobs,
    workable_jobs,
)
from scout.http_client import HttpClient
from scout.job_identity import company_key, load_applications, same_company, same_role, title_key
from scout.jobs_fresh import load_page, url_key
from scout.us_place import us_place
from scout.v2_match import is_software_tester, level_out, workplace
from scout.v2_places import country_in, outside_region


OUT = Path(__file__).resolve().parents[1] / "out" / "scout"
SEEDS = Path(__file__).resolve().parents[1] / "data" / "scout" / "v3_ats_seeds.json"
MARKED = OUT / "v3-marked.json"

ATS = (
    ("greenhouse", "Greenhouse", greenhouse_jobs),
    ("ashby", "Ashby", ashby_jobs),
    ("lever", "Lever", lever_jobs),
    ("workable", "Workable", workable_jobs),
    ("bamboohr", "BambooHR", bamboohr_jobs),
    ("smartrecruiters", "SmartRecruiters", smartrecruiters_jobs),
    ("teamtailor", "Teamtailor", teamtailor_jobs),
    ("personio", "Personio", personio_jobs),
    ("recruitee", "Recruitee", recruitee_jobs),
    ("softgarden", "Softgarden", softgarden_jobs),
    ("elevato", "Elevato", elevato_board_jobs),
    ("pinpoint", "Pinpoint", pinpoint_board_jobs),
    ("join", "Join", join_jobs),
    ("breezy", "Breezy", breezy_jobs),
)

_AUTO_TITLE = re.compile(
    r"automation|automated|(?<![a-z])aqa(?![a-z])|(?<![a-z])sdet(?![a-z])|"
    r"software development engineer in test|development engineer in test|automatyz",
    re.I,
)
_BAD_PLACE = re.compile(
    r"\b(latin america|latam|hong kong|taiwan|taipei|philippines|manila|vietnam|"
    r"indonesia|jakarta|thailand|bangkok|singapore|malaysia|australia|"
    r"mexico|brazil|argentina|colombia|chile|peru|guadalajara|"
    r"pakistan|india|bangladesh|egypt|nigeria|kenya|south africa|"
    r"saudi arabia|makkah|riyadh|jeddah|belarus|minsk)\b",
    re.I,
)
_FALSE_QA = re.compile(
    r"test infra|backend \(test|software engineer.{0,40}\btest\b|frontend engineer.{0,40}\btest\b",
    re.I,
)
_QA_EXTRA = re.compile(
    r"\bqa\b.{0,24}\b(lead|engineer|analyst|manager|specialist|tester)\b|"
    r"\b(lead|engineer|analyst|manager|specialist|tester)\b.{0,24}\bqa\b|"
    r"performance qa|tech qa|manual qa|mobile qa|quality assurance|"
    r"\btest lead\b|\btesting lead\b|\bhead of qa\b|\bhead of quality\b|"
    r"\bsoftware tester\b|\bgame tester\b|\bqa testing\b",
    re.I,
)
_NON_EN = re.compile(
    r"\b(qualität|qualitaet|mitarbeiter|entwickler|praktikum|aushilfe|abteilung|"
    r"ingenie|fachinformat|lager|verkauf|buchhalt|verwaltung|"
    r"инженер|тестировщик|вакансія|інженер)\b|"
    r"\binżynier\b|\btester(?:a|em)?\b.*\b(?:jakości|oprogramowania)\b|"
    r"testeur.?euse|"
    r"(?<![a-z])(?:japanese|japonais|korean|vietnamese|indonesian|mandarin|cantonese|"
    r"italien|polonais|portugais|turc|arabic|hindi)(?![a-z])|"
    r"locali[sz]ation|(?<![a-z])lqa(?![a-z])",
    re.I,
)
_SLUG_RE = {
    "greenhouse": re.compile(
        r"(?:boards(?:-api)?(?:\.eu)?\.greenhouse\.io|job-boards(?:\.eu)?\.greenhouse\.io)/([a-z0-9-]+)",
        re.I,
    ),
    "lever": re.compile(r"(?:jobs|api)\.lever\.co/([a-z0-9-]+)", re.I),
    "ashby": re.compile(r"jobs\.ashbyhq\.com/([A-Za-z0-9_-]+)/", re.I),
    "workable": re.compile(r"apply\.workable\.com/([a-z0-9-]+)(?:/|$)", re.I),
    "bamboohr": re.compile(r"([a-z0-9-]+)\.bamboohr\.com", re.I),
    "smartrecruiters": re.compile(
        r"(?:jobs|api)\.smartrecruiters\.com/(?:v1/companies/)?([A-Za-z0-9_-]+)",
        re.I,
    ),
    "teamtailor": re.compile(r"([a-z0-9-]+)\.teamtailor\.com", re.I),
    "recruitee": re.compile(r"([a-z0-9-]+)\.recruitee\.com", re.I),
    "personio": re.compile(r"([a-z0-9-]+)\.jobs\.personio\.(?:com|de)", re.I),
    "softgarden": re.compile(r"([a-z0-9-]+)\.career\.softgarden\.(?:de|io)|([a-z0-9-]+)\.softgarden\.io", re.I),
    "elevato": re.compile(r"([a-z0-9-]+)\.elevato\.net", re.I),
    "pinpoint": re.compile(r"([a-z0-9-]+)\.pinpointhq\.com", re.I),
    "join": re.compile(r"join\.com/companies/([A-Za-z0-9_-]+)", re.I),
    "breezy": re.compile(r"([a-z0-9-]+)\.breezy\.hr", re.I),
}
_SKIP_SLUG = {
    "embed",
    "job_board",
    "j",
    "api",
    "v1",
    "companies",
    "postings",
    "jobs",
    "view",
    "www",
    "career",
}
_COMPANY_ALIAS = {
    "wargamingen": "Wargaming",
    "wargaming": "Wargaming",
    "sonyinteractiveentertainmentglobal": "Sony Interactive Entertainment",
    "cdprojektred": "CD PROJEKT RED",
    "CDPROJEKTRED": "CD PROJEKT RED",
    "leovegasgroup": "LeoVegas Group",
    "GR8-TECH": "GR8 Tech",
    "wearebeyondsports": "Beyond Sports",
    "twinharbour": "Twin Harbour",
    "icmarketsglobal": "IC Markets",
    "icmarkets": "IC Markets",
    "focalsystems": "Focal Systems",
    "exadelinc": "Exadel",
    "jetbrains": "JetBrains",
    "b2spin": "B2spin",
    "almedia": "Almedia",
    "singu": "SINGU",
    "hardrockdigital": "Hard Rock Digital",
    "digitalforms": "Digital Forms",
    "codetwo": "CodeTwo",
    "flosum": "Flosum",
    "the-vault-2": "The Vault",
    "ip-dynamics-gmbh": "IP Dynamics",
    "prologa-1": "PROLOGA",
    "axess-ag": "Axess AG",
    "11bitstudios": "11 bit studios",
    "huuuge": "Huuuge Games",
    "teyon": "Teyon",
}


def _stamp():
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def _load_seeds():
    if not SEEDS.exists():
        return {key: [] for key, _, _ in ATS}
    try:
        payload = json.loads(SEEDS.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {key: [] for key, _, _ in ATS}
    return {key: list(payload.get(key) or []) for key, _, _ in ATS}


def _save_seeds(slugs_by_ats):
    current = _load_seeds()
    changed = 0
    for ats, _, _ in ATS:
        bucket = set(current.get(ats) or [])
        before = len(bucket)
        for slug in slugs_by_ats.get(ats) or []:
            text = str(slug or "").strip()
            if text and text.lower() not in _SKIP_SLUG:
                bucket.add(text)
        current[ats] = sorted(bucket)
        changed += len(bucket) - before
    SEEDS.parent.mkdir(parents=True, exist_ok=True)
    SEEDS.write_text(json.dumps(current, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return changed


_PL_PLACE = re.compile(
    r"\b(poland|warsaw|warszawa|krak[oó]w|cracow|wroc[lł]aw|gdansk|gda[nń]sk|pozna[nń]|[łl][oó]d[zź]|katowice|lublin|bialystok)\b",
    re.I,
)
_OK_REMOTE = re.compile(r"\b(remote|work from home|\bwfh\b|удал|віддален|fully remote)\b", re.I)
_FOREIGN_LOCK = re.compile(
    r"\b(malta|san\s*ġiljan|san\s*giljan|\bmt\b|tallinn|estonia|vilnius|lithuania|"
    r"nicosia|cyprus|limassol|sofia|bulgaria|greece|kifisia|athens|"
    r"tbilisi|georgia|serbia|belgrade|m[aá]laga|spain|hamburg|"
    r"brisbane|australia|colombo|sri lanka|bayan lepas|malaysia|"
    r"london|united kingdom|newcastle|cork|ireland|barcelona|portugal|lisbon|"
    r"amsterdam|netherlands|romania|bucharest|hungary|budapest|"
    r"praha|prague|czech|kyiv|kiev|ukraine|vancouver|canada|"
    r"stockholm|sweden|new york|usa|united states|"
    r"kodaira|japan|ciudad\s*juarez|mexico|luxembourg|"
    r"afrique|cape town|south africa|mancetter)\b",
    re.I,
)


def _onsite_ok(job):
    blob = f"{job.get('location') or ''} {job.get('geo') or ''} {job.get('title') or ''}"
    if _PL_PLACE.search(blob) or (job.get("geo") or "") == "Poland":
        return True
    mode = job.get("workplace") or "unknown"
    if mode == "remote" or _OK_REMOTE.search(blob):
        return True
    if mode == "hybrid":
        return True
    if mode == "onsite":
        return False
    if _FOREIGN_LOCK.search(blob) and not _OK_REMOTE.search(blob):
        return False
    return True


def _slug_from_url(ats, url):
    pat = _SLUG_RE.get(ats)
    if not pat:
        return ""
    match = pat.search(url or "")
    if not match:
        return ""
    slug = next((group for group in match.groups() if group), "")
    slug = (slug or "").strip()
    if slug.lower() in _SKIP_SLUG or len(slug) < 2:
        return ""
    if ats == "workable" and re.fullmatch(r"[A-F0-9]{8,}", slug):
        return ""
    return slug


def slugs_from_v2():
    found = defaultdict(set)
    page = load_page()
    urls = []
    for job in page.get("jobs") or []:
        urls.append(job.get("url") or "")
    for path in (OUT / "v2-jobs.jsonl", OUT / "cyprus-run.jsonl"):
        if not path.exists():
            continue
        for line in path.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            try:
                row = json.loads(line)
            except json.JSONDecodeError:
                continue
            urls.append(row.get("url") or "")
            urls.append(row.get("career_url") or "")
            for item in row.get("qa") or []:
                if isinstance(item, dict):
                    urls.append(item.get("url") or "")
    for url in urls:
        for ats, _, _ in ATS:
            slug = _slug_from_url(ats, url)
            if slug:
                found[ats].add(slug)
    return {key: sorted(values) for key, values in found.items()}


def discover_google(client, ats, queries):
    found = set()
    host = {
        "greenhouse": "job-boards.greenhouse.io",
        "lever": "jobs.lever.co",
        "ashby": "jobs.ashbyhq.com",
        "workable": "apply.workable.com",
        "bamboohr": "bamboohr.com",
        "smartrecruiters": "jobs.smartrecruiters.com",
        "teamtailor": "teamtailor.com",
        "personio": "jobs.personio.de",
        "recruitee": "recruitee.com",
        "softgarden": "career.softgarden.de",
        "elevato": "elevato.net",
        "pinpoint": "pinpointhq.com",
        "join": "join.com/companies",
        "breezy": "breezy.hr",
    }.get(ats, "")
    if not host:
        return []
    for query in queries:
        q = f"site:{host} {query}"
        url = "https://html.duckduckgo.com/html/?q=" + quote_plus(q)
        fetched = client.get(url, limit=400_000, timeout=20)
        body = fetched.get("body") or ""
        for match in re.finditer(r"uddg=([^&\"']+)|href=\"(https?://[^\"]+)\"", body):
            raw = unquote(match.group(1) or match.group(2) or "")
            slug = _slug_from_url(ats, raw)
            if slug:
                found.add(slug)
        for match in re.finditer(r"https?://[^\s\"'<>]+", body):
            slug = _slug_from_url(ats, match.group(0))
            if slug:
                found.add(slug)
    return sorted(found)


def collect_slugs(client, google=False):
    seeds = _load_seeds()
    from_v2 = slugs_from_v2()
    queries = (
        '"QA Engineer" remote',
        '"Manual QA" remote OR Poland OR Warsaw',
        '"QA Tester" remote Europe OR EMEA',
        '"Quality Assurance" remote Poland OR Germany OR Cyprus',
        'QA Engineer remote Europe -India -USA',
    )
    merged = {}
    report = {}
    for ats, label, _ in ATS:
        bucket = set(seeds.get(ats) or [])
        bucket.update(from_v2.get(ats) or [])
        google_hits = discover_google(client, ats, queries) if google else []
        bucket.update(google_hits)
        cleaned = sorted({slug.strip() for slug in bucket if slug and slug.lower() not in _SKIP_SLUG})
        merged[ats] = cleaned
        report[ats] = {
            "label": label,
            "seeds": len(seeds.get(ats) or []),
            "from_v2": len(from_v2.get(ats) or []),
            "google": len(google_hits),
            "total_slugs": len(cleaned),
        }
    if google:
        report["_seeds_added"] = _save_seeds(merged)
    return merged, report


def _keep_title(title):
    text = title or ""
    qa = is_software_tester(text) or bool(_QA_EXTRA.search(text))
    if not qa:
        return "not-qa"
    if _FALSE_QA.search(text):
        return "not-qa"
    if level_out(text) or re.search(
        r"(?<![a-z])(?:junior|jr\.?|associate|trainee|intern(?:ship)?|lqa)(?![a-z])|"
        r"locali[sz]ation",
        text,
        re.I,
    ):
        return "junior-or-mid"
    if _AUTO_TITLE.search(text) and not re.search(r"manual", text, re.I):
        return "automation"
    if _NON_EN.search(text) and not re.search(
        r"quality assurance|\bqa\b|\bmanual\b|\btester\b|\btest engineer\b", text, re.I
    ):
        return "not-english"
    return ""


def _us_lock(location, title, company):
    if us_place(location, title, company):
        return True
    loc = location or ""
    if re.search(r"(?:,\s*|\s+)(?:us|usa|u\.s\.a?\.?)\s*$", loc, re.I):
        return True
    if re.search(r"\b(?:lehi|maryland)\b", loc, re.I) and not re.search(
        r"\b(canada|poland|ukraine|cyprus|malta|germany|europe)\b", loc, re.I
    ):
        return True
    return False


def _geo(location):
    text = location or ""
    if re.search(r"\bremote\b", text, re.I) and not re.search(
        r"[A-Za-z]{3,}", re.sub(r"remote", "", text, flags=re.I)
    ):
        return "Remote"
    return country_in(text) or ""


def _company_from_slug(slug):
    if slug in _COMPANY_ALIAS:
        return _COMPANY_ALIAS[slug]
    low = (slug or "").lower()
    for key, name in _COMPANY_ALIAS.items():
        if key.lower() == low:
            return name
    text = (slug or "").replace("-", " ").replace("_", " ").strip()
    return text.title() if text else ""


def _pack(ats, label, company, row):
    title = row.get("title") or ""
    url = (row.get("url") or "").split("?")[0]
    location = row.get("location") or ""
    mode = workplace(location, title)
    return {
        "title": title,
        "company": company or label,
        "url": url,
        "location": location,
        "workplace": mode,
        "kind": "qa",
        "sources": [label],
        "ats": ats,
        "geo": _geo(location) or ("Remote" if mode == "remote" else ""),
        "foundAt": _stamp(),
    }


def _greenhouse_eu(client, slug):
    fetched = client.get(f"https://boards-api.eu.greenhouse.io/v1/boards/{slug}/jobs")
    if fetched["status"] != 200 or not (fetched.get("body") or "").startswith("{"):
        return []
    try:
        payload = json.loads(fetched["body"])
    except json.JSONDecodeError:
        return []
    rows = []
    for row in payload.get("jobs") or []:
        title = (row.get("title") or "").strip()
        url = (row.get("absolute_url") or "").split("#")[0]
        loc = ((row.get("location") or {}) or {}).get("name") or ""
        if title and url:
            rows.append({"title": title, "url": url, "location": loc})
    return rows


def fetch_board(client, ats, slug):
    readers = {key: fn for key, _, fn in ATS}
    reader = readers.get(ats)
    if not reader:
        return []
    try:
        rows = reader(client, slug)
    except Exception:
        rows = []
    if rows:
        return rows
    if ats == "greenhouse":
        try:
            return _greenhouse_eu(client, slug) or []
        except Exception:
            return []
    return []


def fetch_boards_parallel(client, slugs_by_ats, workers=16, progress_every=40):
    """Fetch many ATS boards concurrently. Root cause of hang: 887 sequential GETs with silent waits."""
    tasks = []
    for ats, _, _ in ATS:
        for slug in slugs_by_ats.get(ats) or []:
            tasks.append((ats, slug))
    if not tasks:
        return {}
    out = {}
    done = 0
    failed = 0
    t0 = time.monotonic()
    workers = max(4, min(workers, 24))

    def _one(pair):
        ats, slug = pair
        try:
            return ats, slug, fetch_board(client, ats, slug) or []
        except Exception:
            return ats, slug, []

    print(f"ats-fetch start boards={len(tasks)} workers={workers}", flush=True)
    with ThreadPoolExecutor(max_workers=workers) as pool:
        futures = [pool.submit(_one, task) for task in tasks]
        for fut in as_completed(futures):
            ats, slug, rows = fut.result()
            out.setdefault(ats, {})[slug] = rows
            done += 1
            if not rows:
                failed += 1
            if progress_every and done % progress_every == 0:
                elapsed = time.monotonic() - t0
                rate = done / max(elapsed, 0.01)
                eta = (len(tasks) - done) / max(rate, 0.01)
                print(
                    f"ats-fetch {done}/{len(tasks)} emptyish={failed} "
                    f"{elapsed:.0f}s rate={rate:.1f}/s eta={eta:.0f}s",
                    flush=True,
                )
    print(
        f"ats-fetch done {done}/{len(tasks)} emptyish={failed} "
        f"{time.monotonic() - t0:.0f}s",
        flush=True,
    )
    return out


def collect_filtered(client=None, google=False, workers=16, frozen_known=None):
    """Shared ATS channel collect with parallel board fetch + progress."""
    from scout.company_suppress import load as load_suppress
    from scout.company_suppress import seed_from_applications

    client = client or HttpClient(timeout=8, per_host=4)
    slugs, slug_report = collect_slugs(client, google=google)
    seed_from_applications()
    suppress = load_suppress()
    urls, names, applications = load_marked()
    if frozen_known:
        urls |= set(frozen_known)
    applied_firms = {company_key(a.get("company")) for a in applications if company_key(a.get("company"))}
    boards = fetch_boards_parallel(client, slugs, workers=workers)
    kept = []
    for ats, label, _ in ATS:
        for slug, rows in (boards.get(ats) or {}).items():
            company = _company_from_slug(slug)
            for row in rows:
                title = row.get("title") or ""
                if _keep_title(title):
                    continue
                location = row.get("location") or ""
                place_blob = f"{location} {title} {company}"
                if _us_lock(location, title, company) or _BAD_PLACE.search(place_blob) or outside_region(row.get("url") or "", place_blob):
                    continue
                firm = (row.get("company") or "").strip() or company
                if company_key(firm) in applied_firms:
                    continue
                job = _pack(ats, label, firm, row)
                if ats == "ashby":
                    parts = urlparse(row.get("url") or "").path.strip("/").split("/")
                    if parts:
                        job["company"] = _company_from_slug(parts[0]) or parts[0].replace("-", " ").title()
                if not _onsite_ok(job):
                    continue
                dup = already(job, urls, names, applications, suppress)
                if dup:
                    continue
                key = url_key(job["url"])
                if key:
                    urls.add(key)
                firm_k, role_k = company_key(job["company"]), title_key(job["title"])
                if firm_k and role_k:
                    names.add((firm_k, role_k))
                job["channel"] = "ats"
                job["needs_deep"] = True
                kept.append(job)
    return kept, {"slugs": {k: len(v or []) for k, v in slugs.items()}, "report": slug_report, "raw_kept": len(kept)}


def load_marked():
    urls = set()
    names = set()
    if MARKED.exists():
        try:
            payload = json.loads(MARKED.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            payload = {}
        for link in payload.get("dismissed") or []:
            key = url_key(link)
            if key:
                urls.add(key)
        for row in payload.get("roles") or []:
            firm = company_key(row.get("company"))
            role = title_key(row.get("role") or row.get("title"))
            if firm and role:
                names.add((firm, role))
    applications = load_applications()
    for application in applications:
        firm = company_key(application.get("company"))
        role = title_key(application.get("role"))
        if firm and role:
            names.add((firm, role))
        elif firm:
            names.add((firm, ""))
    triage = OUT / "post-triage.json"
    if triage.exists():
        try:
            payload = json.loads(triage.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            payload = {}
        for link, row in (payload.get("posts") or {}).items():
            if (row or {}).get("verdict") != "pass":
                continue
            key = url_key(link)
            if key:
                urls.add(key)
            role = title_key((row or {}).get("title"))
            if role:
                names.add(("", role))
    return urls, names, applications


def already(job, urls, names, applications, suppress=None):
    from scout.company_suppress import is_suppressed

    key = url_key(job.get("url"))
    if key and key in urls:
        return "marked-url"
    firm = company_key(job.get("company"))
    role = title_key(job.get("title"))
    if firm and role and (firm, role) in names:
        return "marked-company-role"
    if firm and (firm, "") in names:
        return "marked-company"
    if is_suppressed(job.get("company") or "", suppress):
        return "suppressed"
    for application in applications:
        app_firm = company_key(application.get("company"))
        if same_company(firm, app_firm):
            return "already-applied"
    return ""


def run(limit_slugs=0, google=False):
    client = HttpClient(timeout=12, per_host=2)
    slugs, discovery = collect_slugs(client, google=google)
    from scout.company_suppress import load as load_suppress
    from scout.company_suppress import seed_from_applications

    seed_from_applications()
    suppress = load_suppress()
    urls, names, applications = load_marked()
    kept = []
    stats = {}
    for ats, label, _ in ATS:
        board_slugs = slugs.get(ats) or []
        if limit_slugs:
            board_slugs = board_slugs[:limit_slugs]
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
                job = _pack(ats, label, firm, row)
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
                firm = company_key(job["company"])
                role = title_key(job["title"])
                if firm and role:
                    names.add((firm, role))
                accepted.append(job)
        stats[ats] = {
            "label": label,
            "slugs": len(board_slugs),
            "raw": raw,
            "kept": len(accepted),
            "dropped": dict(reasons),
            "discovery": discovery.get(ats) or {},
        }
        kept.extend(accepted)
    order = {"remote": 0, "hybrid": 1, "onsite": 2, "unknown": 3}
    kept.sort(key=lambda job: (order.get(job.get("workplace"), 9), (job.get("title") or "").lower()))
    payload = {
        "generated": datetime.now().date().isoformat(),
        "jobs": kept,
        "stats": stats,
        "note": (
            f"ATS boards · {len(kept)} QA (без junior/mid) · дедуп только по отмеченным/"
            f"откликам · {_stamp()}"
        ),
        "legend": {
            "boards": "сколько company-бордов опросили",
            "raw": "сколько всех вакансий сняли с бордов до фильтров",
            "kept": "сколько оставили после фильтров",
            "отсев": "сколько отбросили и почему",
        },
    }
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "v3-jobs.json").write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    (OUT / "v3-ats-slugs.json").write_text(json.dumps(slugs, ensure_ascii=False, indent=2), encoding="utf-8")
    from scout.v3_page import write_v3

    write_v3(OUT / "v3.html", payload)
    return payload


def purge_suppressed(payload=None, suppress=None):
    """Убрать из ATS уже suppress/applied компании (Beyond Sports и др.)."""
    from scout.company_suppress import load as load_suppress
    from scout.company_suppress import seed_from_applications

    seed_from_applications()
    suppress = suppress if suppress is not None else load_suppress()
    path = OUT / "v3-jobs.json"
    if payload is None:
        if not path.exists():
            return {"jobs": []}, 0
        try:
            payload = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return {"jobs": []}, 0
    urls, names, applications = load_marked()
    kept = []
    removed = 0
    for job in payload.get("jobs") or []:
        if already(job, urls, names, applications, suppress):
            removed += 1
            continue
        kept.append(job)
    payload["jobs"] = kept
    if removed:
        path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        try:
            from scout.v3_page import write_v3
            write_v3(OUT / "v3.html", payload)
        except Exception:
            pass
    return payload, removed


if __name__ == "__main__":
    import sys

    use_google = "--google" in sys.argv
    result = run(google=use_google)
    summary = {
        key: {"boards": row["slugs"], "raw": row["raw"], "kept": row["kept"], "отсев": row["dropped"]}
        for key, row in (result.get("stats") or {}).items()
    }
    print(json.dumps({"total": len(result.get("jobs") or []), "google": use_google, "by_ats": summary}, ensure_ascii=False, indent=2))
