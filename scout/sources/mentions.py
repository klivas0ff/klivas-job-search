import json
import ssl
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.error import HTTPError
from urllib.parse import quote
from urllib.request import Request, urlopen

from scout.sources.common import PLACE, blank, host_matches_name, host_of, junk_host
from scout.sources.sites import first_live


ROOT = Path(__file__).resolve().parents[2]
CONFIG = ROOT / "data" / "scout" / "discovery_queries.json"
BRANDS = ROOT / "data" / "scout" / "cyprus_brands.json"
NAME_CACHE = ROOT / "data" / "scout" / "seeds" / "name-domains.json"
CACHE_LOCK = threading.Lock()


def _classify(text, fallback):
    if fallback != "mixed":
        return fallback
    lowered = text.lower()
    if any(word in lowered for word in ("casino", "slot", "igaming", "i-gaming", "gambling", "betting", "sportsbook")):
        return "gambling"
    if any(word in lowered for word in ("blockchain", "crypto", "web3", "defi")):
        return "blockchain"
    if any(word in lowered for word in ("game studio", "game developer", "video game", "mobile game")):
        return "gaming"
    return "software"


def _wiki(params):
    request = Request(
        "https://en.wikipedia.org/w/api.php?" + params,
        headers={"User-Agent": "job-search-scout/1.0 (local career research)"},
    )
    for attempt in range(2):
        try:
            with urlopen(request, timeout=25, context=ssl.create_default_context()) as response:
                payload = json.load(response)
            time.sleep(1.0)
            return payload
        except HTTPError as exc:
            if exc.code != 429 or attempt == 1:
                print(f"wiki {exc.code}", flush=True)
                return {}
            time.sleep(20)
    return {}


def _wiki_page(title):
    payload = _wiki(
        "action=query&prop=extracts|extlinks&exintro=1&explaintext=1&ellimit=30&format=json&titles="
        + quote(title)
    )
    pages = (payload.get("query") or {}).get("pages") or {}
    if not pages:
        return {}
    return next(iter(pages.values()))


def _official(title, links):
    for link in links:
        raw = next(iter(link.values()), "")
        if not raw.startswith("http"):
            raw = "https://" + raw
        domain = host_of(raw)
        if not domain or junk_host(domain):
            continue
        if host_matches_name(domain, title):
            return domain
    return ""


def collect_queries(client):
    queries = json.loads(CONFIG.read_text(encoding="utf-8"))["queries"]
    rows = []
    seen_titles = set()
    seen_domains = set()
    for item in queries:
        payload = _wiki("action=query&list=search&srlimit=8&format=json&srsearch=" + quote(item["q"]))
        hits = (payload.get("query") or {}).get("search") or []
        if not hits and not payload:
            print("wiki search stopped", flush=True)
            break
        print(f"query {item['q'][:48]} results {len(hits)}", flush=True)
        for hit in hits:
            title = hit["title"]
            folded = title.lower()
            if title in seen_titles or folded.startswith("list of") or "disambiguation" in folded:
                continue
            seen_titles.add(title)
            page = _wiki_page(title)
            if not page:
                print("wiki page stopped", flush=True)
                return rows
            extract = page.get("extract") or ""
            if not PLACE.search(extract):
                continue
            domain = _official(title, page.get("extlinks") or []) or first_live(client, title.split("(")[0])
            if not domain or junk_host(domain) or domain in seen_domains:
                continue
            seen_domains.add(domain)
            rows.append(
                blank(
                    title.split("(")[0].strip(),
                    domain,
                    _classify(extract, item["sector"]),
                    item["link"],
                    "Open web mention",
                    "https://en.wikipedia.org/wiki/" + quote(title.replace(" ", "_")),
                )
            )
            print(f"  mention {title} -> {domain}", flush=True)
    return rows


def _name_cache():
    if not NAME_CACHE.exists():
        return {}
    return json.loads(NAME_CACHE.read_text(encoding="utf-8"))


def _store_cache(cache):
    NAME_CACHE.parent.mkdir(parents=True, exist_ok=True)
    NAME_CACHE.write_text(json.dumps(cache, ensure_ascii=False, indent=2), encoding="utf-8")


def _resolve_one(client, item, source, cache):
    name = item["name"] if isinstance(item, dict) else item
    sector = item.get("sector", "gaming") if isinstance(item, dict) else "gaming"
    evidence = item.get("evidence", source) if isinstance(item, dict) else source
    label = item.get("source", source) if isinstance(item, dict) else source
    key = name.lower()
    with CACHE_LOCK:
        cached = key in cache
        domain = cache.get(key, "")
    if not cached:
        domain = first_live(client, name)
        if domain and junk_host(domain):
            domain = ""
        with CACHE_LOCK:
            cache[key] = domain or ""
    if not domain:
        print(f"  name {name} unresolved", flush=True)
        return None
    print(f"  name {name} -> {domain}", flush=True)
    return blank(name, domain, sector, "office", label, evidence or source)


def resolve_named(client, names, source):
    if not names:
        return []
    cache = _name_cache()
    with ThreadPoolExecutor(max_workers=8) as pool:
        found = list(pool.map(lambda item: _resolve_one(client, item, source, cache), names))
    _store_cache(cache)
    return [row for row in found if row]


def brand_catalog():
    return json.loads(BRANDS.read_text(encoding="utf-8"))
