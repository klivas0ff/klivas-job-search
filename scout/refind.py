import json
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

from scout.country_pass import OUT, _apply, _card, _log_path, _store_summary
from scout.discover import load_terms
from scout.logio import append_jsonl
from scout.europe import by_code, page_name
from scout.html_page import write_page
from scout.http_client import HttpClient
from scout.qa_match import load_role
from scout.scan import discover_career, evaluate


RETRY = {
    "Страница карьеры не найдена",
    "ещё не открывали",
    "Сайт не открылся",
}
WORKERS = 8


def _load(path):
    html = Path(path).read_text(encoding="utf-8")
    marker = "const DATA = "
    if marker not in html:
        return []
    data, _ = json.JSONDecoder().raw_decode(html[html.index(marker) + len(marker):])
    return data


def _scan(company, terms, role):
    client = HttpClient(timeout=8, per_host=2)
    found = discover_career(client, company, terms, allow_search=False, quick=False)
    return evaluate(company, found, role)


def refind(code):
    country = by_code(code)
    if not country:
        print(f"skip {code}", flush=True)
        return
    page = OUT / page_name(country)
    companies = _load(page)
    pending = [
        company
        for company in companies
        if not company.get("qa") and (company.get("scan") or "ещё не открывали") in RETRY
    ]
    print(f"refind {code} {len(pending)} of {len(companies)}", flush=True)
    if not pending:
        return
    terms = load_terms()
    role = load_role()
    done = 0
    log_path = _log_path(code) if code != "cy" else OUT / "cyprus-refind.jsonl"
    with ThreadPoolExecutor(max_workers=WORKERS) as pool:
        futures = {pool.submit(_scan, company, terms, role): company for company in pending}
        for future in as_completed(futures):
            company = futures[future]
            done += 1
            try:
                row = future.result()
            except Exception as exc:
                row = {"domain": company["domain"], "status": "unreachable", "qa": [], "error": type(exc).__name__}
            _apply(company, row)
            append_jsonl(log_path, {key: value for key, value in row.items() if key != "jobs"})
            if done % 25 == 0 or row.get("qa"):
                print(
                    f"  {code} [{done}/{len(pending)}] {company['domain']} {row.get('status')} qa={len(row.get('qa') or [])}",
                    flush=True,
                )
            if done % 40 == 0:
                checked = sum(1 for item in companies if item.get("scan") and item.get("scan") != "ещё не открывали")
                write_page(page, companies, country["name"], country["code"], checked, len(companies))
                _store_summary(_card(country, companies, checked))
    checked = sum(1 for item in companies if item.get("scan") and item.get("scan") != "ещё не открывали")
    write_page(page, companies, country["name"], country["code"], checked, len(companies))
    _store_summary(_card(country, companies, checked))
    qa = sum(1 for company in companies if company.get("qa"))
    print(f"done {code} qa={qa}", flush=True)


def main():
    for code in ("cy", "gb"):
        refind(code)


if __name__ == "__main__":
    main()
