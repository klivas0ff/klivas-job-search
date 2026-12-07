import json
import time
from pathlib import Path
from urllib.parse import quote

from scout.http_client import HttpClient
from scout.qa_match import load_role
from scout.v2_match import job_kind, workplace as workplace_of
from scout.v2_places import country_in, outside_region
from scout.v2_run import _job


OUT = Path(__file__).resolve().parents[1] / "out" / "scout"
PLACES = (
    "Cyprus",
    "Remote",
    "United Kingdom",
    "Ireland",
    "Germany",
    "Poland",
    "Netherlands",
    "Sweden",
    "Norway",
    "Denmark",
    "Finland",
    "Switzerland",
    "Austria",
    "Belgium",
    "France",
    "Luxembourg",
    "Spain",
    "Portugal",
    "Italy",
    "Estonia",
    "Latvia",
    "Lithuania",
    "Czech Republic",
    "Romania",
    "Ukraine",
    "Georgia",
    "United Arab Emirates",
    "Israel",
    "United States",
    "Canada",
    "Greece",
    "Malta",
)
WORDS = ("QA", "Quality Assurance", "Manual Tester", "Game Tester")


def search(client, role, place, word, remote=False, start=0, workplace=None):
    location = quote(place)
    keyword = quote(word)
    # LinkedIn f_WT: 1=onsite, 2=remote, 3=hybrid. remote=True keeps legacy f_WT=2.
    if workplace in ("onsite", "on-site", "1"):
        extra = "&f_WT=1"
    elif workplace in ("hybrid", "3"):
        extra = "&f_WT=3"
    elif workplace in ("remote", "2") or remote:
        extra = "&f_WT=2"
    else:
        extra = ""
    page = f"&start={start}" if start else ""
    url = f"https://www.linkedin.com/jobs/search/?keywords={keyword}&location={location}{extra}{page}&f_TPR=r2592000"
    fetched = client.get(url, limit=160_000, timeout=12)
    rows = []
    if fetched["status"] != 200:
        return rows, fetched["status"]
    import re

    block = re.search(r'<script type="application/ld\+json">\s*(.*?)\s*</script>', fetched["body"] or "", re.S)
    if not block:
        return rows, fetched["status"]
    try:
        payload = json.loads(block.group(1))
    except json.JSONDecodeError:
        return rows, fetched["status"]
    for item in payload.get("itemListElement") or []:
        card = (item.get("description") or "").strip()
        if outside_region(item.get("url"), card):
            continue
        built = _job(item.get("name"), item.get("url"), item.get("disambiguatingDescription") or "", card, "LinkedIn", role)
        if built and built["kind"] in ("qa", "pm"):
            built["workplace"] = workplace_of(card)
            country = country_in(card) or ("" if place == "Remote" else place)
            built["geo"] = "Remote" if built["workplace"] == "remote" and not country else country
            rows.append(built)
    return rows, fetched["status"]


def main():
    role = load_role()
    client = HttpClient(timeout=12, per_host=1)
    found = []
    report = []
    for place in PLACES:
        for word in WORDS:
            for remote in (False, True):
                for start in (0, 25):
                    rows, status = search(client, role, place, word, remote, start)
                    label = f"{word} @ {place}" + (" remote" if remote else "") + (f" p{start}" if start else "")
                    report.append({"query": label, "http": status, "qa": len(rows)})
                    found.extend(rows)
                    print(f"{status} qa={len(rows)} {label}", flush=True)
                    time.sleep(0.35)
                    if status in (429, 999):
                        time.sleep(8)
    (OUT / "v2-linkedin.json").write_text(json.dumps({"report": report, "jobs": found}, ensure_ascii=False), encoding="utf-8")
    print(json.dumps({"queries": len(report), "rows": len(found), "kept_http": sum(1 for row in report if row["http"] == 200)}, ensure_ascii=False), flush=True)


if __name__ == "__main__":
    main()
