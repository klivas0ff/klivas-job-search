"""Find an aggregator ad on the employer's own site, so the candidate can apply there.

Only what the aggregator shows openly is used: employer name and role title. No paywall is opened.
1. the employer boards already read (every posting, offline);
2. the aggregator's own published apply address, where it publishes one;
3. board addresses guessed from the employer name on the public ATS interfaces;
4. the employer's website: careers page, the board it embeds, or a JobPosting on it.
A link is given only when the same employer lists the same role. Anything less is reported as not found.

Usage (from ats_search): python -m claude_scout.discovery.employer ROWS.json  (rows: [{url,title,company,...}])
"""

from __future__ import annotations

import html
import json
import re
import sqlite3
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.parse import urljoin, urlparse

from claude_scout.channels.ats import ADAPTERS, DETAIL_ADAPTERS, boards_in, jobposting_ld
from claude_scout.fetch.http import HttpClient
from claude_scout.policy import geo
from claude_scout.core.keys import company_key, url_key

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "runs" / "employer"
# aggregators and recruiter sites that only repeat other employers' ads
NOT_EMPLOYER_HOSTS = ("djinni.co", "czyjesteldorado.pl",
                      "trulyremotework.com", "solid.jobs", "nodesk.co", "remotive.com", "jobicy.com", "arbeitnow.com")
_NOISE = {"remote", "hybrid", "onsite", "fully", "full", "time", "contract", "m", "f", "d", "x", "w", "k", "all", "genders",
          "in", "the", "a", "at", "for", "and", "based", "only", "emea", "europe", "eu", "worldwide", "anywhere", "freelance"}


def alnum(text: str) -> str:
    return re.sub(r"[^a-z0-9]", "", (text or "").lower())


def name_keys(name: str) -> set[str]:
    plain = re.sub(r"\b(inc|llc|ltd|limited|gmbh|ag|sa|s\.a|sp\. z o\.o|plc|corp|co)\b\.?", " ", (name or "").lower())
    return {k for k in (alnum(name), alnum(plain), company_key(name)) if len(k) >= 3}


def role_words(title: str) -> tuple[frozenset, frozenset]:
    """(words naming the role, countries named in the title)"""
    words = re.findall(r"[a-z0-9+#]+", html.unescape(title or "").lower())
    places = {w: {c for c in geo.countries_in(w.upper() if len(w) <= 3 else w.title()) if c != "Other"} for w in words}
    role = frozenset(w for w in words if w not in _NOISE and not places[w])
    return role, frozenset(c for w in words if w not in _NOISE for c in places[w])


def same_ad(a: str, b: str) -> bool:
    (x, here), (y, there) = role_words(a), role_words(b)
    # "testers wanted in Spain" and "... in Croatia" are two ads, not one
    return bool(x) and x == y and not (here and there and not here & there)


def best(row: dict, postings: list[tuple[str, str, str]]) -> str:
    """postings: (title, url, location). Same role; the posting naming the row's country first."""
    hits = [p for p in postings if same_ad(row["title"], p[0]) and p[1].startswith("https://")]
    where = (row.get("geo") or row.get("location") or "").lower().split(",")[0].strip()
    hits.sort(key=lambda p: not (where and where in (p[2] or "").lower()))
    return hits[0][1] if hits else ""


def known_postings(db: Path) -> dict[str, list]:
    index: dict[str, list] = {}
    con = sqlite3.connect(db, timeout=60)
    for source, url, title, company, location in con.execute(
            "SELECT source, url, title, company, location FROM raw_candidate WHERE source LIKE '%:%'"):
        keys = name_keys(source.partition(":")[2]) | name_keys(company)
        for k in keys:
            index.setdefault(k, []).append((title, url, location))
    con.close()
    return index


def slug_guesses(name: str) -> list[str]:
    words = re.findall(r"[a-z0-9]+", re.sub(r"\b(inc|llc|ltd|limited|gmbh|corp)\b\.?", " ", (name or "").lower()))
    guesses = ["".join(words), "-".join(words), company_key(name)]
    if len(words) > 1 and len(words[0]) >= 5:
        guesses.append(words[0])
    return [g for g in dict.fromkeys(guesses) if len(g) >= 3]


def read_board(client: HttpClient, platform: str, slug: str) -> list:
    extra = ((lambda t: False),) if platform in DETAIL_ADAPTERS else ()
    try:
        postings, err = ADAPTERS[platform](client, slug, *extra)
    except Exception:  # one odd board must not end the search
        return []
    return [] if err else [(p.title, p.url, p.location) for p in postings]


def guess_boards(client: HttpClient, row: dict) -> tuple[str, str]:
    first = row["company"].split()[0].lower() if row["company"].split() else ""
    for slug in slug_guesses(row["company"]):
        for platform in ADAPTERS:
            # workable is rate-limited today; workday and comeet addresses cannot be guessed from a name
            if platform in ("workable", "workday", "comeet"):
                continue
            board = f"{slug}.com" if platform == "zoho" else slug
            postings = read_board(client, platform, board)
            # a one-word guess may be another firm: it needs the full name in the address
            if slug == first and slug not in name_keys(row["company"]):
                continue
            if link := best(row, postings):
                return link, f"{platform}:{board}"
    return "", ""


def from_website(client: HttpClient, row: dict) -> tuple[str, str]:
    key = alnum(re.sub(r"\b(inc|llc|ltd|limited|gmbh|corp)\b\.?", " ", row["company"].lower()))
    names = [g for g in slug_guesses(row["company"]) if alnum(g) == key]
    hosts = [f"{n}{t}" for n in names for t in (".com", ".io", ".ai")]
    if "." in row["company"] and " " not in row["company"].strip():
        hosts.insert(0, row["company"].strip().lower())
    for host in hosts[:6]:
        home = client.get(f"https://{host}/", limit=2_000_000)
        if not home.ok or any(h in home.url for h in NOT_EMPLOYER_HOSTS):
            continue
        titles = re.findall(r"<title[^>]*>(.*?)</title>|og:site_name\"[^>]*content=\"([^\"]+)", home.body, re.S | re.I)
        head = " ".join(x for pair in titles for x in pair)
        if key not in alnum(html.unescape(head)):
            continue  # the address exists but does not name this company
        pages = [urljoin(home.url, html.unescape(h)) for h in
                 re.findall(r'href="([^"#]*(?:career|jobs|join|vacanc|hiring)[^"#]*)"', home.body, re.I)]
        pages = list(dict.fromkeys(pages + [urljoin(home.url, "/careers")]))[:4]
        seen_boards = set()
        for url in pages:
            if not url.startswith("https://"):
                continue
            page = client.get(url, limit=3_000_000)
            if not page.ok:
                continue
            for platform, slug in boards_in(page.url + " " + page.body):
                if (platform, slug) in seen_boards or platform not in ADAPTERS or len(seen_boards) >= 4:
                    continue
                seen_boards.add((platform, slug))
                if link := best(row, read_board(client, platform, slug)):
                    return link, f"site:{host} {platform}:{slug}"
            anchors = [(" ".join(re.sub(r"<[^>]+>", " ", t).split()), urljoin(page.url, html.unescape(h)), "")
                       for h, t in re.findall(r'<a[^>]+href="([^"#]+)"[^>]*>(.*?)</a>', page.body, re.S)]
            if link := best(row, anchors):
                return link, f"site:{host}"
            job = jobposting_ld(page.body)
            if job and same_ad(row["title"], job.get("title") or ""):
                return page.url, f"site:{host}"
    return "", ""


def published_apply(client: HttpClient, row: dict) -> str:
    if urlparse(row["url"]).netloc != "trulyremotework.com":
        return ""
    r = client.get(row["url"] + ".md", limit=2_000_000)
    m = re.search(r"\*\*Apply:\*\* (https://\S+)", r.body if r.ok else "")
    return m.group(1) if m and "trulyremotework.com" not in m.group(1) else ""


def find(rows: list[dict], client: HttpClient, db: Path, log=print, searched: set | None = None) -> dict:
    index = known_postings(db)
    found: dict[str, dict] = {}
    rest = []
    for row in rows:
        postings = [p for k in name_keys(row["company"]) for p in index.get(k, [])]
        if link := published_apply(client, row):
            found[url_key(row["url"])] = {"link": link, "how": "published apply address"}
        elif link := best(row, postings):
            found[url_key(row["url"])] = {"link": link, "how": "employer board already read"}
        else:
            rest.append(row)
    # the stored boards are asked every time (they grow); the network search is done once per ad
    if searched is not None:
        rest = [r for r in rest if url_key(r["url"]) not in searched]
        searched.update(url_key(r["url"]) for r in rest)
    log(f"offline: {len(found)} of {len(rows)}; searching for {len(rest)}", flush=True)

    def search(row):
        link, how = guess_boards(client, row)
        if not link:
            link, how = from_website(client, row)
        return row, link, how

    with ThreadPoolExecutor(8) as pool:
        for n, (row, link, how) in enumerate(pool.map(search, rest), 1):
            if link:
                found[url_key(row["url"])] = {"link": link, "how": how}
            if n % 25 == 0:
                log(f"searched {n}/{len(rest)}, found in total {len(found)}", flush=True)
    return found


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    links_path, searched_path = OUT / "links.json", OUT / "searched.json"
    links = json.loads(links_path.read_text(encoding="utf-8")) if links_path.is_file() else {}
    searched = set(json.loads(searched_path.read_text(encoding="utf-8"))) if searched_path.is_file() else set()
    import sys
    rows = list({url_key(r["url"]): r for r in json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))}.values())
    todo = [r for r in rows if url_key(r["url"]) not in links]
    client = HttpClient(timeout=15, per_host=2, retries=1, backoff=3)
    found = find(todo, client, ROOT / "state" / "scout.sqlite", searched=searched)
    links |= found
    links_path.write_text(json.dumps(links, ensure_ascii=False, indent=1), encoding="utf-8")
    searched_path.write_text(json.dumps(sorted(searched)), encoding="utf-8")
    source = lambda r: urlparse(r["url"]).netloc.removeprefix("www.")
    total = Counter(source(r) for r in rows)
    hit = Counter(source(r) for r in rows if url_key(r["url"]) in links)
    print(json.dumps({"rows": len(rows), "with_company_link": sum(hit.values()), "new_this_run": len(found),
                      "by_source": {s: f"{hit[s]}/{n}" for s, n in total.most_common()}}, ensure_ascii=False))


if __name__ == "__main__":
    main()
