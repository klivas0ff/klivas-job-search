import fcntl
import json
import threading
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

from scout.discover import load_terms
from scout.logio import append_jsonl
from scout.europe import by_code, ordered, page_name
from scout.html_page import write_hub, write_page
from scout.http_client import HttpClient
from scout.qa_match import load_role
from scout.scan import discover_career, evaluate
from scout.sources.open_lists import collect_open
from scout.sources.wikidata import collect_country
from scout.wide import STATUS_TEXT, _tag_places


ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "out" / "scout"
SEED = ROOT / "data" / "scout" / "seeds"
WAVE = 200
WORKERS = 16
_SUMMARY_LOCK = threading.Lock()


def _summary_path():
    return OUT / "countries.json"


def _load_summary():
    path = _summary_path()
    if not path.exists():
        return []
    return json.loads(path.read_text(encoding="utf-8"))


def _store_summary(card):
    OUT.mkdir(parents=True, exist_ok=True)
    lock_path = OUT / ".summary.lock"
    with _SUMMARY_LOCK:
        with lock_path.open("a", encoding="utf-8") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            cards = [item for item in _load_summary() if item.get("code") != card["code"]]
            cards.append(card)
            _summary_path().write_text(json.dumps(cards, ensure_ascii=False, indent=2), encoding="utf-8")
            write_hub(OUT / "index.html", cards)
            fcntl.flock(lock, fcntl.LOCK_UN)


def _log_path(code):
    return OUT / f"{code}.jsonl"


def _prior(code):
    path = _log_path(code)
    found = {}
    if not path.exists():
        return found
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        row = json.loads(line)
        if row.get("domain"):
            found[row["domain"]] = row
    return found


def _rank(company):
    sectors = set(company.get("sectors") or [])
    if sectors.intersection({"gaming", "gambling", "blockchain", "crypto", "fintech", "software"}):
        return 0
    return 1


def _scan_one(company, terms, role, quick=True):
    client = HttpClient(timeout=8, per_host=2)
    found = discover_career(client, company, terms, allow_search=False, quick=quick)
    return evaluate(company, found, role)


def _apply(company, row):
    company["qa"] = row.get("qa") or []
    company.pop("jobs", None)
    company["career_url"] = row.get("career_url") or ""
    company["scan"] = STATUS_TEXT.get(row.get("status"), row.get("status") or "")
    _tag_places(company)


def _card(country, companies, checked):
    qa_rows = [company for company in companies if company.get("qa")]
    return {
        "code": country["code"],
        "qa_companies": len(qa_rows),
        "qa_links": sum(len(company.get("qa") or []) for company in qa_rows),
        "total": len(companies),
        "checked": checked,
        "state": "собрано" if checked >= len(companies) else "идёт сбор",
    }


def run_country(country, wikidata=True):
    OUT.mkdir(parents=True, exist_ok=True)
    companies = []
    if wikidata:
        print(f"wikidata {country['name']}", flush=True)
        try:
            companies = collect_country(
                country["qid"],
                country["name"],
                SEED / f"wikidata-{country['code']}.json",
            )
        except Exception as exc:
            print(f"skip wikidata {country['code']} {type(exc).__name__}: {exc}", flush=True)
    print(f"catalogs {country['code']}", flush=True)
    companies.extend(collect_open(country["code"]))
    by_domain = {}
    for company in companies:
        current = by_domain.get(company["domain"])
        if current is None:
            by_domain[company["domain"]] = company
            continue
        for key in ("sectors", "links", "sources", "evidence"):
            for item in company.get(key) or []:
                if item and item not in current.setdefault(key, []):
                    current[key].append(item)
    companies = list(by_domain.values())
    companies.sort(key=lambda company: (_rank(company), company["name"].lower()))
    prior = _prior(country["code"])
    for company in companies:
        previous = prior.get(company["domain"])
        if not previous:
            company["qa"] = []
            company["scan"] = "ещё не открывали"
            continue
        company["qa"] = previous.get("qa") or []
        company["scan"] = STATUS_TEXT.get(previous.get("status"), previous.get("status") or "")
    pending = [company for company in companies if company["domain"] not in prior]
    checked = len(companies) - len([company for company in companies if company["domain"] not in prior])
    page = OUT / page_name(country)
    write_page(page, companies, country["name"], country["code"], checked, len(companies))
    _store_summary(_card(country, companies, checked))
    print(f"  companies {len(companies)} scan {len(pending)}", flush=True)
    if not pending:
        return
    terms = load_terms()
    role = load_role()
    done = 0
    with ThreadPoolExecutor(max_workers=WORKERS) as pool:
        futures = {pool.submit(_scan_one, company, terms, role): company for company in pending}
        for future in as_completed(futures):
            company = futures[future]
            done += 1
            try:
                row = future.result()
            except Exception as exc:
                row = {"domain": company["domain"], "status": "unreachable", "qa": [], "error": type(exc).__name__}
            _apply(company, row)
            append_jsonl(_log_path(country["code"]), {k: v for k, v in row.items() if k != "jobs"})
            if done % 25 == 0 or row.get("qa"):
                print(
                    f"  [{done}/{len(pending)}] {company['domain']} {row.get('status')} qa={len(company.get('qa') or [])}",
                    flush=True,
                )
            if done % 40 == 0:
                seen = checked + done
                write_page(page, companies, country["name"], country["code"], seen, len(companies))
                _store_summary(_card(country, companies, seen))
    seen = checked + done
    write_page(page, companies, country["name"], country["code"], seen, len(companies))
    _store_summary(_card(country, companies, seen))
    qa = sum(1 for company in companies if company.get("qa"))
    print(f"done {country['code']} qa_companies {qa}", flush=True)


def _load_embedded(path):
    html = Path(path).read_text(encoding="utf-8")
    marker = "const DATA = "
    if marker not in html:
        return []
    data, _ = json.JSONDecoder().raw_decode(html[html.index(marker) + len(marker):])
    return data


def resume_open(country):
    page = OUT / page_name(country)
    companies = _load_embedded(page) if page.exists() else []
    if not companies:
        run_country(country)
        return
    pending = [company for company in companies if (company.get("scan") or "ещё не открывали") == "ещё не открывали"]
    checked = len(companies) - len(pending)
    print(f"resume {country['code']} open {len(pending)} of {len(companies)}", flush=True)
    if not pending:
        write_page(page, companies, country["name"], country["code"], checked, len(companies))
        _store_summary(_card(country, companies, checked))
        return
    terms = load_terms()
    role = load_role()
    done = 0
    with ThreadPoolExecutor(max_workers=8) as pool:
        futures = {pool.submit(_scan_one, company, terms, role, False): company for company in pending}
        for future in as_completed(futures):
            company = futures[future]
            done += 1
            try:
                row = future.result()
            except Exception as exc:
                row = {"domain": company["domain"], "status": "unreachable", "qa": [], "error": type(exc).__name__}
            _apply(company, row)
            append_jsonl(_log_path(country["code"]), {k: v for k, v in row.items() if k != "jobs"})
            if done % 20 == 0 or row.get("qa"):
                print(f"  {country['code']} [{done}/{len(pending)}] {company['domain']} qa={len(company.get('qa') or [])}", flush=True)
            if done % 40 == 0:
                seen = checked + done
                write_page(page, companies, country["name"], country["code"], seen, len(companies))
                _store_summary(_card(country, companies, seen))
    seen = checked + len(pending)
    write_page(page, companies, country["name"], country["code"], seen, len(companies))
    _store_summary(_card(country, companies, seen))
    print(f"done {country['code']} qa={sum(1 for company in companies if company.get('qa'))}", flush=True)


def refresh_cyprus():
    page = OUT / "cyprus.html"
    if not page.exists():
        return
    html = page.read_text(encoding="utf-8")
    marker = "const DATA = "
    if marker not in html:
        return
    data, _ = json.JSONDecoder().raw_decode(html[html.index(marker) + len(marker):])
    write_page(page, data, "Кипр", "cy")
    qa = [row for row in data if row.get("qa")]
    _store_summary(
        {
            "code": "cy",
            "qa_companies": len(qa),
            "qa_links": sum(len(row.get("qa") or []) for row in qa),
            "total": len(data),
            "checked": len(data),
            "state": "собрано",
        }
    )


def main():
    import sys

    refresh_cyprus()
    wanted = sys.argv[1:]
    queue = [by_code(code) for code in wanted] if wanted else [country for country in ordered() if country["priority"] < 3 and country["code"] != "cy"]
    for country in queue:
        if country is None:
            continue
        try:
            run_country(country)
        except Exception as exc:
            print(f"skip {country['code']} {type(exc).__name__}: {exc}", flush=True)


def run_parallel(codes):
    countries = [by_code(code) for code in codes if by_code(code)]
    with ThreadPoolExecutor(max_workers=max(1, len(countries))) as pool:
        futures = [pool.submit(resume_open, country) for country in countries]
        for future in as_completed(futures):
            future.result()


if __name__ == "__main__":
    main()
