import re

COUNT = 20
DEPTH = 5

_NOISE = re.compile(
    r"Something went wrong|React with|Reaction button|Tell them|Comment input|"
    r"Open control menu|unable to follow|auto-component|Urn\(|ShareUrn|Placement_|"
    r"flexShrink|Give your good wishes|Share your support|Like this post|Repost this|"
    r"\$type|proto\.|componentKey",
    re.I,
)
_AUTHOR = re.compile(r"Open control menu for post by ([^\"\\\r\n]{2,80})")
_BIT = re.compile(r"\"((?:[^\"\\]|\\.){20,500})\"")
_SHARE = re.compile(r"shareId=(\d{10,})")
_SLUG = re.compile(r'postSlugUrl":"(https://www\.linkedin\.com/posts/[^"]+)"')


def plan(queries=None, depth=DEPTH):
    if queries is None:
        from scout.post_queries import active_queries

        queries = active_queries()
    pages = []
    for keywords in queries:
        for step in range(depth):
            pages.append({
                "keywords": keywords,
                "startIndex": step * COUNT,
                "count": COUNT,
            })
    return pages


def _bits(text):
    found = []
    for match in _BIT.finditer(text):
        value = match.group(1).replace("\\n", " ")
        if _NOISE.search(value):
            continue
        if not re.search(r"\s", value) or not re.search(r"[A-Za-z\u0400-\u04FF]{5}", value):
            continue
        found.append((match.start(), value))
    return found


def _slug(name):
    parts = re.findall(r"[A-Za-z]+", name or "")
    return "-".join(part.lower() for part in parts)


def parse_rsc(text):
    authors = []
    seen = set()
    for match in _AUTHOR.finditer(text or ""):
        name = match.group(1)
        if name in seen:
            continue
        seen.add(name)
        authors.append((name, match.start()))
    bits = _bits(text or "")
    slugs = [(match.start(), match.group(1)) for match in _SLUG.finditer(text or "")]
    rows = []
    for index, (name, start) in enumerate(authors):
        end = authors[index + 1][1] if index + 1 < len(authors) else start + 30000
        window = (text or "")[start:end]
        mine = [value for at, value in bits if start < at < end]
        share = _SHARE.search(window)
        url = ""
        if share:
            token = share.group(1)
            url = next((link for _, link in slugs if token in link), "")
        if not url:
            stem = _slug(name)
            if stem:
                url = next((link for _, link in slugs if f"/posts/{stem}" in link.lower()), "")
        body = "\n".join(mine)[:800]
        if len(body) <= 40:
            continue
        rows.append({"author": name, "url": url, "text": body})
    return rows


def check():
    sample = "\n".join([
        "Open control menu for post by Cristina Voicu",
        "shareId=7525547005595611136",
        '"We are hiring: QA Engineer with French (remote)"',
        '"SQL, Postman, Jira and Xray for the banking project"',
        "Open control menu for post by Naqi Furqan",
        '"postSlugUrl":"https://www.linkedin.com/posts/cristina-voicu-8b9249160_were-hiring-qa-engineer-with-french-remote-share-7525547005595611136-Spqz"',
    ])
    rows = parse_rsc(sample)
    failed = []
    if len(rows) != 1:
        failed.append({"rows": len(rows)})
        return failed
    row = rows[0]
    if row["author"] != "Cristina Voicu":
        failed.append({"author": row["author"]})
    if "QA Engineer with French" not in row["text"]:
        failed.append({"text": row["text"]})
    if "7525547005595611136" not in row["url"]:
        failed.append({"url": row["url"]})
    if plan(depth=2)[1]["startIndex"] != COUNT:
        failed.append({"plan": plan(depth=2)[:2]})
    return failed
