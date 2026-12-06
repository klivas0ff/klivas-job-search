import html
import json
import re
from urllib.parse import urljoin, urlparse


SKIP_LINK_TEXT = {
    "apply",
    "apply now",
    "read more",
    "learn more",
    "see more",
    "view",
    "view job",
    "details",
    "more",
    "careers",
    "jobs",
    "all jobs",
    "vacancies",
}


def _clean(text):
    text = re.sub(r"<[^>]+>", " ", text or "")
    text = html.unescape(text)
    return re.sub(r"\s+", " ", text).strip()


def _location(value):
    if value is None:
        return ""
    if isinstance(value, str):
        return value.strip()
    if isinstance(value, dict):
        parts = []
        for key in ("city", "name", "location", "country", "addressCountry", "addressLocality"):
            piece = value.get(key)
            if isinstance(piece, str) and piece.strip():
                parts.append(piece.strip())
        postal = value.get("postalAddress") or value.get("address")
        if isinstance(postal, dict):
            parts.append(_location(postal))
        return ", ".join(dict.fromkeys(part for part in parts if part))
    return ""


def _job(title, url, location=""):
    title = _clean(title)
    if not title or not url:
        return None
    return {"title": title, "url": url.split("#")[0], "location": _location(location)}


def _add(bucket, item):
    if not item:
        return
    key = item["url"].rstrip("/")
    if key in bucket:
        return
    bucket[key] = item


def _slug(pattern, text):
    found = re.findall(pattern, text, re.I)
    cleaned = []
    for item in found:
        token = item.strip(" /'\"")
        if token and token.lower() not in {"embed", "job_board", "js", "css", "v1", "jobs"}:
            cleaned.append(token)
    return list(dict.fromkeys(cleaned))


def _pinpoint_hosts(page_url, html=""):
    host = urlparse(page_url).netloc.lower()
    if host.startswith("www."):
        host = host[4:]
    hosts = []
    low = (html or "").lower()
    if host.endswith("pinpointhq.com") or host.startswith("careers.") or "career" in host.split(".")[0]:
        hosts.append(host)
    if "pinpointhq" in low or "pinpoint-production" in low or "/postings/" in (page_url or "").lower():
        if host and host not in hosts:
            hosts.append(host)
    for slug in re.findall(r"([a-z0-9-]{2,40})\.pinpointhq\.com", low):
        hosts.append(f"{slug}.pinpointhq.com")
    return list(dict.fromkeys(h for h in hosts if h))


def _pinpoint_from_host(client, host):
    fetched = client.get(f"https://{host}/postings.json", limit=300_000)
    if fetched["status"] != 200 or not (fetched.get("body") or "").startswith("{"):
        return []
    try:
        payload = json.loads(fetched["body"])
    except json.JSONDecodeError:
        return []
    if not isinstance(payload.get("data"), list):
        return []
    jobs = []
    for row in payload.get("data") or []:
        if not isinstance(row, dict):
            continue
        link = row.get("url") or row.get("path") or ""
        if link.startswith("/"):
            link = f"https://{host}{link}"
        jobs.append(_job(row.get("title"), link, row.get("location") or row.get("location_name")))
    return [item for item in jobs if item]


def pinpoint_jobs(client, page_url, html=""):
    jobs = []
    for host in _pinpoint_hosts(page_url, html):
        jobs.extend(_pinpoint_from_host(client, host))
    return jobs


def greenhouse_jobs(client, slug):
    fetched = client.get(f"https://boards-api.greenhouse.io/v1/boards/{slug}/jobs")
    if fetched["status"] != 200 or not fetched["body"].startswith("{"):
        return []
    try:
        payload = json.loads(fetched["body"])
    except json.JSONDecodeError:
        return []
    jobs = []
    for row in payload.get("jobs") or []:
        jobs.append(_job(row.get("title"), row.get("absolute_url"), (row.get("location") or {}).get("name")))
    return [item for item in jobs if item]


def lever_jobs(client, slug):
    fetched = client.get(f"https://api.lever.co/v0/postings/{slug}?mode=json")
    if fetched["status"] != 200 or not fetched["body"].startswith("["):
        return []
    try:
        payload = json.loads(fetched["body"])
    except json.JSONDecodeError:
        return []
    jobs = []
    for row in payload:
        jobs.append(_job(row.get("text"), row.get("hostedUrl"), (row.get("categories") or {}).get("location")))
    return [item for item in jobs if item]


def ashby_jobs(client, slug):
    fetched = client.get(f"https://api.ashbyhq.com/posting-api/job-board/{slug}")
    if fetched["status"] != 200 or not fetched["body"].startswith("{"):
        return []
    try:
        payload = json.loads(fetched["body"])
    except json.JSONDecodeError:
        return []
    jobs = []
    for row in payload.get("jobs") or []:
        if row.get("isListed") is False:
            continue
        loc = row.get("location") or ""
        country = ((row.get("address") or {}).get("postalAddress") or {}).get("addressCountry")
        if country and country not in loc:
            loc = f"{loc}, {country}".strip(", ")
        jobs.append(_job(row.get("title"), row.get("jobUrl") or row.get("applyUrl"), loc))
    return [item for item in jobs if item]


def workable_jobs(client, slug):
    fetched = client.get(f"https://apply.workable.com/api/v1/widget/accounts/{slug}?details=true")
    if fetched["status"] != 200 or not fetched["body"].startswith("{"):
        return []
    try:
        payload = json.loads(fetched["body"])
    except json.JSONDecodeError:
        return []
    jobs = []
    for row in payload.get("jobs") or []:
        place = ", ".join(part for part in (row.get("city"), row.get("country")) if part)
        jobs.append(_job(row.get("title"), row.get("url") or row.get("shortlink"), place))
    return [item for item in jobs if item]


def bamboohr_jobs(client, slug):
    fetched = client.get(f"https://{slug}.bamboohr.com/careers/list")
    if fetched["status"] != 200 or not fetched["body"].startswith("{"):
        return []
    try:
        payload = json.loads(fetched["body"])
    except json.JSONDecodeError:
        return []
    jobs = []
    for row in payload.get("result") or []:
        url = f"https://{slug}.bamboohr.com/careers/{row.get('id')}"
        jobs.append(_job(row.get("jobOpeningName"), url, row.get("location") or row.get("atsLocation")))
    return [item for item in jobs if item]


def recruitee_jobs(client, slug):
    fetched = client.get(f"https://{slug}.recruitee.com/api/offers")
    if fetched["status"] != 200 or not fetched["body"].startswith("{"):
        return []
    try:
        payload = json.loads(fetched["body"])
    except json.JSONDecodeError:
        return []
    jobs = []
    for row in payload.get("offers") or []:
        jobs.append(_job(row.get("title"), row.get("careers_url"), row.get("location")))
    return [item for item in jobs if item]


def teamtailor_jobs(client, slug):
    return teamtailor_feed_jobs(client, f"https://{slug}.teamtailor.com/jobs.json")


def teamtailor_feed_jobs(client, feed_url):
    url = feed_url
    jobs = []
    for _ in range(3):
        fetched = client.get(url, limit=400_000)
        if fetched["status"] != 200 or not (fetched.get("body") or "").startswith("{"):
            break
        try:
            payload = json.loads(fetched["body"])
        except json.JSONDecodeError:
            break
        for row in payload.get("items") or []:
            posting = row.get("_jobposting") if isinstance(row.get("_jobposting"), dict) else {}
            place = posting.get("jobLocation")
            if isinstance(place, list):
                place = ", ".join(part for part in (_location(item) for item in place) if part)
            jobs.append(_job(row.get("title"), row.get("url"), place))
        url = payload.get("next_url") or ""
        if not url:
            break
    return [item for item in jobs if item]


def _elevato_hrefs(html):
    return re.findall(r"href=[\"']([^\"']+,j(?:,\d+)?)[\"']", html or "", re.I)


def _elevato_absolute(base, href):
    absolute = urljoin(base, href.strip())
    host = urlparse(absolute).netloc.lower()
    if host.startswith("www."):
        host = host[4:]
    if not host.endswith(".elevato.net"):
        return ""
    if not re.search(r",j(?:,\d+)?$", urlparse(absolute).path):
        return ""
    return absolute.split("#")[0]


def elevato_jobs(client, page_url, html):
    pages = [(page_url, html or "")]
    lists = []
    for base, body in pages:
        for href in _elevato_hrefs(body):
            absolute = _elevato_absolute(base, href)
            if absolute and not re.search(r",j,\d+$", urlparse(absolute).path):
                lists.append(absolute)
    seen_lists = set()
    for url in lists:
        if url in seen_lists or len(seen_lists) >= 2:
            continue
        seen_lists.add(url)
        fetched = client.get(url, limit=200_000)
        if fetched["status"] == 200 and fetched["body"]:
            pages.append((fetched.get("url") or url, fetched["body"]))
    jobs = []
    for base, body in pages:
        for match in re.finditer(r"<a\b[^>]*href=[\"']([^\"']+,j,\d+)[\"'][^>]*>(.*?)</a>", body, re.I | re.S):
            absolute = _elevato_absolute(base, match.group(1))
            if not absolute:
                continue
            title = _clean(match.group(2)).lstrip("< ").strip()
            if title.lower() in SKIP_LINK_TEXT or title.lower() in {"previous", "next", "back"} or len(title) < 2:
                slug = urlparse(absolute).path.rsplit("/", 1)[-1]
                title = re.sub(r",j,\d+$", "", slug).replace("-", " ")
            jobs.append(_job(title, absolute))
    return [item for item in jobs if item]


def personio_jobs(client, slug):
    jobs = []
    for host in (f"https://{slug}.jobs.personio.com/xml", f"https://{slug}.jobs.personio.de/xml"):
        fetched = client.get(host)
        if fetched["status"] != 200 or "<position" not in fetched["body"].lower():
            continue
        for block in re.findall(r"<position\b[\s\S]*?</position>", fetched["body"], re.I):
            name = re.search(r"<name>(?:<!\[CDATA\[)?(.*?)(?:\]\]>)?</name>", block, re.I | re.S)
            ident = re.search(r"<id>(.*?)</id>", block, re.I | re.S)
            office = re.search(r"<office>(?:<!\[CDATA\[)?(.*?)(?:\]\]>)?</office>", block, re.I | re.S)
            if not name or not ident:
                continue
            base = host.rsplit("/xml", 1)[0]
            url = f"{base}/job/{_clean(ident.group(1))}"
            jobs.append(_job(name.group(1), url, office.group(1) if office else ""))
        if jobs:
            break
    return [item for item in jobs if item]


def softgarden_jobs(client, slug):
    jobs = []
    for host in (
        f"https://{slug}.career.softgarden.de/jobs.feed.json",
        f"https://{slug}.career.softgarden.de/jobs.json",
        f"https://{slug}.career.softgarden.io/jobs.feed.json",
        f"https://karriere{slug}.softgarden.io/jobs.feed.json",
        f"https://career{slug}.softgarden.io/jobs.feed.json",
        f"https://{slug}.softgarden.io/jobs.feed.json",
    ):
        fetched = client.get(host, limit=500_000)
        if fetched["status"] != 200 or not (fetched.get("body") or "").startswith("{"):
            continue
        try:
            payload = json.loads(fetched["body"])
        except json.JSONDecodeError:
            continue
        for row in payload.get("dataFeedElement") or []:
            item = row.get("item") if isinstance(row, dict) else None
            if not isinstance(item, dict):
                continue
            place = ""
            loc = item.get("jobLocation")
            if isinstance(loc, dict):
                place = _location(loc.get("address") or loc)
            elif isinstance(loc, list):
                place = ", ".join(part for part in (_location(x) for x in loc) if part)
            jobs.append(_job(item.get("title"), item.get("url"), place))
        if jobs:
            break
    return [item for item in jobs if item]


def breezy_jobs(client, slug):
    fetched = client.get(f"https://{slug}.breezy.hr/json", limit=500_000)
    if fetched["status"] != 200 or not (fetched.get("body") or "").startswith("["):
        return []
    try:
        payload = json.loads(fetched["body"])
    except json.JSONDecodeError:
        return []
    jobs = []
    for row in payload or []:
        if not isinstance(row, dict):
            continue
        place_parts = []
        loc = row.get("location") or {}
        if isinstance(loc, dict):
            city = loc.get("city")
            country = ((loc.get("country") or {}) if isinstance(loc.get("country"), dict) else {}).get("name")
            if city:
                place_parts.append(city)
            if country:
                place_parts.append(country)
        for extra in row.get("locations") or []:
            if not isinstance(extra, dict):
                continue
            city = extra.get("city")
            country = ((extra.get("country") or {}) if isinstance(extra.get("country"), dict) else {}).get("name")
            if city and city not in place_parts:
                place_parts.append(city)
            if country and country not in place_parts:
                place_parts.append(country)
        jobs.append(_job(row.get("name"), row.get("url"), ", ".join(place_parts)))
    return [item for item in jobs if item]


def join_jobs(client, slug):
    fetched = client.get(f"https://join.com/companies/{slug}", limit=500_000)
    body = fetched.get("body") or ""
    if fetched["status"] != 200 or not body:
        return []
    titles = {}
    for block in re.findall(
        r'<script[^>]*type=["\']application/ld\+json["\'][^>]*>(.*?)</script>',
        body,
        re.I | re.S,
    ):
        try:
            payload = json.loads(block)
        except json.JSONDecodeError:
            continue
        rows = payload if isinstance(payload, list) else [payload]
        for row in rows:
            if not isinstance(row, dict):
                continue
            if row.get("@type") == "JobPosting" or "title" in row and "url" in row:
                item = _job(row.get("title"), row.get("url"), _location(row.get("jobLocation")))
                if item:
                    titles[item["url"]] = item
    pattern = re.compile(
        rf"https?://(?:www\.)?join\.com/companies/{re.escape(slug)}/(\d+)-([A-Za-z0-9-]+)",
        re.I,
    )
    for match in pattern.finditer(body):
        url = f"https://join.com/companies/{slug}/{match.group(1)}-{match.group(2)}"
        if url in titles:
            continue
        title = match.group(2).replace("-", " ").strip()
        titles[url] = _job(title, url, "")
    return [item for item in titles.values() if item]


def elevato_board_jobs(client, slug):
    url = f"https://{slug}.elevato.net/"
    fetched = client.get(url, limit=400_000)
    if fetched["status"] != 200:
        return []
    return elevato_jobs(client, fetched.get("url") or url, fetched.get("body") or "")


def pinpoint_board_jobs(client, slug):
    return pinpoint_jobs(client, f"https://{slug}.pinpointhq.com/")


def _sr_public_url(slug, posting_id, title=""):
    base = f"https://jobs.smartrecruiters.com/{slug}/{posting_id}"
    tail = re.sub(r"[^a-z0-9]+", "-", (title or "").lower()).strip("-")
    return f"{base}-{tail}" if tail else base


def _sr_api_parts(url=""):
    match = re.search(
        r"(?:api|jobs)\.smartrecruiters\.com/(?:v1/companies/)?([A-Za-z0-9_-]+)(?:/postings)?/(\d+)",
        url or "",
        re.I,
    )
    if not match:
        return "", ""
    return match.group(1), match.group(2)


def smartrecruiters_detail(client, slug, posting_id):
    fetched = client.get(
        f"https://api.smartrecruiters.com/v1/companies/{slug}/postings/{posting_id}",
        limit=400_000,
        timeout=15,
    )
    body = fetched.get("body") or ""
    if fetched.get("status") != 200 or not body.startswith("{"):
        return {}
    try:
        payload = json.loads(body)
    except json.JSONDecodeError:
        return {}
    sections = ((payload.get("jobAd") or {}).get("sections") or {})
    chunks = []
    for key in ("companyDescription", "jobDescription", "qualifications", "additionalInformation"):
        block = sections.get(key) or {}
        text = block.get("text") if isinstance(block, dict) else ""
        if text:
            chunks.append(text)
    loc = payload.get("location") or {}
    place = ""
    if isinstance(loc, dict):
        place = loc.get("fullLocation") or ", ".join(
            part for part in (loc.get("city"), loc.get("country")) if part
        )
    firm = ""
    company = payload.get("company") or {}
    if isinstance(company, dict):
        firm = company.get("name") or ""
    public = (payload.get("postingUrl") or "").split("?")[0]
    if not public:
        public = _sr_public_url(slug, posting_id, payload.get("name") or "")
    return {
        "title": payload.get("name") or "",
        "url": public,
        "apply_url": (payload.get("applyUrl") or "").split("?")[0],
        "company": firm,
        "location": place,
        "html": "\n".join(chunks),
        "remote": bool(isinstance(loc, dict) and loc.get("remote")),
        "hybrid": bool(isinstance(loc, dict) and loc.get("hybrid")),
    }


def smartrecruiters_jobs(client, slug):
    fetched = client.get(f"https://api.smartrecruiters.com/v1/companies/{slug}/postings")
    if fetched["status"] != 200 or not fetched["body"].startswith("{"):
        return []
    try:
        payload = json.loads(fetched["body"])
    except json.JSONDecodeError:
        return []
    jobs = []
    for row in payload.get("content") or []:
        posting_id = row.get("id")
        title = row.get("name")
        url = _sr_public_url(slug, posting_id, title)
        loc = row.get("location") or {}
        place = ", ".join(part for part in (loc.get("city"), loc.get("country")) if part) if isinstance(loc, dict) else loc
        item = _job(title, url, place)
        if not item:
            continue
        company = row.get("company") or {}
        if isinstance(company, dict) and company.get("name"):
            item["company"] = company.get("name")
        jobs.append(item)
    return jobs


def comeet_jobs(client, html):
    token = re.search(r'"token"\s*:\s*"([A-Za-z0-9]+)"', html)
    uid = re.search(r'"company-uid"\s*:\s*"([^"]+)"', html)
    if not token or not uid:
        return []
    fetched = client.get(
        "https://www.comeet.co/careers-api/2.0/company/"
        f"{uid.group(1)}/positions?token={token.group(1)}&details=false"
    )
    if fetched["status"] != 200 or not fetched["body"].startswith("["):
        return []
    try:
        payload = json.loads(fetched["body"])
    except json.JSONDecodeError:
        return []
    jobs = []
    for row in payload:
        url = row.get("url_active_page") or row.get("position_url") or row.get("url_comeet_hosted_page")
        jobs.append(_job(row.get("name"), url, row.get("location")))
    return [item for item in jobs if item]


def custom_vacancy_api(client, page_url, html):
    path = urlparse(page_url).path.lower()
    if "vacanc" not in html.lower() and "alljobs" not in path and "api/vacancies" not in html.lower():
        return []
    origin = f"{urlparse(page_url).scheme}://{urlparse(page_url).netloc}"
    fetched = client.get(origin + "/back/api/vacancies")
    if fetched["status"] != 200 or not fetched["body"].startswith("{"):
        return []
    try:
        payload = json.loads(fetched["body"])
    except json.JSONDecodeError:
        return []
    jobs = []
    for row in payload.get("data") or []:
        attrs = row.get("attributes") or {}
        slug = attrs.get("slug")
        if not slug:
            continue
        url = origin + "/en/about/alljobs/" + slug
        jobs.append(_job(attrs.get("title"), url, attrs.get("location") or ""))
    return [item for item in jobs if item]


def jsonld_jobs(html, base):
    jobs = []
    sample = html[:180_000]
    lowered = sample.lower()
    cursor = 0
    blobs = []
    while True:
        marker = lowered.find("application/ld+json", cursor)
        if marker < 0:
            break
        open_end = sample.find(">", marker)
        close = lowered.find("</script>", marker)
        if open_end < 0 or close < 0 or close <= open_end or close - open_end > 80_000:
            cursor = marker + 20
            continue
        blobs.append(sample[open_end + 1:close])
        cursor = close + 9
    for blob in blobs:
        try:
            payload = json.loads(blob.strip())
        except json.JSONDecodeError:
            continue
        jobs.extend(_walk_jsonld(payload, base))
    return jobs


def _walk_jsonld(node, base):
    found = []
    if isinstance(node, list):
        for item in node:
            found.extend(_walk_jsonld(item, base))
        return found
    if not isinstance(node, dict):
        return found
    kind = node.get("@type")
    kinds = kind if isinstance(kind, list) else [kind]
    if "JobPosting" in kinds:
        url = node.get("url") or node.get("sameAs") or ""
        if url:
            found.append(_job(node.get("title") or node.get("name"), urljoin(base, url), node.get("jobLocation")))
    for value in node.values():
        if isinstance(value, (dict, list)):
            found.extend(_walk_jsonld(value, base))
    return [item for item in found if item]


def html_jobs(html, base):
    jobs = []
    sample = html[:250_000]
    for match in re.finditer(r"<a\b[^>]{0,500}?href=[\"']([^\"']+)[\"'][^>]{0,300}?>", sample, re.I):
        href = match.group(1)
        text = sample[match.end():match.end() + 160].split("</a>")[0]
        absolute = urljoin(base, href.strip())
        path = urlparse(absolute).path.lower().rstrip("/")
        if not re.search(r"/(jobs|job|vacancy|vacancies|careers|position|opening|alljobs)/[^/]+", path + "/"):
            continue
        title = _clean(text)
        if title.lower() in SKIP_LINK_TEXT or len(title) < 4:
            slug = path.rsplit("/", 1)[-1].replace("-", " ").replace("_", " ")
            if len(slug) < 6 or slug.isdigit():
                continue
            title = slug[:120]
        jobs.append(_job(title, absolute))
    return [item for item in jobs if item]


def script_feeds(client, html, base):
    srcs = re.findall(r'<script[^>]+src=["\']([^"\']+)["\']', html, re.I)
    local = [urljoin(base, src) for src in srcs if "google" not in src and "facebook" not in src]
    text = html
    for src in local[:2]:
        fetched = client.get(src, limit=700_000)
        if fetched["status"] == 200:
            text += "\n" + fetched["body"]
    return text


def _ats_window(html):
    keys = (
        "greenhouse.io",
        "workable.com",
        "lever.co",
        "ashbyhq.com",
        "bamboohr.com",
        "pinpointhq.com",
        "job_board_token",
        "recruitee.com",
        "smartrecruiters.com",
        "comeet.com",
        "teamtailor.com",
        "elevato.net",
    )
    lowered = html.lower()
    parts = []
    for key in keys:
        start = 0
        found = 0
        while found < 4:
            index = lowered.find(key, start)
            if index < 0:
                break
            parts.append(html[max(0, index - 90):index + 140])
            start = index + len(key)
            found += 1
    return "\n".join(parts)


def collect_jobs(client, page_url, html):
    from scout.hidden_board import hidden_greenhouse_slugs

    bucket = {}
    full = html
    windows = _ats_window(html)
    html = html[:180_000]
    expanded = html + "\n" + windows
    if "back/api" not in html and "greenhouse" not in html.lower() and "comeet" not in html.lower():
        if len(html) < 80_000:
            expanded = script_feeds(client, html, page_url)

    readers = []
    greenhouse_slugs = []
    greenhouse_slugs.extend(
        _slug(r"(?:boards|job-boards)(?:\.eu)?\.greenhouse\.io/(?:embed/job_board\?for=)?([A-Za-z0-9_-]+)", expanded)
    )
    greenhouse_slugs.extend(_slug(r"boards-api\.greenhouse\.io/v1/boards/([A-Za-z0-9_-]+)", expanded))
    greenhouse_slugs.extend(_slug(r"/boards/([A-Za-z0-9_-]+)/(?:jobs|departments)\b", expanded))
    greenhouse_slugs.extend(re.findall(r"JOB_BOARD_TOKEN\s*=\s*[`'\"]([A-Za-z0-9_-]+)", expanded))
    for slug in dict.fromkeys(greenhouse_slugs):
        if slug.lower() in {"jobs", "departments", "v1", "boards"}:
            continue
        readers.append(lambda slug=slug: greenhouse_jobs(client, slug))
    for slug in _slug(r"(?:jobs\.lever\.co|api\.lever\.co/v0/postings)/([A-Za-z0-9_-]+)", expanded):
        readers.append(lambda slug=slug: lever_jobs(client, slug))
    for slug in _slug(r"(?:jobs\.ashbyhq\.com|job-board)/([A-Za-z0-9_-]+)", expanded):
        readers.append(lambda slug=slug: ashby_jobs(client, slug))
    for slug in _slug(r"apply\.workable\.com/(?:api/v\d/widget/accounts/)?([A-Za-z0-9_-]+)", expanded):
        readers.append(lambda slug=slug: workable_jobs(client, slug))
    for slug in _slug(r"([a-z0-9-]+)\.bamboohr\.com", expanded):
        readers.append(lambda slug=slug: bamboohr_jobs(client, slug))
    for slug in _slug(r"([a-z0-9-]+)\.recruitee\.com", expanded):
        readers.append(lambda slug=slug: recruitee_jobs(client, slug))
    for slug in _slug(r"([a-z0-9-]+)\.jobs\.personio\.(?:com|de)", expanded):
        readers.append(lambda slug=slug: personio_jobs(client, slug))
    for slug in _slug(r"(?:jobs\.smartrecruiters\.com|api\.smartrecruiters\.com/v1/companies)/([A-Za-z0-9_-]+)", expanded):
        readers.append(lambda slug=slug: smartrecruiters_jobs(client, slug))
    for slug in _slug(r"https?://([a-z0-9-]+)\.teamtailor\.com", page_url + "\n" + expanded):
        if slug.lower() in {"www", "career", "careers", "jobs", "cdn", "assets"}:
            continue
        readers.append(lambda slug=slug: teamtailor_jobs(client, slug))

    for reader in readers:
        for item in reader():
            _add(bucket, item)
    for item in pinpoint_jobs(client, page_url, expanded):
        _add(bucket, item)
    for item in comeet_jobs(client, expanded):
        _add(bucket, item)
    for item in elevato_jobs(client, page_url, expanded):
        _add(bucket, item)
    for item in custom_vacancy_api(client, page_url, expanded):
        _add(bucket, item)
    if not bucket:
        for slug in hidden_greenhouse_slugs(client, page_url, full):
            for item in greenhouse_jobs(client, slug):
                _add(bucket, item)
            if bucket:
                break
    if not bucket:
        for item in jsonld_jobs(html, page_url):
            _add(bucket, item)
        for item in html_jobs(html, page_url):
            _add(bucket, item)
    return list(bucket.values())
