import json
import re
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from urllib.parse import quote, unquote, urljoin, urlparse

from scout.http_client import HttpClient
from scout.sources.common import blank, host_matches_name, host_of, junk_host, merge_record, short_name


ROOT = Path(__file__).resolve().parents[2]
LISTS = ROOT / "data" / "scout" / "open_lists.json"
SKIP_PARTS = (
    "wikipedia.org",
    "wikimedia.org",
    "wikidata.org",
    "mediawiki.org",
    "archive.org",
    "web.archive.org",
    "doi.org",
    "viaf.org",
    "worldcat.org",
    "creativecommons.org",
    "google.",
    "facebook.com",
    "instagram.com",
    "linkedin.com",
    "youtube.com",
    "twitter.com",
    "x.com",
    "t.me",
    "discord.com",
    "discord.gg",
    "apple.com",
    "microsoft.com",
    "github.com",
    "schema.org",
    "w3.org",
)
SITE_LABEL = re.compile(
    r"(official website|website|strona internetowa|oficjalna strona|sito ufficiale|site officiel|webseite|sitio web)",
    re.I,
)
SKIP_CATEGORY = re.compile(r"people|personnel|employees|templates|stubs|lists of", re.I)
GENERIC_LINK = re.compile(r"^(read more|visit website|website|home|more|bluesky|facebook|linkedin)$", re.I)


def load_lists(path=LISTS):
    if not path.exists():
        return {}
    return json.loads(path.read_text(encoding="utf-8"))


def _blocked(host):
    host = host or ""
    return junk_host(host) or any(part in host for part in SKIP_PARTS)


def _wiki_url(lang, title):
    slug = quote(title.replace(" ", "_"), safe=":/()")
    return f"https://{lang}.wikipedia.org/wiki/{slug}"


def _region(html, element_id, followers):
    start = html.find(f'id="{element_id}"')
    if start < 0:
        return ""
    end = len(html)
    for follower in followers:
        pos = html.find(f'id="{follower}"', start + len(element_id))
        if pos > start:
            end = min(end, pos)
    return html[start:end]


def _titled_links(fragment, lang):
    found = []
    seen = set()
    for match in re.finditer(r'<a href="(/wiki/[^"#]+)"[^>]*title="([^"]+)"', fragment):
        href, title = match.group(1), match.group(2)
        target = unquote(href[len("/wiki/"):])
        if ":" in target or title in seen:
            continue
        if title in seen:
            continue
        seen.add(title)
        found.append((title, f"https://{lang}.wikipedia.org{href}"))
    return found


def _category_links(fragment):
    found = []
    for match in re.finditer(r'<a href="/wiki/([^"#]+)"[^>]*title="([^"]+)"', fragment):
        slug, title = unquote(match.group(1)), match.group(2)
        if slug.startswith("Category:") or slug.startswith("Kategoria:"):
            found.append(title)
    return found


def _next_page(html, current):
    match = re.search(r'href="([^"]*pagefrom=[^"]+)"', html)
    if not match:
        return ""
    return urljoin(current, match.group(1).replace("&amp;", "&"))


def category_pages(client, lang, title):
    pages = []
    seen_cats = set()
    queue = [(title, 0)]
    while queue:
        current, depth = queue.pop(0)
        if current in seen_cats or SKIP_CATEGORY.search(current):
            continue
        seen_cats.add(current)
        url = _wiki_url(lang, current)
        for _ in range(4):
            fetched = client.get(url, limit=400_000, timeout=20)
            if fetched["status"] == 429:
                time.sleep(8)
                continue
            html = fetched.get("body") or ""
            if fetched["status"] != 200 or not html:
                break
            pages.extend(_titled_links(_region(html, "mw-pages", ("mw-category-media", "catlinks")), lang))
            if depth < 1:
                for child in _category_links(_region(html, "mw-subcategories", ("mw-pages",))):
                    if child not in seen_cats:
                        queue.append((child, depth + 1))
            url = _next_page(html, fetched.get("url") or url)
            if not url:
                break
    unique = []
    seen = set()
    for name, link in pages:
        if name in seen:
            continue
        seen.add(name)
        unique.append((name, link))
    return unique


def _external(tag):
    match = re.search(r'href="(https?://[^"]+)"', tag)
    if not match:
        return ""
    return match.group(1).replace("&amp;", "&")


def official_host(html, name):
    for match in re.finditer(r"<th\b[^>]*>[\s\S]{0,240}?</th>", html, re.I):
        label = re.sub(r"<[^>]+>", " ", match.group(0))
        if not SITE_LABEL.search(label):
            continue
        window = html[match.end():match.end() + 700]
        for tag in re.findall(r"<a\b[^>]{0,400}>", window, re.I):
            href = _external(tag)
            host = host_of(href)
            if host and not _blocked(host):
                return host
    for tag in re.findall(r"<a\b[^>]{0,400}>", html[:180_000], re.I):
        if "external" not in tag:
            continue
        href = _external(tag)
        host = host_of(href)
        if host and not _blocked(host) and host_matches_name(host, name):
            return host
    return ""


def _article(item):
    name, url, sector, source = item
    client = HttpClient(timeout=12, per_host=1)
    fetched = client.get(url, limit=280_000, timeout=15)
    if fetched["status"] != 200 or not fetched.get("body"):
        return None
    host = official_host(fetched["body"], name)
    if not host:
        return None
    return blank(short_name(name), host, sector, "office", source, url)


def wikipedia_rows(client, groups):
    tasks = []
    seen = set()
    for group in groups:
        lang = group["lang"]
        sector = group.get("sector") or "software"
        source = f"Wikipedia {lang}:{group['title'].split(':', 1)[-1]}"
        for name, url in category_pages(client, lang, group["title"]):
            if name in seen:
                continue
            seen.add(name)
            tasks.append((name, url, sector, source))
    rows = []
    with ThreadPoolExecutor(max_workers=4) as pool:
        futures = [pool.submit(_article, item) for item in tasks]
        for future in as_completed(futures):
            row = future.result()
            if row:
                rows.append(row)
    print(f"  wikipedia articles {len(tasks)} with site {len(rows)}", flush=True)
    return rows


def _anchor_name(tag, inner):
    alt = re.search(r'alt="([^"]+)"', tag + inner)
    text = re.sub(r"<[^>]+>", " ", inner)
    text = re.sub(r"\s+", " ", text).strip()
    if text and not GENERIC_LINK.match(text) and len(text) > 1:
        return text[:80]
    if alt:
        return re.sub(r"\s+", " ", alt.group(1)).strip()[:80]
    return ""


def directory_rows(client, directories):
    rows = []
    for entry in directories:
        fetched = client.get(entry["url"], limit=300_000, timeout=15)
        html = fetched.get("body") or ""
        if fetched["status"] != 200 or not html:
            print(f"  directory down {entry['url']} {fetched['status']}", flush=True)
            continue
        own = host_of(entry["url"])
        skipped = {host.lower() for host in entry.get("skip_hosts") or []}
        skipped.add(own)
        found = 0
        for match in re.finditer(r"<a\b([^>]{0,500})>([\s\S]{0,300}?)</a>", html, re.I):
            href = _external("<a " + match.group(1) + ">")
            host = host_of(href)
            if not host or host in skipped or _blocked(host):
                continue
            if host.endswith((".gov.pl", ".gov.uk", ".edu.pl", ".ac.uk")):
                continue
            name = _anchor_name(match.group(1), match.group(2)) or host.split(".")[0]
            rows.append(blank(name, host, entry.get("sector") or "software", "office", entry.get("source") or "directory", href))
            found += 1
        print(f"  directory {entry.get('source')} links {found}", flush=True)
    return rows


def collect_open(code, client=None):
    spec = (load_lists().get(code) or {})
    if not spec:
        return []
    client = client or HttpClient(timeout=15, per_host=1)
    store = {}
    for row in directory_rows(client, spec.get("directories") or []):
        merge_record(store, row)
    for row in wikipedia_rows(client, spec.get("wikipedia") or []):
        merge_record(store, row)
    return list(store.values())
