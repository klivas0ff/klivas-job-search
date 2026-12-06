"""Which catalogue sites publish QA job pages a program can read: sitemap -> QA addresses -> schema.org JobPosting.

Only sites the inventory probe marked "open". Sitemaps and one sample page per site are read here.

Usage (from ats_search): python3 -m claude_scout.discovery.sitemaps
"""

from __future__ import annotations

import gzip
import json
import re
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.parse import unquote, urlparse
from urllib.robotparser import RobotFileParser

from claude_scout.channels.ats import jobposting_ld
from claude_scout.fetch.http import HttpClient

ROOT = Path(__file__).resolve().parents[2]
QA_SLUG = re.compile(r"(?:^|[-/_.,])(?:qa|aqa|tester|testerka|testing|testow\w*|test-engineer|test-analyst|test-lead|"
                     r"test-manager|quality-assurance|quality-engineer|testare|testleder|testautomatiker)(?:[-/_.,]|$)", re.I)
from claude_scout.policy.role import ACTIVE as ROLE  # noqa: E402
QA_SLUG = ROLE.slug_bits or QA_SLUG
JOBBY = re.compile(r"job|offer|oferta|ofert|praca|vacan|stellen|emploi|posao|allas|lavoro|empleo|career|position|ad|post", re.I)


def read_xml(url: str, limit: int = 40_000_000) -> str:
    req = urllib.request.Request(url, headers={"User-Agent": "claude-scout/1.0", "Accept": "*/*"})
    try:
        with urllib.request.urlopen(req, timeout=25) as resp:
            data = resp.read(limit)
        if data[:2] == b"\x1f\x8b":
            data = gzip.decompress(data)
        return data.decode("utf-8", "replace")
    except Exception:
        return ""


def scan(site: dict, max_maps: int = 25) -> dict:
    start = site["urls"][0]
    origin = f"https://{urlparse(start).netloc}"
    robots_text = read_xml(origin + "/robots.txt", 500_000)
    robots = RobotFileParser()
    robots.parse(robots_text.splitlines())
    queue = re.findall(r"(?im)^sitemap:\s*(\S+)", robots_text) or [origin + "/sitemap.xml"]
    queue.sort(key=lambda u: not JOBBY.search(u.rsplit("/", 1)[-1]))
    seen, found, read = set(), {}, 0
    while queue and read < max_maps:
        url = queue.pop(0)
        if url in seen:
            continue
        seen.add(url)
        body = read_xml(url)
        read += 1
        locs = [u.strip() for u in re.findall(r"<loc>\s*(?:<!\[CDATA\[)?(.*?)(?:\]\]>)?\s*</loc>", body, re.S)]
        if "<sitemapindex" in body:
            children = sorted(locs, key=lambda u: not JOBBY.search(u.rsplit("/", 1)[-1]))
            queue = children + queue
            continue
        for u in locs:
            u = u.replace("&amp;", "&")
            if (urlparse(u).netloc.removeprefix("www.").endswith(site["host"].split("/")[0])
                    and QA_SLUG.search(unquote(urlparse(u).path).rstrip("/")) and robots.can_fetch("claude-scout", u)):
                found[u] = True
    urls = list(found)
    sample_ok, sample = 0, []
    # pages that look like single ads (long last segment or a number) are tried first
    for u in sorted(urls, key=lambda u: not re.search(r"\d{3,}|(?:-\w+){3,}", urlparse(u).path))[:3]:
        if jobposting_ld(read_xml(u, 3_000_000)).get("description"):
            sample_ok += 1
            sample.append(u)
    return {"host": site["host"], "sitemaps_read": read, "qa_urls": len(urls), "jsonld_samples": sample_ok,
            "sample": sample[:1] or urls[:1], "urls": urls[:3000]}


def main():
    rows = json.loads((ROOT / "runs" / "inventory-probe.json").read_text(encoding="utf-8"))
    sites = [r for r in rows if r["status"] == "open"]

    def one(site):
        try:
            return scan(site)
        except Exception as exc:
            return {"host": site["host"], "error": f"{type(exc).__name__}: {exc}"[:100], "qa_urls": 0, "jsonld_samples": 0}

    with ThreadPoolExecutor(12) as pool:
        out = list(pool.map(one, sites))
    (ROOT / "runs" / "inventory-sitemaps.json").write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    hits = sorted((r for r in out if r["jsonld_samples"]), key=lambda r: -r["qa_urls"])
    print("sites scanned", len(out), "| with readable QA job pages", len(hits))
    for r in hits:
        print(f"  {r['host']:28} qa_urls={r['qa_urls']:5} samples={r['jsonld_samples']} {r['sample'][0][:110]}")
    print("QA addresses but no structured job page:", " ".join(f"{r['host']}({r['qa_urls']})" for r in out
                                                              if r["qa_urls"] and not r["jsonld_samples"]))


if __name__ == "__main__":
    main()
