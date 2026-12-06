import json
import re
import threading
import time
from html import unescape
from pathlib import Path
from urllib.parse import quote, urljoin, urlparse

from scout.career_lexicon import (
    ATS_HOSTS,
    anchor_hit,
    confirms_career,
    embedded_career_urls,
    folded_host,
    host_kind,
    page_title,
    rank_career,
)


ROOT = Path(__file__).resolve().parents[1]
TERMS_PATH = ROOT / "data" / "scout" / "career_tokens.json"
SEARCH_LOCK = threading.Lock()
LAST_SEARCH = {"at": 0.0}

JOB_BOARDS = (
    "linkedin.com",
    "indeed.com",
    "glassdoor.",
    "djinni.co",
    "wellfound.com",
    "seek.com",
    "monster.com",
    "ziprecruiter.com",
    "simplyhired.com",
    "jooble.org",
    "talent.com",
    "dice.com",
)


def load_terms(path=TERMS_PATH):
    data = json.loads(path.read_text(encoding="utf-8"))
    tokens = tuple(token.lower() for token in data["path_tokens"])
    phrases = tuple(sorted({phrase.lower() for phrase in data.get("anchor_phrases") or []}, key=len, reverse=True))
    return {
        "tokens": tokens,
        "strong": tokens,
        "probes": tuple(data["probe_paths"]),
        "reject": tuple(part.lower() for part in data["reject_path_parts"]),
        "host_labels": tuple(label.lower() for label in data.get("host_labels") or []),
        "soft_labels": tuple(label.lower() for label in data.get("soft_labels") or []),
        "anchor_phrases": phrases,
        "sitemap_paths": tuple(data.get("sitemap_paths") or []),
    }


def origin_of(url):
    parsed = urlparse(url)
    if not parsed.scheme or not parsed.netloc:
        return ""
    return f"{parsed.scheme}://{parsed.netloc}"


def path_of(url):
    path = urlparse(url).path or "/"
    if path != "/" and path.endswith("/"):
        path = path[:-1]
    return path.lower()


def _rejected(path, terms):
    return any(part in path for part in terms["reject"])


def _has_token(value, terms):
    text = value.lower()
    return any(token in text for token in terms["tokens"])


def link_is_career(href, text, terms):
    if not href or href.startswith(("#", "mailto:", "javascript:", "tel:")):
        return False
    path = path_of(href) if "://" in href else href.lower()
    if _rejected(path, terms) and host_kind(urlparse(href).netloc, terms) != "ats":
        return False
    if anchor_hit(text, terms):
        return True
    return rank_career(href if "://" in href else "https://local" + href, terms, text) >= 16


def looks_like_career(requested, fetched, terms):
    if fetched["status"] != 200 or not fetched["body"]:
        return False
    title = page_title(fetched["body"])
    if any(flag in title for flag in ("404", "not found", "page doesn't exist", "page does not exist")):
        return False
    final_path = path_of(fetched["url"])
    asked = path_of(requested)
    final_kind = host_kind(urlparse(fetched["url"]).netloc, terms)
    if final_path in ("", "/") and asked not in ("", "/") and final_kind not in ("ats", "career"):
        return False
    if rank_career(fetched["url"], terms) >= 16 or rank_career(requested, terms) >= 16:
        return True
    return confirms_career(fetched["url"], fetched["body"], terms)


def _anchors(html):
    sample = html[:250_000]
    for match in re.finditer(r"<a\b[^>]{0,500}?href=[\"']([^\"']+)[\"'][^>]{0,300}?>", sample, re.I):
        tail = sample[match.end():match.end() + 160]
        text = tail.split("</a>")[0]
        yield match.group(1), text


def harvest_links(html, base, terms):
    found = []
    seen = set()
    for href, text in _anchors(html):
        absolute = urljoin(base, href.strip())
        plain = re.sub(r"<[^>]+>", " ", text)
        plain = re.sub(r"\s+", " ", plain).strip()
        if not link_is_career(absolute, plain, terms):
            continue
        if rank_career(absolute, terms, plain) < 16:
            continue
        key = absolute.split("#")[0]
        if key in seen:
            continue
        seen.add(key)
        found.append(key)
    for url in embedded_career_urls(html, terms):
        key = url.split("#")[0]
        if key in seen:
            continue
        seen.add(key)
        found.append(key)
    found.sort(key=lambda item: rank_career(item, terms), reverse=True)
    return found[:12]


def _sitemap_blobs(client, home, terms):
    blobs = []
    seen = set()
    robots = client.get(home + "/robots.txt", limit=80_000)
    maps = []
    if robots["status"] == 200:
        maps.extend(re.findall(r"(?i)sitemap:\s*(\S+)", robots["body"]))
    for path in terms.get("sitemap_paths") or ():
        maps.append(home + path)
    for item in maps:
        url = item.strip()
        if url in seen:
            continue
        seen.add(url)
        if len(blobs) >= 4:
            break
        fetched = client.get(url, limit=400_000)
        if fetched["status"] != 200 or not fetched["body"]:
            continue
        body = fetched["body"]
        blobs.append(body)
        if "<sitemapindex" in body.lower() or "<sitemap>" in body.lower():
            locs = re.findall(r"<loc>\s*([^<]+)\s*</loc>", body, re.I)
            named = [loc for loc in locs if rank_career(loc, terms) >= 16 or _has_token(loc, terms)]
            for loc in (named or locs)[:3]:
                if len(blobs) >= 6:
                    break
                child = loc.strip()
                if child in seen:
                    continue
                seen.add(child)
                nested = client.get(child, limit=400_000)
                if nested["status"] == 200 and nested["body"]:
                    blobs.append(nested["body"])
    return blobs


def sitemap_hits(client, home_url, terms):
    home = origin_of(home_url)
    if not home:
        return []
    hits = []
    seen = set()
    for blob in _sitemap_blobs(client, home, terms):
        locs = re.findall(r"<loc>\s*([^<]+)\s*</loc>", blob, re.I)
        if not locs:
            for href, text in _anchors(blob):
                absolute = urljoin(home + "/", href.strip())
                if rank_career(absolute, terms, text) < 16:
                    continue
                locs.append(absolute)
        for loc in locs[:2500]:
            url = loc.strip()
            if rank_career(url, terms) < 16:
                continue
            if url in seen:
                continue
            seen.add(url)
            hits.append(url.split("#")[0])
    hits.sort(key=lambda item: rank_career(item, terms), reverse=True)
    return hits[:12]


def probe_hosts(client, home_url, terms):
    host = folded_host(urlparse(home_url).netloc)
    if not host:
        return []
    soft = set(terms.get("soft_labels") or ())
    labels = ("careers", "jobs", "career", "job", "talent", "join", "team")
    for label in labels:
        if host.startswith(label + "."):
            continue
        url = f"https://{label}.{host}/"
        fetched = client.get(url, limit=120_000, timeout=4)
        if fetched["status"] != 200 or not fetched["body"]:
            continue
        final = (fetched.get("url") or url).split("#")[0]
        if label in soft or label == "team":
            if confirms_career(final, fetched["body"], terms):
                return [final]
            continue
        if looks_like_career(url, fetched, terms):
            return [final]
    return []


def probe_paths(client, home_url, terms, limit=None):
    home = origin_of(home_url)
    if not home:
        return []
    found = []
    paths = terms["probes"][:limit] if limit else terms["probes"]
    for path in paths:
        url = home + path
        fetched = client.get(url, limit=180_000)
        if looks_like_career(url, fetched, terms):
            found.append(fetched["url"].split("#")[0])
            break
    return found


def _item_field(fragment, tag):
    match = re.search(rf"<{tag}>(.*?)</{tag}>", fragment, re.S)
    if not match:
        return ""
    return unescape(re.sub(r"\s+", " ", match.group(1))).strip()


def search_hits(client, query):
    quoted = quote(query)
    with SEARCH_LOCK:
        wait = 0.9 - (time.monotonic() - LAST_SEARCH["at"])
        if wait > 0:
            time.sleep(wait)
        fetched = client.get(
            f"https://www.bing.com/search?q={quoted}&format=rss&count=10",
            limit=80_000,
        )
        LAST_SEARCH["at"] = time.monotonic()
    if fetched["status"] != 200 or "<item>" not in fetched["body"]:
        return []
    hits = []
    seen = set()
    for fragment in re.findall(r"<item>(.*?)</item>", fetched["body"], re.S):
        url = _item_field(fragment, "link")
        if not url.startswith("http") or url in seen:
            continue
        host = urlparse(url).netloc.lower()
        if "bing.com" in host:
            continue
        seen.add(url)
        hits.append(
            {
                "url": url,
                "title": _item_field(fragment, "title"),
                "description": _item_field(fragment, "description"),
            }
        )
        if len(hits) >= 8:
            break
    return hits


def search_web(client, query):
    return [hit["url"] for hit in search_hits(client, query)]


def search_career(client, name, domain, terms):
    brand = re.sub(r"\b(ltd|limited|plc|llc|inc|gmbh|cif|c\.i\.f)\b\.?", "", name, flags=re.I)
    brand = re.sub(r"\([^)]*\)", " ", brand)
    brand = " ".join(brand.split())
    if len(brand) < 3:
        brand = domain.split(".")[0]
    domain_l = domain.lower()
    if domain_l.startswith("www."):
        domain_l = domain_l[4:]
    brand_token = max(re.findall(r"[a-z0-9]{5,}", brand.lower()) or [""], key=len)
    picked = []
    for url in search_web(client, f"{brand} jobs"):
        if not url.startswith("http"):
            continue
        host = urlparse(url).netloc.lower()
        if host.startswith("www."):
            host = host[4:]
        if any(board in host for board in JOB_BOARDS):
            continue
        on_domain = host == domain_l or host.endswith("." + domain_l)
        ats = any(
            marker in host
            for marker in (
                "greenhouse.io",
                "lever.co",
                "ashbyhq.com",
                "bamboohr.com",
                "workable.com",
                "recruitee.com",
                "teamtailor.com",
                "smartrecruiters.com",
                "personio.com",
                "personio.de",
                "comeet.com",
                "myworkdayjobs.com",
            )
        )
        if on_domain and rank_career(url, terms) >= 0:
            picked.append(url.split("#")[0])
        elif ats and brand_token and brand_token in url.lower():
            picked.append(url.split("#")[0])
        if len(picked) >= 3:
            break
    return picked
