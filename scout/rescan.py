import json
from concurrent.futures import ThreadPoolExecutor, as_completed

from scout.html_page import write_page
from scout.http_client import HttpClient
from scout.qa_match import load_role
from scout.discover import load_terms
from scout.logio import append_jsonl
from scout.report import present_title
from scout.scan import discover_career, evaluate
from scout.wide import PAGE, STATUS_TEXT, WIDE_LOG, _tag_places


FOCUS = {"gaming", "gambling", "blockchain", "crypto"}
DIRECTORY = {
    "Fliarbi Cyprus directory",
    "Public Cyprus coverage",
    "Known Cyprus-linked operators",
    "Open web mention",
    "iGaming Voice directory",
}


def _load():
    html = PAGE.read_text(encoding="utf-8")
    start = html.index("const DATA = ") + len("const DATA = ")
    data, _ = json.JSONDecoder().raw_decode(html[start:])
    return data


def _wanted(company):
    if set(company.get("sectors") or []) & FOCUS:
        return True
    return bool(set(company.get("sources") or []) & DIRECTORY)


def _one(company, terms, role):
    client = HttpClient(timeout=6, per_host=2)
    found = discover_career(client, company, terms, allow_search=False, quick=True)
    row = evaluate(company, found, role)
    for job in row.get("jobs") or []:
        job["title"] = present_title(job.get("title") or "")
    for job in row.get("qa") or []:
        job["title"] = present_title(job.get("title") or "")
    return row


def main():
    companies = _load()
    pending = [company for company in companies if _wanted(company)]
    print(f"rescan {len(pending)}", flush=True)
    terms = load_terms()
    role = load_role()
    by_domain = {company["domain"]: company for company in companies}
    WIDE_LOG.parent.mkdir(parents=True, exist_ok=True)
    with ThreadPoolExecutor(max_workers=22) as pool:
        futures = {pool.submit(_one, company, terms, role): company for company in pending}
        done = 0
        for future in as_completed(futures):
            company = futures[future]
            done += 1
            try:
                row = future.result()
            except Exception as exc:
                row = {"domain": company["domain"], "status": "unreachable", "jobs": [], "qa": [], "error": type(exc).__name__}
            target = by_domain[company["domain"]]
            target["jobs"] = row.get("jobs") or []
            target["qa"] = row.get("qa") or []
            target["scan"] = STATUS_TEXT.get(row.get("status"), row.get("status") or "")
            _tag_places(target)
            stored = {key: value for key, value in row.items() if key != "jobs" or len(value) <= 80}
            append_jsonl(WIDE_LOG, stored)
            print(
                f"[{done}/{len(pending)}] {company['domain']} {row.get('status')} jobs={len(target['jobs'])} qa={len(target['qa'])}",
                flush=True,
            )
    write_page(PAGE, companies)
    print(
        json.dumps(
            {
                "checked": len(pending),
                "with_jobs": sum(1 for company in pending if company.get("jobs")),
                "jobs": sum(len(company.get("jobs") or []) for company in pending),
                "with_qa": sum(1 for company in pending if company.get("qa")),
                "page": str(PAGE),
            }
        ),
        flush=True,
    )


if __name__ == "__main__":
    main()
