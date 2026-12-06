import argparse
import json
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

from scout.discover import load_terms
from scout.logio import append_jsonl
from scout.http_client import HttpClient
from scout.qa_match import load_role
from scout.report import write_markdown
from scout.scan import discover_career, evaluate
from scout.seed import build_seed


ROOT = Path(__file__).resolve().parents[1]
OUT_DIR = ROOT / "out" / "scout"


def _run_one(company, terms, role, allow_search):
    client = HttpClient(timeout=8, per_host=2)
    found = discover_career(client, company, terms, allow_search=allow_search)
    return evaluate(company, found, role)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--workers", type=int, default=40)
    parser.add_argument("--limit", type=int, default=0)
    parser.add_argument("--smoke", action="store_true")
    parser.add_argument("--no-search", action="store_true")
    parser.add_argument("--refresh-seed", action="store_true")
    args = parser.parse_args()
    terms = load_terms()
    role = load_role()
    if args.smoke:
        companies = [
            {"name": "Nexters", "domain": "nexters.com", "sector": "gaming", "source": "smoke"},
            {"name": "payabl", "domain": "payabl.com", "sector": "fintech", "source": "smoke"},
            {"name": "Pepperstone", "domain": "pepperstone.com", "sector": "fintech", "source": "smoke"},
            {"name": "Tickmill", "domain": "tickmill.com", "sector": "fintech", "source": "smoke"},
            {"name": "eToro", "domain": "etoro.com", "sector": "fintech", "source": "smoke"},
        ]
    else:
        companies = build_seed(refresh=args.refresh_seed or not (ROOT / "data/scout/seeds/cyprus.json").exists())
    if args.limit:
        companies = companies[: args.limit]
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    log_path = OUT_DIR / "cyprus-run.jsonl"
    log_path.write_text("", encoding="utf-8")
    rows = []
    total = len(companies)
    print(f"companies {total} workers {args.workers}", flush=True)
    with ThreadPoolExecutor(max_workers=args.workers) as pool:
        futures = {
            pool.submit(_run_one, company, terms, role, not args.no_search): company
            for company in companies
        }
        for index, future in enumerate(as_completed(futures), start=1):
            company = futures[future]
            try:
                row = future.result()
            except Exception as exc:
                row = {
                    "name": company["name"],
                    "domain": company["domain"],
                    "sector": company.get("sector") or "",
                    "source": company.get("source") or "",
                    "status": "unreachable",
                    "method": "",
                    "career_url": "",
                    "open_roles": 0,
                    "qa": [],
                    "error": type(exc).__name__,
                }
            rows.append(row)
            append_jsonl(log_path, row)
            print(
                f"[{index}/{total}] {row['domain']} {row['status']} open={row['open_roles']} qa={len(row['qa'])}",
                flush=True,
            )
    report = OUT_DIR / "cyprus-qa.md"
    write_markdown(report, rows)
    summary = {
        "checked": len(rows),
        "qa_companies": sum(1 for row in rows if row["qa"]),
        "qa_links": sum(len(row["qa"]) for row in rows),
    }
    (OUT_DIR / "cyprus-summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    print(json.dumps(summary), flush=True)
    print(report, flush=True)


if __name__ == "__main__":
    main()
