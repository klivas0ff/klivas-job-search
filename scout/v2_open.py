import json
import shutil
import ssl
import subprocess
import tempfile
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import urljoin, urlparse
from urllib.request import Request, urlopen

from scout.boards import html_jobs, jsonld_jobs
from scout.http_client import HttpClient
from scout.qa_match import load_role
from scout.v2_match import job_kind, workplace
from scout.v2_run import _job


ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "out" / "scout"
CHROME = "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"
EXTRA = (
    ("InGame Job Cyprus", "https://cy.ingamejob.com/en/jobs", "gamedev"),
    ("InGame Job Cyprus QA", "https://cy.ingamejob.com/en/jobs/p/manual-qa-engineer", "gamedev"),
    ("Arbeitnow", "https://www.arbeitnow.com/jobs?search=qa", "international"),
    ("Jobvector", "https://www.jobvector.de/jobs/qa/", "national"),
    ("eFinancialCareers", "https://www.efinancialcareers.com/jobs/qa", "international"),
    ("Xing", "https://www.xing.com/jobs/search?keywords=QA", "national"),
    ("Meteojob", "https://www.meteojob.com/jobs?q=qa", "national"),
    ("Cyprus Work", "https://www.cypruswork.com/", "national"),
    ("Just Join IT testing", "https://justjoin.it/job-offers/all-locations/testing", "poland"),
    ("No Fluff Jobs testing", "https://nofluffjobs.com/pl/testing", "poland"),
    ("Reed QA", "https://www.reed.co.uk/jobs/qa-jobs", "national"),
    ("Totaljobs QA", "https://www.totaljobs.com/jobs/qa", "national"),
    ("CWJobs QA", "https://www.cwjobs.co.uk/jobs/qa", "national"),
    ("StepStone QA", "https://www.stepstone.de/jobs/qa/in-germany", "national"),
    ("Jobs.ch QA", "https://www.jobs.ch/en/vacancies/?term=qa", "national"),
    ("Duunitori QA", "https://duunitori.fi/tyopaikat?haku=qa", "national"),
    ("Pracuj QA", "https://www.pracuj.pl/praca/qa;kw", "poland"),
    ("eJobs QA", "https://www.ejobs.ro/locuri-de-munca/qa/", "national"),
    ("Profesia QA", "https://www.profesia.sk/praca/qa/", "national"),
    ("Game Developer jobs", "https://www.gamedeveloper.com/jobs", "gamedev"),
)
_INSECURE = ssl._create_unverified_context()


def _fetch(url, timeout=12, insecure=False, mobile=False):
    headers = {
        "User-Agent": (
            "Mozilla/5.0 (iPhone; CPU iPhone OS 17_5 like Mac OS X) AppleWebKit/605.1.15 "
            "(KHTML, like Gecko) Version/17.5 Mobile/15E148 Safari/604.1"
            if mobile
            else "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
            "(KHTML, like Gecko) Chrome/128.0.0.0 Safari/537.36"
        ),
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
        "Accept-Language": "en-US,en;q=0.9,de;q=0.8,pl;q=0.7",
        "Upgrade-Insecure-Requests": "1",
    }
    request = Request(url, headers=headers)
    context = _INSECURE if insecure else ssl.create_default_context()
    try:
        with urlopen(request, timeout=timeout, context=context) as response:
            raw = response.read(350_000)
            return response.status, response.geturl(), raw.decode("utf-8", "replace"), ""
    except HTTPError as exc:
        return exc.code, url, "", f"http {exc.code}"
    except URLError as exc:
        return 0, url, "", str(exc.reason)
    except Exception as exc:
        return 0, url, "", type(exc).__name__


def _chrome(url, slot):
    profile = tempfile.mkdtemp(prefix=f"js-open-{slot}-")
    command = [
        CHROME,
        "--headless=new",
        "--disable-gpu",
        "--no-first-run",
        "--disable-extensions",
        f"--user-data-dir={profile}",
        "--virtual-time-budget=8000",
        "--dump-dom",
        url,
    ]
    try:
        done = subprocess.run(command, capture_output=True, timeout=28, text=True)
    except subprocess.TimeoutExpired:
        shutil.rmtree(profile, ignore_errors=True)
        return 0, url, "", "timeout"
    shutil.rmtree(profile, ignore_errors=True)
    body = done.stdout or ""
    if len(body) < 400:
        return 0, url, body, (done.stderr or "")[:180]
    return 200, url, body, ""


def _candidates(url):
    parsed = urlparse(url)
    origin = f"{parsed.scheme}://{parsed.netloc}"
    host = parsed.netloc
    bare = host[4:] if host.startswith("www.") else host
    www = host if host.startswith("www.") else "www." + host
    paths = [
        url,
        f"https://{www}{parsed.path or '/'}",
        f"https://{bare}{parsed.path or '/'}",
        url.replace("https://", "http://", 1),
        urljoin(origin, "/jobs"),
        urljoin(origin, "/jobs?q=QA"),
        urljoin(origin, "/careers"),
        urljoin(origin, "/en/jobs"),
        urljoin(origin, "/vacancies"),
        urljoin(origin, "/sitemap.xml"),
        urljoin(origin, "/jobs.rss"),
    ]
    seen = []
    for item in paths:
        if item and item not in seen:
            seen.append(item)
    return seen


def _rows(body, page_url, name, role):
    found = []
    if not body:
        return found
    for item in jsonld_jobs(body, page_url) + html_jobs(body, page_url):
        row = _job(item.get("title"), item.get("url"), name, item.get("location"), name, role)
        if row and row["kind"] == "qa":
            row["workplace"] = workplace(item.get("title"), item.get("location"))
            found.append(row)
        if len(found) >= 25:
            break
    return found


def open_one(source, role, slot):
    name = source["name"]
    tried = []
    best = {"name": name, "url": source["url"], "status": source.get("status") or "unverified", "http": 0, "via": "", "qa": 0}
    jobs = []
    for url in _candidates(source["url"])[:8]:
        status, final, body, error = _fetch(url, timeout=10)
        tried.append(f"get {status} {url}")
        jobs = _rows(body, final or url, name, role)
        if jobs:
            best.update(status="readable", http=status, via="get", url=final or url, qa=len(jobs), error="")
            return best, jobs
        if status == 200 and body and ("job" in body.lower() or "vacan" in body.lower()):
            best.update(status="unverified", http=200, via="get", url=final or url, error="")
        elif status in (401, 403, 429):
            best.update(http=status, error=error, via="get")
        elif "CERTIFICATE" in error.upper() or "certificate" in error.lower():
            status, final, body, error = _fetch(url, timeout=12, insecure=True)
            tried.append(f"insecure {status}")
            jobs = _rows(body, final or url, name, role)
            if jobs:
                best.update(status="readable", http=status, via="insecure", url=final or url, qa=len(jobs), error="")
                return best, jobs
    status, final, body, error = _chrome(best.get("url") or source["url"], slot)
    tried.append(f"chrome {status} {len(body)}")
    jobs = _rows(body, final or source["url"], name, role)
    if jobs:
        best.update(status="readable", http=200, via="chrome", url=final or source["url"], qa=len(jobs), error="")
        return best, jobs
    if status == 200 and body:
        best.update(status="unverified", http=200, via="chrome", error="")
    elif not best.get("error"):
        best["error"] = error or "closed"
    best["tried"] = tried[-6:]
    return best, []


def targets():
    sources = json.loads((OUT / "v2-sources.json").read_text(encoding="utf-8"))
    rows = [row for row in sources if row["status"] not in {"readable", "verified_zero"}]
    for name, url, category in EXTRA:
        rows.append({"name": name, "url": url, "category": category, "status": "not_yet_checked"})
    return rows


def main():
    role = load_role()
    rows = targets()
    opened = []
    found = []
    with ThreadPoolExecutor(max_workers=4) as pool:
        futures = {pool.submit(open_one, row, role, index % 4): row for index, row in enumerate(rows)}
        done = 0
        for future in as_completed(futures):
            done += 1
            card, jobs = future.result()
            opened.append(card)
            found.extend(jobs)
            print(f"[{done}/{len(rows)}] {card['status']} via={card.get('via')} qa={card['qa']} {card['name']}", flush=True)
    (OUT / "v2-opened.json").write_text(json.dumps(opened, ensure_ascii=False, indent=2), encoding="utf-8")
    (OUT / "v2-opened-jobs.json").write_text(json.dumps(found, ensure_ascii=False), encoding="utf-8")
    readable = sum(1 for row in opened if row["status"] == "readable")
    print(json.dumps({"tried": len(opened), "opened_with_qa": readable, "jobs": len(found)}, ensure_ascii=False), flush=True)


if __name__ == "__main__":
    main()
