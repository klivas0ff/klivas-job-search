import json
from concurrent.futures import ThreadPoolExecutor, as_completed
import re
from urllib.parse import urlparse

from scout.boards import collect_jobs
from scout.discover import harvest_links, load_terms, looks_like_career, origin_of
from scout.html_page import write_page
from scout.http_client import HttpClient
from scout.qa_match import is_qa_title, load_role
from scout.report import present_title
from scout.scan import _homepage
from scout.wide import PAGE, STATUS_TEXT, _tag_places


FOCUS = {"gaming", "gambling", "blockchain", "crypto"}
RETRY = {
    "Страница карьеры не найдена",
    "Страница карьеры есть, список вакансий не прочитался",
}
MAPS = (
    "/sitemap.xml",
    "/sitemap_index.xml",
    "/sitemap-index.xml",
    "/wp-sitemap.xml",
    "/sitemap.html",
    "/sitemap/",
    "/site-map.xml",
    "/map.xml",
    "/map",
    "/site-map",
    "/html-sitemap",
)
PROBES = (
    "/about/alljobs",
    "/en/about/alljobs",
    "/ru/careers",
    "/ru/vacancies",
    "/careers.html",
    "/jobs.html",
    "/vacancies.html",
    "/open-vacancies",
    "/job-vacancies",
    "/career-opportunities",
    "/join-our-team",
    "/join-the-team",
    "/careers/openings",
    "/careers/vacancies",
    "/jobs/all",
    "/all-vacancies",
    "/company/jobs",
    "/life-at",
    "/talent",
    "/people/careers",
    "/work/jobs",
)
CAREER_BITS = (
    "career",
    "careers",
    "jobs",
    "job",
    "vacancy",
    "vacancies",
    "opening",
    "openings",
    "alljobs",
    "hiring",
)
def _role_bits():
    try:
        from scout.role_filter import url_role_bits

        return url_role_bits()
    except Exception:
        return ("qa", "qae", "tester", "testers", "quality-assurance", "quality_assurance")


QA_BITS = ("qa", "qae", "tester", "testers", "quality-assurance", "quality_assurance")


def _load():
    html = PAGE.read_text(encoding="utf-8")
    start = html.index("const DATA = ") + len("const DATA = ")
    data, _ = json.JSONDecoder().raw_decode(html[start:])
    return data


def _locs(xml):
    sample = xml[:450_000]
    lowered = sample.lower()
    found = []
    cursor = 0
    while len(found) < 600:
        start = lowered.find("<loc>", cursor)
        if start < 0:
            break
        end = lowered.find("</loc>", start)
        if end < 0:
            break
        found.append(sample[start + 5:end].strip())
        cursor = end + 6
    return found


def _interesting(url):
    path = urlparse(url).path.lower()
    if any(bit in path for bit in _role_bits()):
        return True
    return any(f"/{bit}" in path or path.endswith(bit) for bit in CAREER_BITS)


def _sitemap_urls(client, origin, terms):
    queue = [origin + path for path in MAPS]
    robots = client.get(origin + "/robots.txt", limit=60_000)
    if robots["status"] == 200:
        for line in (robots["body"] or "").splitlines():
            if line.lower().startswith("sitemap:"):
                queue.append(line.split(":", 1)[1].strip())
    seen = set()
    hits = []
    docs = 0
    while queue and docs < 8 and len(hits) < 24:
        url = queue.pop(0)
        if not url or url in seen:
            continue
        seen.add(url)
        page = client.get(url, limit=350_000)
        docs += 1
        if page["status"] != 200 or not page["body"]:
            continue
        body = page["body"]
        if "<loc>" in body.lower():
            for loc in _locs(body):
                folded = loc.lower()
                if folded.endswith(".xml") or "sitemap" in folded:
                    if loc not in seen:
                        queue.append(loc)
                    continue
                if _interesting(loc):
                    hits.append(loc.split("#")[0])
            continue
        hits.extend(harvest_links(body, page["url"] or url, terms))
    unique = []
    known = set()
    for url in hits:
        if url in known:
            continue
        known.add(url)
        unique.append(url)
    return unique[:16]


def _qa_from(client, url, role, terms):
    page = client.get(url, limit=220_000)
    if page["status"] != 200 or not page["body"]:
        return []
    if not looks_like_career(url, page, terms) and not _interesting(page["url"] or url):
        return []
    jobs = collect_jobs(client, page["url"] or url, page["body"])
    if not jobs and any(bit in (page["url"] or url).lower() for bit in _role_bits()):
        slug = urlparse(page["url"] or url).path.rstrip("/").rsplit("/", 1)[-1]
        slug = re.sub(r"[-_]+", " ", slug)
        slug = re.sub(r"\s+", " ", slug).strip()
        if slug:
            jobs = [{"title": slug, "url": (page["url"] or url).split("#")[0], "location": ""}]
    found = []
    seen = set()
    for job in jobs:
        if not is_qa_title(job.get("title") or "", role):
            continue
        job["title"] = present_title(job["title"])
        key = (job.get("url") or "").split("?")[0].rstrip("/")
        if not key or key in seen:
            continue
        seen.add(key)
        found.append(job)
    return found


def _hunt(company, terms, role):
    client = HttpClient(timeout=6, per_host=2)
    home = _homepage(client, company["domain"])
    if home["status"] != 200 or not home["body"]:
        return []
    origin = origin_of(home["url"])
    if not origin:
        return []
    mapped = _sitemap_urls(client, origin, terms)
    qa_first = [url for url in mapped if any(bit in url.lower() for bit in _role_bits())]
    rest = [url for url in mapped if url not in qa_first]
    candidates = qa_first + rest
    for path in PROBES:
        candidates.append(origin + path)
    candidates.extend(harvest_links(home["body"], home["url"], terms))
    seen = set()
    checked = 0
    for url in candidates:
        if url in seen:
            continue
        seen.add(url)
        checked += 1
        if checked > 12:
            break
        found = _qa_from(client, url, role, terms)
        if found:
            return found
    return []


def main():
    companies = _load()
    pending = [
        company
        for company in companies
        if set(company.get("sectors") or []) & FOCUS
        and not company.get("qa")
        and company.get("scan") in RETRY
    ]
    print(f"qa hunt {len(pending)}", flush=True)
    terms = load_terms()
    role = load_role()
    by_domain = {company["domain"]: company for company in companies}
    found_companies = 0
    with ThreadPoolExecutor(max_workers=12) as pool:
        futures = {pool.submit(_hunt, company, terms, role): company for company in pending}
        done = 0
        for future in as_completed(futures):
            company = futures[future]
            done += 1
            try:
                qa = future.result()
            except Exception as exc:
                qa = []
                print(f"[{done}/{len(pending)}] {company['domain']} error {type(exc).__name__}", flush=True)
            if not qa:
                print(f"[{done}/{len(pending)}] {company['domain']} qa=0", flush=True)
                continue
            target = by_domain[company["domain"]]
            target["qa"] = qa
            target["jobs"] = qa
            target["scan"] = STATUS_TEXT["qa_found"]
            _tag_places(target)
            found_companies += 1
            print(f"[{done}/{len(pending)}] {company['domain']} qa={len(qa)}", flush=True)
    write_page(PAGE, companies)
    focus = [row for row in companies if set(row.get("sectors") or []) & FOCUS and row.get("qa")]
    print(
        json.dumps(
            {
                "new_companies": found_companies,
                "focus_qa_companies": len(focus),
                "focus_qa_links": sum(len(row["qa"]) for row in focus),
                "page": str(PAGE),
            }
        ),
        flush=True,
    )


if __name__ == "__main__":
    main()
