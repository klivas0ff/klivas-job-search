import json
import re
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

from scout.discover import load_terms
from scout.logio import append_jsonl
from scout.http_client import HttpClient
from scout.html_page import write_page
from scout.qa_match import load_role
from scout.scan import discover_career, evaluate
from scout.sources.common import PLACE, blank, merge_record, name_tokens
from scout.sources.fliarbi import directory_names, voice_names
from scout.sources.mentions import brand_catalog, collect_queries, resolve_named
from scout.sources.associations import techisland_rows
from scout.sources.registers import cbc_rows, cysec_rows
from scout.sources.wikidata import collect as wikidata_rows


ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "out" / "scout"
PRIOR = OUT / "cyprus-run.jsonl"
WIDE_JSON = OUT / "cyprus-companies.json"
WIDE_LOG = OUT / "cyprus-wide.jsonl"
PAGE = OUT / "cyprus.html"

STATUS_TEXT = {
    "qa_found": "QA-роли ниже",
    "no_qa": "Открытые роли прочитаны, QA в заголовках нет",
    "no_open_roles": "Страница карьеры есть, список вакансий не прочитался",
    "no_career_page": "Страница карьеры не найдена",
    "blocked": "Сайт отказал в запросе",
    "unreachable": "Сайт не открылся",
}


def _known_name(store, name):
    tokens = name_tokens(name)
    if not tokens:
        return False
    for row in store.values():
        blob = f"{row['name']} {row['domain']}".lower()
        if any(token in blob for token in tokens):
            return True
    return False


def _prior():
    found = {}
    for path in (PRIOR, WIDE_LOG):
        if not path.exists():
            continue
        for line in path.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            row = json.loads(line)
            if row.get("domain"):
                found[row["domain"]] = row
    return found


def _scan_one(company, terms, role):
    client = HttpClient(timeout=8, per_host=2)
    found = discover_career(client, company, terms, allow_search=False)
    return evaluate(company, found, role)


def _known_operators():
    path = ROOT / "data" / "scout" / "seeds" / "cyprus_extra.json"
    mapping = {"igaming": "gambling", "product": "software", "bank": "fintech"}
    rows = []
    for item in json.loads(path.read_text(encoding="utf-8")):
        sector = mapping.get(item["sector"], item["sector"])
        rows.append(
            blank(
                item["name"],
                item["domain"],
                sector,
                "office",
                "Known Cyprus-linked operators",
                f"https://{item['domain']}/",
            )
        )
    return rows


def collect():
    client = HttpClient(timeout=10, per_host=6)
    store = {}
    print("known operators", flush=True)
    for row in _known_operators():
        merge_record(store, row)
    print("wikidata", flush=True)
    wiki = wikidata_rows()
    print(f"  wikidata websites {len(wiki)}", flush=True)
    for row in wiki:
        merge_record(store, row)
    print("directories", flush=True)
    pending = [item for item in directory_names(client) if not _known_name(store, item["name"])]
    print("voice", flush=True)
    for name in voice_names(client):
        if _known_name(store, name):
            continue
        pending.append(
            {
                "name": name,
                "sector": "gambling",
                "evidence": "https://igamingvoice.com/",
                "source": "iGaming Voice directory",
            }
        )
    print(f"resolve directory names {len(pending)}", flush=True)
    for row in resolve_named(client, pending, "Cyprus directory"):
        merge_record(store, row)
    print("brands", flush=True)
    brands = [item for item in brand_catalog() if not _known_name(store, item["name"])]
    for row in resolve_named(client, brands, "Public Cyprus coverage"):
        merge_record(store, row)
    print("web mentions", flush=True)
    for row in collect_queries(client):
        merge_record(store, row)
    print("techisland", flush=True)
    island = techisland_rows(client)
    print(f"  techisland websites {len(island)}", flush=True)
    for row in island:
        merge_record(store, row)
    print("cysec", flush=True)
    for row in cysec_rows():
        merge_record(store, row)
    print("cbc", flush=True)
    for row in cbc_rows(client):
        merge_record(store, row)
    return list(store.values())


def _tag_places(company):
    for job in company.get("qa") or []:
        location = job.get("location") or ""
        if PLACE.search(location) and "vacancy" not in company["links"]:
            company["links"].append("vacancy")
        if re.search(r"\bremote\b", location, re.I) and "remote" not in company["links"]:
            company["links"].append("remote")


def attach_prior(companies, prior):
    for company in companies:
        previous = prior.get(company["domain"])
        if not previous:
            company["qa"] = []
            company["scan"] = "ещё не открывали"
            continue
        company["qa"] = previous.get("qa") or []
        company["scan"] = STATUS_TEXT.get(previous.get("status"), previous.get("status") or "")
        _tag_places(company)


def scan_missing(companies, prior):
    terms = load_terms()
    role = load_role()
    pending = []
    for company in companies:
        if company["domain"] in prior:
            continue
        sectors = set(company.get("sectors") or [])
        sources = set(company.get("sources") or [])
        industry = sectors.intersection({"gaming", "gambling", "blockchain", "crypto"})
        licensed = sources.intersection(
            {"CBC electronic money institutions", "CBC payment institutions"}
        )
        directory_software = "software" in sectors and sources.intersection(
            {
                "Fliarbi Cyprus directory",
                "Open web mention",
                "Known Cyprus-linked operators",
                "Public Cyprus coverage",
                "iGaming Voice directory",
                "TechIsland members",
            }
        )
        if not industry and not directory_software and not licensed:
            continue
        pending.append(company)
    print(f"scan {len(pending)} new industry sites", flush=True)
    if not pending:
        return
    with ThreadPoolExecutor(max_workers=28) as pool:
        futures = {pool.submit(_scan_one, company, terms, role): company for company in pending}
        done = 0
        for future in as_completed(futures):
            company = futures[future]
            done += 1
            try:
                row = future.result()
            except Exception as exc:
                row = {"domain": company["domain"], "status": "unreachable", "qa": [], "error": type(exc).__name__}
            company["qa"] = row.get("qa") or []
            company["scan"] = STATUS_TEXT.get(row.get("status"), row.get("status") or "")
            _tag_places(company)
            append_jsonl(WIDE_LOG, row)
            print(
                f"[{done}/{len(pending)}] {company['domain']} {row.get('status')} qa={len(company['qa'])}",
                flush=True,
            )


def collapse_same_jobs(companies):
    kept = []
    seen = set()
    for row in companies:
        urls = tuple(sorted(job.get("url") or "" for job in row.get("qa") or []))
        if not urls:
            kept.append(row)
            continue
        key = (row["name"].lower(), urls)
        if key in seen:
            continue
        seen.add(key)
        kept.append(row)
    return kept


def main():
    companies = collapse_same_jobs(collect())
    companies.sort(key=lambda item: item["name"].lower())
    OUT.mkdir(parents=True, exist_ok=True)
    WIDE_JSON.write_text(json.dumps(companies, ensure_ascii=False, indent=2), encoding="utf-8")
    prior = _prior()
    attach_prior(companies, prior)
    scan_missing(companies, prior)
    write_page(PAGE, companies)
    focus = [row for row in companies if set(row["sectors"]).intersection({"gaming", "gambling", "blockchain", "crypto"})]
    print(
        json.dumps(
            {
                "companies": len(companies),
                "focus": len(focus),
                "with_qa": sum(1 for row in companies if row.get("qa")),
                "page": str(PAGE),
            }
        ),
        flush=True,
    )


if __name__ == "__main__":
    main()
