import re

from scout.sources.common import host_of, name_tokens, short_name


TLDS = (".com", ".io", ".games", ".gg", ".net", ".co", ".ai", ".bet", ".tech", ".studio")
PARKED = ("domain for sale", "buy this domain", "this domain is parked", "godaddy", "sedo.com")


def candidate_urls(label):
    text = short_name(label).lower().strip()
    if "." in text and " " not in text:
        host = text[4:] if text.startswith("www.") else text
        return [f"https://{host}/", f"https://www.{host}/"]
    words = re.findall(r"[a-z0-9]+", text)
    stems = []
    if words:
        stems.append("".join(words))
        if len(words) > 1:
            stems.append("-".join(words))
        stems.append(words[0])
    urls = []
    seen = set()
    for stem in stems:
        if len(stem) < 3:
            continue
        for tld in TLDS:
            url = f"https://{stem}{tld}/"
            if url not in seen:
                seen.add(url)
                urls.append(url)
    return urls[:12]


def _accepts(label, fetched):
    if fetched["status"] != 200 or len(fetched["body"]) < 400:
        return False
    sample = fetched["body"][:12000].lower()
    if any(flag in sample for flag in PARKED):
        return False
    tokens = name_tokens(label)
    if not tokens:
        words = re.findall(r"[a-z0-9]{3,}", short_name(label).lower())
        compact = "".join(words)
        tokens = [compact] if len(compact) >= 4 else []
    title = ""
    match = re.search(r"<title[^>]*>(.*?)</title>", fetched["body"], re.I | re.S)
    if match:
        title = re.sub(r"\s+", " ", match.group(1)).lower()
    blob = title + " " + sample[:4000]
    return any(token in blob for token in tokens if len(token) >= 4)


def first_live(client, label, limit=6):
    for url in candidate_urls(label)[:limit]:
        fetched = client.get(url, limit=80_000)
        if not _accepts(label, fetched):
            continue
        return host_of(fetched["url"] or url)
    return ""
