"""Job boards and aggregators with public feeds.

Every source returns Listing objects: what its feed says. A listing without full text gets it from its own
page (detail). `complete` tells whether the source showed everything it has (False: feed is capped).
"""

from __future__ import annotations

import html
import json
import re
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field
from datetime import date
from urllib.parse import urlencode

from claude_scout.channels.ats import html_to_text
from claude_scout.policy.role import ACTIVE as ROLE
from claude_scout.fetch.http import HttpClient

BIG = 60_000_000


@dataclass
class Listing:
    source: str
    url: str
    title: str
    company: str = ""
    location: str = ""
    text: str = ""
    workplace: str = ""
    posted_at: str = ""
    detail: str = ""  # "djinni" | "jsonld": full text must be read from the job page
    extra: dict = field(default_factory=dict)


@dataclass
class Feed:
    source: str
    listings: list
    complete: bool
    requests: int
    errors: list


def _items(client: HttpClient, url: str):
    r = client.get(url, limit=BIG)
    if not r.ok:
        return [], r.error or f"http {r.status}"
    try:
        return ET.fromstring(r.body).findall(".//item"), ""
    except ET.ParseError as exc:
        return [], f"invalid xml: {exc}"


def _json(client: HttpClient, url: str):
    r = client.get(url, limit=BIG)
    if not r.ok:
        return None, r.error or f"http {r.status}"
    try:
        return r.json(), ""
    except ValueError:
        return None, "invalid json"


def _union(source: str, results: list, complete: bool) -> Feed:
    seen, out, errors = set(), [], []
    for listings, err in results:
        if err:
            errors.append(err)
        for x in listings:
            if x.url and x.url not in seen:
                seen.add(x.url)
                out.append(x)
    return Feed(source, out, complete and not errors, len(results), errors)


def djinni(client: HttpClient) -> Feed:
    results = []
    for kw in ROLE.query("djinni", ("QA", "QA+Manual", "QA+Automation")):
        for exp in ("", "1y", "2y", "3y", "5y"):
            items, err = _items(client, f"https://djinni.co/jobs/rss/?primary_keyword={kw}" + (f"&exp_level={exp}" if exp else ""))
            results.append(([Listing("djinni", i.findtext("link") or "", i.findtext("title") or "",
                                     text=html_to_text(i.findtext("description") or ""), posted_at=i.findtext("pubDate") or "",
                                     detail="djinni") for i in items], err))
    return _union("djinni", results, False)  # each feed is capped


def weworkremotely(client: HttpClient) -> Feed:
    items, err = _items(client, "https://weworkremotely.com/remote-jobs.rss")
    out = []
    for i in items:
        company, _, role = (i.findtext("title") or "").partition(": ")
        region = i.findtext("region") or ""
        out.append(Listing("weworkremotely", i.findtext("link") or "", role or company, company if role else "", region,
                           f"Remote: {region}\n" + html_to_text(i.findtext("description") or ""), "remote", i.findtext("pubDate") or ""))
    return _union("weworkremotely", [(out, err)], False)


def _remote(source: str, url: str, title: str, company: str, region: str, body: str, posted: str = "") -> Listing:
    region = region or "Worldwide"
    return Listing(source, url or "", title or "", company or "", region, f"Remote: {region}\n" + html_to_text(body or ""),
                   "remote", str(posted or ""))


def remotive(client: HttpClient) -> Feed:
    data, err = _json(client, f"https://remotive.com/api/remote-jobs?category={ROLE.query('remotive_category', 'qa')}")
    out = [_remote("remotive", j.get("url"), j.get("title"), j.get("company_name"), j.get("candidate_required_location"),
                   j.get("description"), j.get("publication_date")) for j in (data or {}).get("jobs", [])]
    return _union("remotive", [(out, err)], True)


def remoteok(client: HttpClient) -> Feed:
    data, err = _json(client, "https://remoteok.com/api")
    out = [_remote("remoteok", j.get("url"), j.get("position"), j.get("company"), j.get("location"), j.get("description"),
                   j.get("date")) for j in (data or []) if j.get("position")]
    return _union("remoteok", [(out, err)], False)


def jobicy(client: HttpClient) -> Feed:
    results = []
    for tag in ROLE.query("jobicy", ("qa", "quality%20assurance", "tester", "testing")):
        data, err = _json(client, f"https://jobicy.com/api/v2/remote-jobs?count=100&tag={tag}")
        results.append(([_remote("jobicy", j.get("url"), j.get("jobTitle"), j.get("companyName"), j.get("jobGeo"),
                                 j.get("jobDescription"), j.get("pubDate")) for j in (data or {}).get("jobs", [])], err))
    return _union("jobicy", results, False)


def workingnomads(client: HttpClient) -> Feed:
    data, err = _json(client, "https://www.workingnomads.com/api/exposed_jobs/")
    out = [_remote("workingnomads", j.get("url"), j.get("title"), j.get("company_name"), j.get("location"), j.get("description"),
                   j.get("pub_date")) for j in (data or [])]
    return _union("workingnomads", [(out, err)], False)


def arbeitnow(client: HttpClient, max_pages: int = 40) -> Feed:
    results, url, complete = [], "https://www.arbeitnow.com/api/job-board-api?page=1", False
    for _ in range(max_pages):
        data, err = _json(client, url)
        results.append(([Listing("arbeitnow", j.get("url") or "", j.get("title") or "", j.get("company_name") or "",
                                 j.get("location") or "", html_to_text(j.get("description") or ""),
                                 "remote" if j.get("remote") else "") for j in (data or {}).get("data", [])], err))
        url = ((data or {}).get("links") or {}).get("next")
        if err or not url:
            complete = not err
            break
        client.sleep(1.5)
    return _union("arbeitnow", results, complete)


WORKPLACE_SV = {"Distansarbete": "remote", "Hybridarbete": "hybrid", "Arbete på plats": "onsite"}


def jobtech(client: HttpClient) -> Feed:
    """Sweden: the public employment service's open search API."""
    results, complete = [], True
    for q in ROLE.query("jobtech", ("QA", "tester", "testare", "testledare")):
        for offset in range(0, 1000, 100):
            query = urlencode({"q": q, "limit": 100, "offset": offset})
            data, err = _json(client, f"https://jobsearch.api.jobtechdev.se/search?{query}")
            hits = (data or {}).get("hits", [])
            out = []
            for j in hits:
                a = j.get("workplace_address") or {}
                country = "Sweden" if a.get("country") in (None, "Sverige") else str(a.get("country"))
                out.append(Listing("jobtech", j.get("webpage_url") or "", j.get("headline") or "",
                                   (j.get("employer") or {}).get("name") or "",
                                   ", ".join(x for x in (a.get("municipality"), country) if x),
                                   (j.get("description") or {}).get("text") or "",
                                   WORKPLACE_SV.get((j.get("workplace_model") or {}).get("label"), ""),
                                   j.get("publication_date") or ""))
            results.append((out, err))
            if err or len(hits) < 100:
                break
            client.sleep(1.0)
        else:
            complete = False
    return _union("jobtech", results, complete)


TEAMTAILOR = ("https://jobs.simple.life/jobs.json", "https://career.dripify.com/jobs.json",
              "https://paysend.teamtailor.com/jobs.json", "https://physitrack.teamtailor.com/jobs.json",
              "https://twinharbour.teamtailor.com/jobs.json", "https://career.paradoxplaza.com/jobs.json")


def teamtailor(client: HttpClient, feeds=TEAMTAILOR) -> Feed:
    """Employers' own career feeds (JSON Feed with a schema.org posting)."""
    results = []
    for feed in feeds:
        url, out, error = feed, [], ""
        for _ in range(10):
            data, error = _json(client, url)
            for item in (data or {}).get("items", []):
                job = item.get("_jobposting") or {}
                out.append(Listing("teamtailor", item.get("url") or "", item.get("title") or "",
                                   (job.get("hiringOrganization") or {}).get("name") or "", _places(job),
                                   html_to_text(item.get("content_html") or ""),
                                   "remote" if job.get("jobLocationType") == "TELECOMMUTE" else "",
                                   item.get("date_published") or ""))
            url = (data or {}).get("next_url")
            if error or not url:
                break
            client.sleep(1.0)
        results.append((out, error))
    return _union("teamtailor", results, True)


def _tag(item: str, name: str) -> str:
    m = re.search(rf"<{name}[^>]*>(.*?)</{name}>", item, re.S)
    return " ".join(html_to_text(m.group(1).replace("<![CDATA[", "").replace("]]>", "")).split()) if m else ""


def remoteyeah(client: HttpClient) -> Feed:
    """The feed is not valid XML (bare ampersands), so items are cut out as text."""
    r = client.get("https://remoteyeah.com/rss.xml", limit=BIG)
    out = []
    for item in re.findall(r"<item>(.*?)</item>", r.body if r.ok else "", re.S):
        company = _tag(item, "company")
        title = re.sub(r"^Remote ", "", _tag(item, "title")).removesuffix(f" at {company}")
        out.append(Listing("remoteyeah", _tag(item, "link").split("?")[0], title, company, _tag(item, "location"),
                           workplace="remote", posted_at=_tag(item, "pubDate"), detail="jsonld"))
    return _union("remoteyeah", [(out, "" if r.ok else r.error or f"http {r.status}")], False)


def cypruswork(client: HttpClient, max_pages: int = 10) -> Feed:
    results, complete, seen = [], False, set()
    for page in range(1, max_pages + 1):
        path = "" if page == 1 else f"page/{page}/"
        r = client.get(f"https://www.cypruswork.com/jobs/{path}?filter-title={ROLE.query('cypruswork', 'QA')}", limit=BIG)
        urls = [u for u in dict.fromkeys(re.findall(r'href="(https://www\.cypruswork\.com/job/\d+/[^"]+)"', r.body if r.ok else ""))
                if u not in seen]
        if r.status == 404 or (r.ok and not urls):
            complete = True
            break
        seen.update(urls)
        results.append(([Listing("cypruswork", u, u.rstrip("/").rsplit("/", 1)[-1].replace("-", " "), location="Cyprus",
                                 detail="jsonld") for u in urls], "" if r.ok else r.error or f"http {r.status}"))
        if not r.ok:
            break
        client.sleep(1.5)
    return _union("cypruswork", results, complete)


def skillshot(client: HttpClient) -> Feed:
    r = client.get("https://skillshot.pl/jobs", limit=BIG)
    paths = dict.fromkeys(re.findall(r'href="(/jobs/\d+-[^"]+)"', r.body if r.ok else ""))
    out = []
    for p in paths:
        role, _, company = re.sub(r"^\d+-", "", p.rsplit("/", 1)[-1]).replace("-", " ").partition(" at ")
        out.append(Listing("skillshot", "https://skillshot.pl" + p, role, company.title(), "Poland", detail="page"))
    return _union("skillshot", [(out, "" if r.ok else r.error or f"http {r.status}")], False)


def _rss(client: HttpClient, source: str, url: str, build) -> Feed:
    r = client.get(url, limit=BIG)
    out = []
    for item in re.findall(r"<item>(.*?)</item>", r.body if r.ok else "", re.S):
        m = re.search(r"<content:encoded>(.*?)</content:encoded>", item, re.S) or re.search(r"<description>(.*?)</description>", item, re.S)
        text = html_to_text(m.group(1).replace("<![CDATA[", "").replace("]]>", "")) if m else ""
        link = html.unescape(_tag(item, "link")).split("?")[0]
        out.append(build(link, _tag(item, "title"), item, text))
    return _union(source, [(out, "" if r.ok else r.error or f"http {r.status}")], False)


def devjobro(client: HttpClient) -> Feed:
    """Romania: the feed carries the whole ad; titles are 'Role @ Company [salary]'."""
    def build(link, title, item, text):
        role, _, company = re.sub(r"\s*\[[^\]]*\]\s*$", "", html.unescape(title)).partition(" @ ")
        return Listing("devjobro", link, role, company, "Romania", text, posted_at=_tag(item, "pubDate"))
    return _rss(client, "devjobro", "https://devjob.ro/rss", build)


def tvinna(client: HttpClient) -> Feed:
    def build(link, title, item, text):
        return Listing("tvinna", link, html.unescape(title), _tag(item, "dc:creator"), "Iceland", text,
                       posted_at=_tag(item, "pubDate"))
    return _rss(client, "tvinna", "https://www.tvinna.is/feed/", build)


def thehive(client: HttpClient) -> Feed:
    """The feed text is cut short, so every wanted ad is read on its own page."""
    def build(link, title, item, text):
        parts = [x.strip() for x in html.unescape(title).split(" \u2013 ")]
        role, company, place = (parts[0], parts[-2], parts[-1]) if len(parts) >= 3 else (parts[0], _tag(item, "dc:creator"), "")
        return Listing("thehive", link, role, company, place, posted_at=_tag(item, "pubDate"), detail="jsonld")
    return _rss(client, "thehive", "https://thehive.games/jobs.rss", build)


def trulyremote(client: HttpClient) -> Feed:
    """Job sitemap, then the Markdown twin of each ad: both are what the site's terms and llms.txt offer to programs."""
    index = client.get("https://trulyremotework.com/sitemap.xml", limit=BIG)
    maps = [u for u in re.findall(r"<loc>([^<]+)</loc>", index.body if index.ok else "") if "/sitemap-jobs" in u]
    results = [([], "" if index.ok else index.error or f"http {index.status}")]
    for part in maps:
        r = client.get(part, limit=BIG)
        urls = re.findall(r"<loc>(https://trulyremotework\.com/jobs/[^<]+)</loc>", r.body if r.ok else "")
        results.append(([Listing("trulyremote", u, u.rstrip("/").rsplit("/", 1)[-1].replace("-", " "),
                                 location="Worldwide", workplace="remote", detail="md",
                                 extra={"read": u + ".md"}) for u in urls],
                        "" if r.ok else r.error or f"http {r.status}"))
    return _union("trulyremote", results, bool(maps))


def _it_jobs_feed(source: str, host: str, country: str):
    """The devjob.ro family: one RSS feed with the whole ad, titles 'Role @ Company [salary]'."""
    def read(client: HttpClient) -> Feed:
        def build(link, title, item, text):
            role, _, company = re.sub(r"\s*\[[^\]]*\]\s*$", "", html.unescape(title)).partition(" @ ")
            return Listing(source, link, role, company, country, text, posted_at=_tag(item, "pubDate"))
        return _rss(client, source, f"https://{host}/rss", build)
    read.__name__ = source
    return read


devitjobsuk = _it_jobs_feed("devitjobsuk", "devitjobs.uk", "United Kingdom")
germantechjobs = _it_jobs_feed("germantechjobs", "germantechjobs.de", "Germany")
swissdevjobs = _it_jobs_feed("swissdevjobs", "swissdevjobs.ch", "Switzerland")


def _from_sitemap(source: str, host: str, cap: int = 900):
    """Catalogue sites whose terms allow reading: QA addresses from the sitemap, each ad read on its own page."""
    def read(client: HttpClient) -> Feed:
        from claude_scout.discovery.sitemaps import scan
        found = scan({"host": host, "urls": [f"https://{host}/"]})
        urls = found["urls"]
        out = [Listing(source, u, u.rstrip("/").rsplit("/", 1)[-1].replace("-", " "), detail="jsonld",
                       extra={"from_sitemap": True}) for u in urls[:cap]]
        error = "" if found["sitemaps_read"] and urls else "no QA addresses in the sitemap"
        return _union(source, [(out, error)], len(urls) <= cap)
    read.__name__ = source
    return read


czyjesteldorado = _from_sitemap("czyjesteldorado", "czyjesteldorado.pl")
solidjobs = _from_sitemap("solidjobs", "solid.jobs")
infostud = _from_sitemap("infostud", "poslovi.infostud.com", 300)
nodesk = _from_sitemap("nodesk", "nodesk.co", 300)
jobspresso = _from_sitemap("jobspresso", "jobspresso.co", 100)


SOURCES = [djinni, remotive, remoteok, jobicy, weworkremotely, workingnomads, arbeitnow, jobtech,
           teamtailor, remoteyeah, cypruswork, skillshot,
           devjobro, tvinna, thehive, trulyremote,
           devitjobsuk, germantechjobs, swissdevjobs, czyjesteldorado, solidjobs, infostud, nodesk, jobspresso]


# --- job pages ---

def jsonld_job(body: str) -> dict | None:
    for m in re.finditer(r"<script[^>]*application/ld\+json[^>]*>(.*?)</script>", body or "", re.S):
        try:
            data = json.loads(m.group(1))
        except ValueError:
            continue
        for item in data if isinstance(data, list) else data.get("@graph", [data]):
            if isinstance(item, dict) and item.get("@type") == "JobPosting":
                return item
    return None


def _names(value) -> list[str]:
    """schema.org address values arrive as a string, a list or {"name": …}."""
    if isinstance(value, list):
        return [n for v in value for n in _names(v)]
    if isinstance(value, dict):
        return _names(value.get("name"))
    return ["Poland" if value == "PL" else str(value)] if value else []


def _places(job: dict) -> str:
    loc = job.get("jobLocation") or []
    names = []
    for item in loc if isinstance(loc, list) else [loc]:
        a = (item or {}).get("address") if isinstance(item, dict) else None
        if isinstance(a, dict):
            names.append(", ".join(dict.fromkeys(_names(a.get("addressLocality")) + _names(a.get("addressCountry")))))
    return "; ".join(n for n in names if n)


def parse_detail(listing: Listing, body: str) -> bool:
    """Fill the listing from its page. False: the page gave no full text (keep the feed's data)."""
    if listing.detail == "md":  # a Markdown copy of the ad
        if head := re.search(r"(?m)^# +(.+)$", body):
            listing.title = head.group(1).strip()
        if company := re.search(r"\*\*Company:\*\* \[?([^\]\n]+)", body):
            listing.company = company.group(1).strip()
        # only the employer's own text decides: the header above it is the site's claim about every ad
        listing.text = body.partition("\n## Description")[2].strip()
        return len(listing.text) > 200
    if listing.detail == "page":  # no structured data: the page's own text without menus and scripts
        main = re.sub(r"<(script|style|nav|header|footer)\b.*?</\1>", " ", body, flags=re.S)
        listing.text = html_to_text(main)
        if h1 := re.search(r"<h1[^>]*>(.*?)</h1>", body, re.S):
            listing.title = " ".join(html_to_text(h1.group(1)).split()).split(" dla ")[0] or listing.title
        return len(listing.text) > 200
    job = jsonld_job(body)
    if not job or not job.get("description"):
        return False
    listing.title = job.get("title") or listing.title
    listing.company = (job.get("hiringOrganization") or {}).get("name") or listing.company
    listing.location = _places(job) or listing.location
    listing.text = html_to_text(job["description"])
    until = str(job.get("validThrough") or "")[:10]
    if re.fullmatch(r"\d{4}-\d\d-\d\d", until) and until < date.today().isoformat():
        listing.extra["expired"] = until
    if job.get("jobLocationType") == "TELECOMMUTE":
        listing.workplace = "remote"
    if listing.detail == "djinni":
        formats = re.findall(r'<strong class="d-block font-weight-600">\s*([^<]*?(?:Remote|Office|Hybrid)[^<]*?)\s*</strong>', body)
        where = re.search(r'<span class="location-text">(.*?)</span>', body, re.S)
        languages = re.findall(r"((?:English|Ukrainian|Russian|Polish|German|French|Spanish)\s+[ABC][12][^<\n]*)", body)
        fmt = formats[0].strip() if formats else ""
        low = fmt.lower()
        listing.workplace = "remote" if "remote" in low else "hybrid" if "hybrid" in low else "onsite" if "office" in low else listing.workplace
        listing.location = " ".join(html_to_text(where.group(1)).split()) if where else listing.location
        extra = [f"{fmt or 'Format not stated'}, candidates considered: {listing.location or 'not stated'}"]
        extra += [f"Language: {x.strip()}" for x in dict.fromkeys(languages)]
        listing.text += "\n" + "\n".join(extra)
    return True
