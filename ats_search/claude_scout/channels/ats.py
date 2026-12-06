"""Public ATS board adapters (KF-3). One call per board returns every posting.

Each adapter returns (postings, error). error != "" means the board could not be
read; it is never reported as an empty board.
"""

from __future__ import annotations

import html
import json
import re
from dataclasses import dataclass, field
from urllib.parse import quote, unquote
from xml.etree import ElementTree

from claude_scout.policy import geo
from claude_scout.fetch.http import HttpClient
from claude_scout.policy.role import ACTIVE as ROLE
from claude_scout.policy.signals import QA_TITLE

_TAG = re.compile(r"<[^>]+>")
_BLOCK = re.compile(r"</?(?:p|div|li|ul|ol|br|h[1-6]|tr|section)[^>]*>", re.I)


def html_to_text(raw: str) -> str:
    text = html.unescape(raw or "")
    text = _BLOCK.sub("\n", text)
    text = _TAG.sub(" ", text)
    text = html.unescape(text)
    lines = [" ".join(line.split()) for line in text.splitlines()]
    return "\n".join(line for line in lines if line)


@dataclass
class Posting:
    platform: str
    slug: str
    job_id: str
    title: str
    url: str
    company: str = ""
    location: str = ""
    text: str = ""
    workplace: str = ""
    posted_at: str = ""
    extra: dict = field(default_factory=dict)


# Large boards exceed the client's 2 MB default and arrived cut off as "invalid json" (28 boards on 2026-11-30).
BOARD_LIMIT = 60_000_000


def _get_json(client: HttpClient, url: str):
    r = client.get(url, limit=BOARD_LIMIT)
    if not r.ok:
        return None, r.error or f"http {r.status}"
    try:
        return r.json(), ""
    except ValueError:
        return None, "invalid json"


def greenhouse(client: HttpClient, slug: str):
    data, err = _get_json(client, f"https://boards-api.greenhouse.io/v1/boards/{quote(slug)}/jobs?content=true")
    if err:
        return [], err
    out = []
    for j in data.get("jobs") or []:
        out.append(Posting("greenhouse", slug, str(j.get("id")), j.get("title") or "", j.get("absolute_url") or "",
                           company=slug, location=(j.get("location") or {}).get("name") or "",
                           text=html_to_text(j.get("content") or ""), posted_at=j.get("updated_at") or ""))
    return out, ""


def ashby(client: HttpClient, slug: str):
    data, err = _get_json(client, f"https://api.ashbyhq.com/posting-api/job-board/{quote(unquote(slug))}")
    if err:
        return [], err
    out = []
    for j in data.get("jobs") or []:
        wp = (j.get("workplaceType") or "").lower()
        if j.get("isRemote") and not wp:
            wp = "remote"
        loc = j.get("location") or ""
        extra_locs = [a.get("location") for a in (j.get("secondaryLocations") or []) if a.get("location")]
        out.append(Posting("ashby", slug, str(j.get("id")), j.get("title") or "", j.get("jobUrl") or "",
                           company=slug, location=", ".join([loc] + extra_locs) if extra_locs else loc,
                           text=j.get("descriptionPlain") or html_to_text(j.get("descriptionHtml") or ""),
                           workplace={"onsite": "onsite", "on-site": "onsite"}.get(wp, wp),
                           posted_at=j.get("publishedAt") or ""))
    return out, ""


def lever(client: HttpClient, slug: str):
    data, err = _get_json(client, f"https://api.lever.co/v0/postings/{quote(slug)}?mode=json")
    if err == "http 404":  # EU-hosted boards (jobs.eu.lever.co) answer only on the EU API (found 2026-12-02: 78 of 82 keys were 404)
        data, err = _get_json(client, f"https://api.eu.lever.co/v0/postings/{quote(slug)}?mode=json")
    if err:
        return [], err
    out = []
    for j in data if isinstance(data, list) else []:
        cats = j.get("categories") or {}
        lists = "\n".join(f"{x.get('text')}\n{html_to_text(x.get('content') or '')}" for x in j.get("lists") or [])
        text = "\n".join(p for p in (j.get("descriptionPlain"), lists, j.get("additionalPlain")) if p)
        wp = (j.get("workplaceType") or "").lower().replace("on-site", "onsite")
        out.append(Posting("lever", slug, str(j.get("id")), j.get("text") or "", j.get("hostedUrl") or "",
                           company=slug, location=cats.get("location") or ", ".join(cats.get("allLocations") or []),
                           text=text, workplace=wp if wp in ("remote", "hybrid", "onsite") else ""))
    return out, ""


def workable(client: HttpClient, slug: str):
    data, err = _get_json(client, f"https://apply.workable.com/api/v1/widget/accounts/{quote(slug)}?details=true")
    if err:
        return [], err
    out = []
    for j in data.get("jobs") or []:
        loc = ", ".join(p for p in (j.get("city"), j.get("state"), j.get("country")) if p)
        out.append(Posting("workable", slug, str(j.get("shortcode") or j.get("id")), j.get("title") or "",
                           j.get("url") or j.get("application_url") or "", company=data.get("name") or slug,
                           location=loc, text=html_to_text(j.get("description") or ""),
                           workplace="remote" if j.get("telecommuting") else "",
                           posted_at=j.get("published_on") or ""))
    return out, ""


def recruitee(client: HttpClient, slug: str):
    data, err = _get_json(client, f"https://{quote(slug)}.recruitee.com/api/offers/")
    if err:
        return [], err
    out = []
    for j in data.get("offers") or []:
        wp = "remote" if j.get("remote") else ("hybrid" if j.get("hybrid") else "")
        text = html_to_text((j.get("description") or "") + "\n" + (j.get("requirements") or ""))
        out.append(Posting("recruitee", slug, str(j.get("id")), j.get("title") or "", j.get("careers_url") or "",
                           company=j.get("company_name") or slug, location=j.get("location") or "",
                           text=text, workplace=wp, posted_at=j.get("published_at") or ""))
    return out, ""


def smartrecruiters(client: HttpClient, slug: str, detail_filter=None):
    out, offset = [], 0
    while True:
        data, err = _get_json(client, f"https://api.smartrecruiters.com/v1/companies/{quote(slug)}/postings?limit=100&offset={offset}")
        if err:
            return out, err
        content = data.get("content") or []
        for j in content:
            loc = j.get("location") or {}
            title = j.get("name") or ""
            p = Posting("smartrecruiters", slug, str(j.get("id")), title,
                        f"https://jobs.smartrecruiters.com/{slug}/{j.get('id')}", company=(j.get("company") or {}).get("name") or slug,
                        location=", ".join(x for x in (loc.get("city"), loc.get("country", "").upper()) if x),
                        workplace="remote" if loc.get("remote") else ("hybrid" if loc.get("hybrid") else ""),
                        posted_at=j.get("releasedDate") or "")
            if detail_filter is None or detail_filter(title):
                det, derr = _get_json(client, f"https://api.smartrecruiters.com/v1/companies/{quote(slug)}/postings/{j.get('id')}")
                if det:
                    sections = (det.get("jobAd") or {}).get("sections") or {}
                    p.text = "\n".join(html_to_text((s or {}).get("text") or "") for s in sections.values())
                    p.url = det.get("postingUrl") or p.url
                else:
                    p.extra["detail_error"] = derr
            out.append(p)
        offset += len(content)
        if not content or offset >= int(data.get("totalFound") or 0):
            return out, ""


def _personio_search(client: HttpClient, slug: str):
    """Found 2026-12-04: many Personio companies have the XML feed switched off (404) while their careers page works."""
    for tld in ("de", "com"):
        host = f"https://{quote(slug)}.jobs.personio.{tld}"
        r = client.get(f"{host}/search.json?language=en", limit=BOARD_LIMIT)
        if r.status != 404:
            break
    if not r.ok:
        return [], r.error or f"http {r.status}"
    try:
        data = r.json()
    except ValueError:
        return [], "invalid json"
    out = []
    for j in data if isinstance(data, list) else []:
        offices = j.get("offices") or [j.get("office")]
        p = Posting("personio", slug, str(j.get("id")), j.get("name") or "", f"{host}/job/{j.get('id')}",
                    company=j.get("subcompany") or slug, location=", ".join(x for x in offices if x),
                    text=html_to_text(j.get("description") or ""))
        if not p.text and QA_TITLE.search(p.title):
            page = client.get(f"{p.url}?language=en", limit=BOARD_LIMIT)
            for blob in re.findall(r'<script[^>]*application/ld\+json[^>]*>(.*?)</script>', page.body if page.ok else "", re.S):
                try:
                    p.text = html_to_text(json.loads(blob).get("description") or "")
                except (ValueError, AttributeError):
                    continue
                if p.text:
                    break
            if not p.text:
                p.extra["detail_error"] = page.error or "no job description"
        out.append(p)
    return out, ""


def personio(client: HttpClient, slug: str):
    for tld in ("de", "com"):
        host = f"https://{quote(slug)}.jobs.personio.{tld}"
        r = client.get(f"{host}/xml?language=en", limit=BOARD_LIMIT)
        if r.status != 404:
            break
    if r.status == 404:
        return _personio_search(client, slug)
    if not r.ok:
        return [], r.error or f"http {r.status}"
    try:
        root = ElementTree.fromstring(r.body)
    except ElementTree.ParseError:
        return [], "invalid xml"
    out = []
    for j in root.findall("position"):
        offices = [j.findtext("office") or ""] + [o.text or "" for o in j.findall("additionalOffices/office")]
        text = "\n".join(f"{d.findtext('name') or ''}\n{html_to_text(d.findtext('value') or '')}"
                         for d in j.findall("jobDescriptions/jobDescription"))
        out.append(Posting("personio", slug, j.findtext("id") or "", j.findtext("name") or "",
                           f"{host}/job/{j.findtext('id')}", company=j.findtext("subcompany") or slug,
                           location=", ".join(x for x in offices if x), text=text, posted_at=j.findtext("createdAt") or ""))
    return out, ""


def pinpoint(client: HttpClient, slug: str):
    data, err = _get_json(client, f"https://{quote(slug)}.pinpointhq.com/postings.json")
    if err:
        return [], err
    out = []
    for j in data.get("data") or []:
        loc = j.get("location") or {}
        parts = (html_to_text(j.get(k) or "") for k in
                 ("description", "key_responsibilities", "skills_knowledge_expertise", "benefits"))
        text = "\n".join(x for x in parts if x)
        wp = (j.get("workplace_type") or "").lower().replace("on-site", "onsite").replace("fully_remote", "remote")
        out.append(Posting("pinpoint", slug, str(j.get("id")), j.get("title") or "", j.get("url") or "", company=slug,
                           location=", ".join(x for x in (loc.get("city"), loc.get("name"), loc.get("province")) if x),
                           text=text, workplace=wp if wp in ("remote", "hybrid", "onsite") else ""))
    return out, ""


def jobposting_ld(page: str) -> dict:
    """The schema.org JobPosting embedded in a job page, or {}."""
    for block in re.findall(r'<script[^>]*application/ld\+json[^>]*>(.*?)</script>', page, re.S):
        try:
            data = json.loads(block.strip(), strict=False)
        except ValueError:
            continue
        for item in data if isinstance(data, list) else [data]:
            if isinstance(item, dict) and item.get("@type") == "JobPosting":
                return item
    return {}


def breezy(client: HttpClient, slug: str, detail_filter=None):
    data, err = _get_json(client, f"https://{quote(slug)}.breezy.hr/json")
    if err:
        return [], err
    out = []
    for j in data if isinstance(data, list) else []:
        loc = j.get("location") or {}
        p = Posting("breezy", slug, str(j.get("id")), j.get("name") or "", j.get("url") or "",
                    company=(j.get("company") or {}).get("name") or slug,
                    location=", ".join(x for x in (loc.get("city"), (loc.get("country") or {}).get("name")) if x)
                    or loc.get("name") or "", workplace="remote" if loc.get("is_remote") else "",
                    posted_at=j.get("published_date") or "")
        if p.url.startswith("https://") and (detail_filter is None or detail_filter(p.title)):
            r = client.get(p.url)
            if r.ok:
                p.text = html_to_text(jobposting_ld(r.body).get("description") or "")
            if not p.text:
                p.extra["detail_error"] = r.error or "no job description on page"
        out.append(p)
    return out, ""


def bamboohr(client: HttpClient, slug: str, detail_filter=None):
    base = f"https://{quote(slug)}.bamboohr.com/careers"
    data, err = _get_json(client, f"{base}/list")
    if err:
        return [], err
    out = []
    for j in data.get("result") or []:
        a, b = j.get("atsLocation") or {}, j.get("location") or {}
        wp = {"1": "remote", "2": "hybrid"}.get(str(j.get("locationType")), "remote" if j.get("isRemote") else "")
        p = Posting("bamboohr", slug, str(j.get("id")), j.get("jobOpeningName") or "", f"{base}/{j.get('id')}", company=slug,
                    location=", ".join(x for x in (b.get("city") or a.get("city"), a.get("state") or b.get("state"),
                                                   a.get("country")) if x), workplace=wp)
        if detail_filter is None or detail_filter(p.title):
            det, derr = _get_json(client, f"{base}/{j.get('id')}/detail")
            if det:
                p.text = html_to_text(((det.get("result") or {}).get("jobOpening") or {}).get("description") or "")
            else:
                p.extra["detail_error"] = derr
        out.append(p)
    return out, ""


def teamtailor(client: HttpClient, slug: str):
    url, out = f"https://{quote(slug)}.teamtailor.com/jobs.json", []
    for _ in range(20):
        data, err = _get_json(client, url)
        if err:
            return out, err
        for item in data.get("items") or []:
            job = item.get("_jobposting") or {}
            places = job.get("jobLocation") or []
            names = []
            for place in places if isinstance(places, list) else [places]:
                addr = (place or {}).get("address") or {}
                names.append(", ".join(str(x) for x in (addr.get("addressLocality"), addr.get("addressCountry"))
                                       if isinstance(x, str) and x))
            out.append(Posting("teamtailor", slug, str(item.get("id")), item.get("title") or "", item.get("url") or "",
                               company=(job.get("hiringOrganization") or {}).get("name") or slug,
                               location="; ".join(dict.fromkeys(x for x in names if x)),
                               text=html_to_text(item.get("content_html") or ""),
                               workplace="remote" if job.get("jobLocationType") == "TELECOMMUTE" else "",
                               posted_at=item.get("date_published") or ""))
        url = data.get("next_url")
        if not url or not url.startswith(f"https://{slug}.teamtailor.com/"):
            break
    return out, ""


def zoho(client: HttpClient, slug: str):
    name, _, tld = slug.rpartition(".")
    base = f"https://{quote(name)}.zohorecruit.{tld}/jobs/Careers"
    r = client.get(base, limit=BOARD_LIMIT)
    if not r.ok:
        return [], r.error or f"http {r.status}"
    tag = re.search(r'<input[^>]*id="jobs"[^>]*>', r.body)
    value = tag and re.search(r'value="([^"]*)"', tag.group(0))
    if not value:
        return [], "no job list on the page"
    try:
        rows = json.loads(html.unescape(value.group(1)))
    except ValueError:
        return [], "invalid json"
    out = []
    for j in rows:
        if j.get("Publish") is False:
            continue
        place = ", ".join(str(j[k]) for k in ("City", "State", "Country") if j.get(k) not in (None, "", "None"))
        out.append(Posting("zoho", slug, str(j.get("id")), j.get("Posting_Title") or j.get("Job_Opening_Name") or "",
                           f"{base}/{j.get('id')}", company=name, location=place,
                           text=html_to_text(j.get("Job_Description") or ""),
                           workplace="remote" if str(j.get("Remote_Job")).lower() == "true" else "",
                           posted_at=str(j.get("Date_Opened") or "")))
    return out, ""


def _plain(fragment: str) -> str:
    return " ".join(html_to_text(fragment).split())


def jazzhr(client: HttpClient, slug: str, detail_filter=None):
    host = f"https://{quote(slug)}.applytojob.com"
    r = client.get(f"{host}/apply", limit=BOARD_LIMIT)
    if not r.ok:
        return [], r.error or f"http {r.status}"
    out, seen = [], set()
    for url, code, label in re.findall(rf'<a[^>]+href="({re.escape(host)}/apply/(\w+)/[^"]+)"[^>]*>(.*?)</a>', r.body, re.S | re.I):
        if code in seen or not _plain(label):
            continue
        seen.add(code)
        p = Posting("jazzhr", slug, code, _plain(label), url, company=slug)
        if detail_filter is None or detail_filter(p.title):
            page = client.get(url, limit=3_000_000)
            body = re.search(r'id="job-description"[^>]*>(.*?)(?:<[^>]+id="job-application-form|<div class="job-form|$)', page.body, re.S) if page.ok else None
            p.text = html_to_text(body.group(1)) if body else ""
            if where := re.search(r'title="Location">\s*(?:<i[^>]*></i>)?(.*?)</div>', page.body or "", re.S):
                p.location = _plain(where.group(1))
            if not p.text:
                p.extra["detail_error"] = page.error or "no job description on page"
        out.append(p)
    return out, ""


def manatal_location(text: str, title: str) -> str:
    """The job page prints the place on a line of its own under the heading; the list page gives none."""
    for line in [x.strip() for x in text.split("\n") if x.strip()][1:4]:
        if line.lower().startswith("apply"):
            break
        if line != title and "|" not in line and len(line) <= 120 and (geo.countries_in(line) or line.count(",") >= 2):
            return line
    return ""


def manatal(client: HttpClient, slug: str, detail_filter=None):
    root = "https://www.careers-page.com"
    out, seen = [], set()
    for page_number in range(1, 21):
        r = client.get(f"{root}/{quote(slug)}?page={page_number}", limit=BOARD_LIMIT)
        if not r.ok:
            return out, "" if out else r.error or f"http {r.status}"
        fresh = 0
        for path, label in re.findall(rf'<a[^>]+href="(/{re.escape(slug)}/job/\w+)"[^>]*>(.*?)</a>', r.body, re.S | re.I):
            if path in seen or not _plain(label) or _plain(label).lower() in ("apply", "apply now", "view"):
                continue
            seen.add(path)
            fresh += 1
            p = Posting("manatal", slug, path.rsplit("/", 1)[-1], _plain(label), root + path, company=slug)
            if detail_filter is None or detail_filter(p.title):
                page = client.get(p.url, limit=3_000_000)
                if page.ok:
                    p.text = html_to_text(re.sub(r"<(script|style|nav|header|footer|form)\b.*?</\1>", " ", page.body, flags=re.S))
                    p.location = manatal_location(p.text, p.title)
                else:
                    p.extra["detail_error"] = page.error
            out.append(p)
        if not fresh:
            break
    return out, ""


def _js_value(body: str, name: str):
    m = re.search(name + r"\s*=\s*", body)
    if not m:
        return None
    try:
        return json.JSONDecoder().raw_decode(body, m.end())[0]
    except ValueError:
        return None


def _comeet_text(position: dict) -> str:
    details = (position.get("custom_fields") or {}).get("details") or []
    return "\n".join(f"{d.get('name')}\n{html_to_text(d.get('value') or '')}" for d in details if d.get("value"))


def comeet(client: HttpClient, slug: str, detail_filter=None):
    r = client.get(f"https://www.comeet.com/jobs/{slug}", limit=BOARD_LIMIT)
    if not r.ok:
        return [], r.error or f"http {r.status}"
    rows = _js_value(r.body, "COMPANY_POSITIONS_DATA")
    if rows is None:
        return [], "no job list on the page"
    out = []
    for j in rows:
        loc = j.get("location") or {}
        wp = str(j.get("workplace_type") or "").lower().replace("on-site", "onsite")
        p = Posting("comeet", slug, str(j.get("uid")), j.get("name") or "",
                    j.get("url_comeet_hosted_page") or j.get("url_active_page") or "", company=j.get("company_name") or slug,
                    location=", ".join(str(x) for x in (loc.get("city"), loc.get("country") or loc.get("name")) if x),
                    text=_comeet_text(j), workplace=wp if wp in ("remote", "hybrid", "onsite") else "")
        if not p.text and p.url.startswith("https://") and (detail_filter is None or detail_filter(p.title)):
            page = client.get(p.url, limit=3_000_000)
            p.text = _comeet_text(_js_value(page.body if page.ok else "", "POSITION_DATA") or {})
            if not p.text:
                p.extra["detail_error"] = page.error or "no job description on page"
        out.append(p)
    return out, ""


def workday(client: HttpClient, slug: str, detail_filter=None):
    """A Workday career site holds thousands of ads, so it is asked the way a person asks it: by searching."""
    host_part, _, site = slug.partition("/")
    tenant = host_part.split(".")[0]
    base = f"https://{host_part}.myworkdayjobs.com"
    api = f"{base}/wday/cxs/{quote(tenant)}/{quote(site)}"
    found: dict[str, dict] = {}
    for words in ROLE.query("workday", ("QA", "tester", "quality assurance")):
        for offset in range(0, 100, 20):
            r = client.get(f"{api}/jobs", limit=BOARD_LIMIT, headers={"Content-Type": "application/json", "Accept": "application/json"},
                           data=json.dumps({"appliedFacets": {}, "limit": 20, "offset": offset, "searchText": words}).encode())
            if not r.ok:
                return [], r.error or f"http {r.status}"
            try:
                data = r.json()
            except ValueError:
                return [], "invalid json"
            for j in data.get("jobPostings") or []:
                if j.get("externalPath"):
                    found.setdefault(j["externalPath"], j)
            if offset + 20 >= int(data.get("total") or 0) or not data.get("jobPostings"):
                break
    out = []
    for path, j in found.items():
        p = Posting("workday", slug, path, j.get("title") or "", f"{base}/{site}{path}", company=tenant,
                    location=j.get("locationsText") or "")
        if detail_filter is None or detail_filter(p.title):
            det, err = _get_json(client, api + path)
            info = (det or {}).get("jobPostingInfo") or {}
            p.text = html_to_text(info.get("jobDescription") or "")
            places = [info.get("location")] + list(info.get("additionalLocations") or [])
            p.location = ", ".join(x for x in places if isinstance(x, str) and x) or p.location
            p.url = info.get("externalUrl") or p.url
            wp = str(info.get("remoteType") or "").lower()
            p.workplace = "remote" if wp.startswith("fully remote") or wp == "remote" else ("hybrid" if "hybrid" in wp else "")
            if not p.text:
                p.extra["detail_error"] = err or "no job description"
        out.append(p)
    return out, ""


ADAPTERS = {
    "greenhouse": greenhouse,
    "ashby": ashby,
    "lever": lever,
    "workable": workable,
    "recruitee": recruitee,
    "smartrecruiters": smartrecruiters,
    "personio": personio,
    "pinpoint": pinpoint,
    "breezy": breezy,
    "bamboohr": bamboohr,
    "teamtailor": teamtailor,
    "zoho": zoho,
    "jazzhr": jazzhr,
    "manatal": manatal,
    "comeet": comeet,
    "workday": workday,
}
# these list titles only; the full text is fetched for the titles the caller asks for
DETAIL_ADAPTERS = {"smartrecruiters", "breezy", "bamboohr", "jazzhr", "manatal", "comeet", "workday"}

# Board URL fingerprints for discovery (apply links, career pages, public URL indexes).
FINGERPRINTS = [
    ("greenhouse", re.compile(r"(?:boards|job-boards)(?:\.eu)?\.greenhouse\.io/(?:embed/job_board\?for=)?([a-z0-9_-]+)", re.I)),
    ("greenhouse", re.compile(r"boards-api\.greenhouse\.io/v1/boards/([a-z0-9_-]+)", re.I)),
    ("ashby", re.compile(r"jobs\.ashbyhq\.com/([a-z0-9_.%-]+)", re.I)),
    ("lever", re.compile(r"jobs\.(?:eu\.)?lever\.co/([a-z0-9_.-]+)", re.I)),
    ("workable", re.compile(r"apply\.workable\.com/([a-z0-9_-]+)", re.I)),
    ("recruitee", re.compile(r"([a-z0-9-]+)\.recruitee\.com", re.I)),
    ("smartrecruiters", re.compile(r"(?:jobs|careers)\.smartrecruiters\.com/([a-z0-9_-]+)", re.I)),
    ("personio", re.compile(r"([a-z0-9-]+)\.jobs\.personio\.(?:de|com)", re.I)),
    ("pinpoint", re.compile(r"([a-z0-9-]+)\.pinpointhq\.com", re.I)),
    ("breezy", re.compile(r"([a-z0-9-]+)\.breezy\.hr", re.I)),
    ("bamboohr", re.compile(r"([a-z0-9-]+)\.bamboohr\.com", re.I)),
    ("teamtailor", re.compile(r"([a-z0-9-]+)\.teamtailor\.com", re.I)),
    ("zoho", re.compile(r"([a-z0-9-]+)\.zohorecruit\.(com|eu|in)(?![a-z])", re.I)),
    ("jazzhr", re.compile(r"([a-z0-9-]+)\.applytojob\.com", re.I)),
    ("manatal", re.compile(r"www\.careers-page\.com/([a-z0-9-]+)", re.I)),
    ("comeet", re.compile(r"comeet\.com/jobs/([A-Za-z0-9_-]+)/([0-9A-Fa-f]{2}\.[0-9A-Fa-f]{3})")),
    ("workday", re.compile(r"([a-z0-9_-]+\.wd\d+)\.myworkdayjobs\.com/(?:wday/cxs/[^/]+/)?(?:[a-z]{2}(?:-[a-z]{2})?/(?=[a-z0-9_]))?([A-Za-z0-9_-]+)", re.I)),
]
# the second part of an address that names a board; "workday" and "comeet" addresses are case-sensitive
_JOINED = {"zoho": ".", "comeet": "/", "workday": "/"}
_SKIP_SLUGS = {"api", "embed", "v1", "jobs", "j", "careers", "www", "static", "assets", "oauth", "privacy", "widget", "about",
               "app", "help", "blog", "support", "status", "docs", "developer", "developers", "marketing", "images", "cdn", "career",
               "info", "mail", "email", "documentation", "partners", "login"}


def boards_in(text: str) -> set[tuple[str, str]]:
    found = set()
    for platform, pattern in FINGERPRINTS:
        for m in pattern.finditer(text or ""):
            first = m.group(1).strip(".").lower()
            slug = first
            if platform in _JOINED:
                second = m.group(2)
                if platform == "workday" and (len(second) < 3 or second.lower() in ("wday", "job", "jobs", "login", "robots")):
                    continue
                slug = first + _JOINED[platform] + (second.lower() if platform == "zoho" else second)
            if first and first not in _SKIP_SLUGS and len(slug) <= 90:
                found.add((platform, slug))
    return found
