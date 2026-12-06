import json
from concurrent.futures import ThreadPoolExecutor, as_completed

from scout.boards import collect_jobs
from scout.discover import load_terms
from scout.logio import append_jsonl
from scout.html_page import write_page
from scout.http_client import HttpClient
from scout.qa_match import is_qa_title, load_role
from scout.scan import discover_career, evaluate
from scout.sources.associations import techisland_rows
from scout.wide import PAGE, STATUS_TEXT, WIDE_JSON, WIDE_LOG, _prior, _tag_places


UNREAD = "Страница карьеры есть, список вакансий не прочитался"


def _load_page():
    html = PAGE.read_text(encoding="utf-8")
    start = html.index("const DATA = ") + len("const DATA = ")
    data, _ = json.JSONDecoder().raw_decode(html[start:])
    return data


def _merge(companies, row):
    current = next((item for item in companies if item["domain"] == row["domain"]), None)
    if current is None:
        row = dict(row)
        row["qa"] = []
        row["scan"] = "ещё не открывали"
        companies.append(row)
        return True
    for key in ("sectors", "links", "sources", "evidence"):
        for item in row.get(key) or []:
            if item and item not in current.setdefault(key, []):
                current[key].append(item)
    return False


def _apply(company, row):
    company["qa"] = row.get("qa") or []
    company.pop("jobs", None)
    company["scan"] = STATUS_TEXT.get(row.get("status"), row.get("status") or "")
    _tag_places(company)


def _scan_new(company, terms, role):
    client = HttpClient(timeout=8, per_host=2)
    found = discover_career(client, company, terms, allow_search=False)
    return evaluate(company, found, role)


def _reread(company, career_url, role):
    client = HttpClient(timeout=8, per_host=2)
    fetched = client.get(career_url, limit=700_000)
    if fetched["status"] != 200 or not fetched["body"]:
        return None
    jobs = collect_jobs(client, fetched["url"], fetched["body"])
    qa = [job for job in jobs if is_qa_title(job["title"], role)]
    if not jobs:
        return None
    status = "qa_found" if qa else "no_qa"
    return {
        "name": company["name"],
        "domain": company["domain"],
        "status": status,
        "method": "reread",
        "career_url": fetched["url"],
        "open_roles": len(jobs),
        "qa": qa,
        "error": "",
    }


def _persist(companies):
    kept = []
    for company in companies:
        row = dict(company)
        row.pop("jobs", None)
        kept.append(row)
    kept.sort(key=lambda item: (0 if item.get("qa") else 1, (item.get("name") or item["domain"]).lower()))
    write_page(PAGE, kept)
    WIDE_JSON.write_text(json.dumps(kept, ensure_ascii=False, indent=2), encoding="utf-8")


def _log(row):
    stored = dict(row)
    if len(stored.get("qa") or []) > 40:
        stored["qa"] = stored["qa"][:40]
    append_jsonl(WIDE_LOG, stored)


def main():
    companies = _load_page()
    client = HttpClient(timeout=12, per_host=4)
    added = 0
    for row in techisland_rows(client):
        if _merge(companies, row):
            added += 1
    print(f"techisland new domains {added} total {len(companies)}", flush=True)
    _persist(companies)
    prior = _prior()
    terms = load_terms()
    role = load_role()
    fresh = []
    reread = []
    for company in companies:
        if company.get("qa"):
            continue
        sources = company.get("sources") or []
        previous = prior.get(company["domain"]) or {}
        career = previous.get("career_url") or ""
        if company.get("scan") == UNREAD and career:
            reread.append((company, career))
            continue
        if "TechIsland members" not in sources:
            continue
        if company["domain"] in prior and previous.get("status") not in {"no_career_page", "unreachable"}:
            continue
        fresh.append(company)
    print(f"scan new {len(fresh)} reread unread {len(reread)}", flush=True)
    done = 0
    total = len(fresh) + len(reread)
    with ThreadPoolExecutor(max_workers=16) as pool:
        futures = {}
        for company in fresh:
            futures[pool.submit(_scan_new, company, terms, role)] = company
        for company, career in reread:
            futures[pool.submit(_reread, company, career, role)] = company
        for future in as_completed(futures):
            company = futures[future]
            done += 1
            try:
                row = future.result()
            except Exception as exc:
                row = {"domain": company["domain"], "status": "unreachable", "qa": [], "error": type(exc).__name__}
            if row:
                _apply(company, row)
                _log(row)
            if done % 20 == 0 or (row and row.get("qa")):
                print(
                    f"[{done}/{total}] {company['domain']} {(row or {}).get('status')} qa={len(company.get('qa') or [])}",
                    flush=True,
                )
            if done % 40 == 0:
                _persist(companies)
    _persist(companies)
    qa_rows = [company for company in companies if company.get("qa")]
    links = sum(len(company.get("qa") or []) for company in qa_rows)
    print(json.dumps({"companies": len(companies), "with_qa": len(qa_rows), "qa_links": links, "added": added}), flush=True)


if __name__ == "__main__":
    main()
