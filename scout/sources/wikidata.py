import json
import re
import ssl
import time
from pathlib import Path
from urllib.parse import quote
from http.client import IncompleteRead
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from scout.sources.common import blank, host_of, junk_host, short_name


ROOT = Path(__file__).resolve().parents[2]
CACHE = ROOT / "data" / "scout" / "seeds" / "wikidata.json"
ENDPOINT = "https://query.wikidata.org/sparql?format=json&query="
QUERY = """
SELECT ?item ?itemLabel ?website ?kind ?industryLabel WHERE {
  {
    ?item wdt:P159 ?loc .
    ?loc wdt:P17 wd:Q229 .
    BIND("office" AS ?kind)
  } UNION {
    ?item wdt:P17 wd:Q229 .
    BIND("registration" AS ?kind)
  }
  OPTIONAL { ?item wdt:P856 ?website }
  OPTIONAL { ?item wdt:P452 ?industry }
  SERVICE wikibase:label { bd:serviceParam wikibase:language "en". }
}
"""


def _fetch():
    request = Request(
        ENDPOINT + quote(QUERY),
        headers={
            "User-Agent": "job-search-scout/1.0 (local career research)",
            "Accept": "application/sparql-results+json",
        },
    )
    with urlopen(request, timeout=90, context=ssl.create_default_context()) as response:
        payload = json.load(response)
    grouped = {}
    for row in payload["results"]["bindings"]:
        item = row["item"]["value"]
        current = grouped.setdefault(
            item,
            {
                "id": item.rsplit("/", 1)[-1],
                "name": row.get("itemLabel", {}).get("value") or "",
                "websites": [],
                "kinds": [],
                "industries": [],
            },
        )
        website = row.get("website", {}).get("value")
        if website and website not in current["websites"]:
            current["websites"].append(website)
        kind = row.get("kind", {}).get("value")
        if kind and kind not in current["kinds"]:
            current["kinds"].append(kind)
        industry = row.get("industryLabel", {}).get("value")
        if industry and industry not in current["industries"] and not industry.startswith("Q"):
            current["industries"].append(industry)
    return list(grouped.values())


def _load(refresh):
    if CACHE.exists() and not refresh:
        return json.loads(CACHE.read_text(encoding="utf-8"))
    rows = _fetch()
    CACHE.parent.mkdir(parents=True, exist_ok=True)
    CACHE.write_text(json.dumps(rows, ensure_ascii=False, indent=2), encoding="utf-8")
    return rows


def _sector(name, industries):
    blob = f"{name} {' '.join(industries)}".lower()
    checks = (
        ("gambling", ("casino", "gambling", "betting", "igaming", "i-gaming", "sportsbook", "lottery")),
        ("blockchain", ("blockchain", "cryptocurrency", "crypto")),
        ("gaming", ("video game", "game developer", "game publisher", "computer game")),
        ("fintech", ("financial", "bank", "payment", "fintech", "forex", "broker", "insurance")),
        ("software", ("software", "information technology", "internet", "computer", "telecommunication")),
    )
    for sector, words in checks:
        if any(word in blob for word in words):
            return sector
    return ""


def _domain(name, websites):
    hosts = []
    for website in websites:
        if not website.startswith("http"):
            website = "https://" + website
        host = host_of(website)
        if host and not junk_host(host) and host not in hosts:
            hosts.append(host)
    if not hosts:
        return ""
    folded = short_name(name).lower().replace(" ", "")
    for host in hosts:
        if folded and folded[:6] in host.replace("-", ""):
            return host
    return min(hosts, key=len)


_EVENT = re.compile(
    r"\b(conference|championship|tournament|olympiad|festival|cup|season)\b",
    re.I,
)


def _query(qid, limit, offset):
    return f"""
SELECT ?item ?website ?name WHERE {{
  {{
    SELECT ?item ?website WHERE {{
      ?item wdt:P159 ?loc .
      ?loc wdt:P17 wd:{qid} .
      ?item wdt:P856 ?website .
    }}
    LIMIT {limit}
    OFFSET {offset}
  }}
  OPTIONAL {{ ?item rdfs:label ?name . FILTER(LANG(?name) = "en") }}
}}
"""


def _bindings(query):
    request = Request(
        ENDPOINT + quote(query),
        headers={
            "User-Agent": "job-search-scout/1.0 (local career research)",
            "Accept": "application/sparql-results+json",
        },
    )
    last = None
    for attempt in range(4):
        try:
            with urlopen(request, timeout=90, context=ssl.create_default_context()) as response:
                payload = json.loads(response.read().decode("utf-8"))
            return payload["results"]["bindings"]
        except HTTPError as exc:
            last = exc
            if exc.code == 429 and attempt < 3:
                print("  wikidata просит подождать минуту", flush=True)
                time.sleep(70)
                continue
            break
        except (IncompleteRead, URLError, TimeoutError, json.JSONDecodeError) as exc:
            last = exc
            time.sleep(5)
    raise last


def _fetch_query(qid):
    grouped = {}
    offset = 0
    page = 400
    while offset < 800:
        rows = _bindings(_query(qid, page, offset))
        print(f"  wikidata offset {offset} rows {len(rows)}", flush=True)
        if not rows:
            break
        for row in rows:
            item = row["item"]["value"]
            current = grouped.setdefault(
                item,
                {
                    "id": item.rsplit("/", 1)[-1],
                    "name": row.get("name", {}).get("value") or "",
                    "websites": [],
                    "kinds": ["office"],
                    "industries": [],
                },
            )
            website = row.get("website", {}).get("value")
            if website and website not in current["websites"]:
                current["websites"].append(website)
            industry = row.get("industryLabel", {}).get("value")
            if industry and industry not in current["industries"] and not industry.startswith("Q"):
                current["industries"].append(industry)
        if len(rows) < page:
            break
        offset += page
    return list(grouped.values())


def collect_country(qid, country_name, cache, refresh=False):
    cache = Path(cache)
    if cache.exists() and not refresh:
        items = json.loads(cache.read_text(encoding="utf-8"))
    else:
        items = _fetch_query(qid)
        cache.parent.mkdir(parents=True, exist_ok=True)
        cache.write_text(json.dumps(items, ensure_ascii=False), encoding="utf-8")
    rows = []
    for item in items:
        name = item.get("name") or ""
        if not name or name.startswith("Q") or _EVENT.search(name):
            continue
        domain = _domain(name, item.get("websites") or [])
        if not domain:
            continue
        rows.append(
            blank(
                name,
                domain,
                _sector(name, item.get("industries") or []),
                "office",
                f"Wikidata headquarters in {country_name}",
                f"https://www.wikidata.org/wiki/{item['id']}",
            )
        )
    return rows


def collect(refresh=False):
    rows = []
    for item in _load(refresh):
        domain = _domain(item["name"], item["websites"])
        if not domain:
            continue
        kind = "office" if "office" in item["kinds"] else "registration"
        source = "Wikidata headquarters in Cyprus" if kind == "office" else "Wikidata country Cyprus"
        rows.append(
            blank(
                item["name"],
                domain,
                _sector(item["name"], item["industries"]),
                kind,
                source,
                f"https://www.wikidata.org/wiki/{item['id']}",
            )
        )
    return rows
