import re
from urllib.parse import urljoin


SKIP_SLUGS = {
    "children",
    "content",
    "default",
    "document",
    "function",
    "greenhouse",
    "location",
    "locations",
    "metadata",
    "placeholder",
    "undefined",
}


def _imports(text, url):
    return [urljoin(url, item) for item in re.findall(r"""['"`](\./[^'"`]+\.js)['"`]""", text)]


def _slugs(text):
    lowered = text.lower()
    marked = "alljobs" in lowered or "/gh/" in lowered or "greenhouse.io" in lowered or "jobs/${" in text
    if not marked:
        return []
    found = re.findall(r"[`'\"]([a-z][a-z0-9]{7,40})[`'\"]", text)
    found.extend(
        re.findall(
            r"boards(?:-api)?\.greenhouse\.io/(?:v1/boards/|embed/job_board\?for=)?([A-Za-z0-9_-]{3,40})",
            text,
            re.I,
        )
    )
    slugs = []
    for token in found:
        if token.lower() in SKIP_SLUGS:
            continue
        slugs.append(token)
    return list(dict.fromkeys(slugs))


def hidden_greenhouse_slugs(client, page_url, html):
    if "astro-island" not in html and "/_astro/" not in html:
        return []
    tokens = re.findall(r"[A-Z][A-Z0-9_]{6,}", html)
    starts = [urljoin(page_url, src) for src in re.findall(r'component-url="([^"]+\.js)"', html)]
    seen = set()
    budget = 0
    slugs = []

    def fetch(url):
        nonlocal budget
        if not url or url in seen or budget >= 10:
            return ""
        seen.add(url)
        budget += 1
        got = client.get(url, limit=90_000)
        if got["status"] != 200:
            return ""
        return got["body"]

    def nearest(text, url):
        job_tokens = [token for token in tokens if any(part in token for part in ("JOB", "CAREER", "VACAN"))]
        use = job_tokens or tokens
        best = ""
        best_pos = None
        for imported in _imports(text, url):
            name = imported.rsplit("/", 1)[-1]
            pos = text.find("./" + name)
            if pos < 0:
                continue
            window = text[max(0, pos - 240):pos + 20]
            if any(token in window for token in use):
                if best_pos is None or pos < best_pos:
                    best = imported
                    best_pos = pos
        return best

    for start in dict.fromkeys(starts):
        body = fetch(start)
        slugs.extend(_slugs(body))
        if slugs or len(body) > 8000:
            break
        for imported in _imports(body, start):
            child = fetch(imported)
            slugs.extend(_slugs(child))
            if slugs:
                break
            if len(child) < 8000:
                continue
            picked = nearest(child, imported)
            leaf = fetch(picked) if picked else ""
            slugs.extend(_slugs(leaf))
            if slugs:
                break
        if slugs:
            break
    return sorted(dict.fromkeys(slugs), key=len, reverse=True)
