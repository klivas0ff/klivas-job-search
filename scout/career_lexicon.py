import re
from urllib.parse import urlparse


ATS_HOSTS = (
    "greenhouse.io",
    "lever.co",
    "ashbyhq.com",
    "workable.com",
    "bamboohr.com",
    "pinpointhq.com",
    "breezy.hr",
    "teamtailor.com",
    "recruitee.com",
    "smartrecruiters.com",
    "personio.com",
    "personio.de",
    "comeet.com",
    "elevato.net",
    "myworkdayjobs.com",
    "jobvite.com",
    "icims.com",
    "eightfold.ai",
    "phenom.com",
    "phenompeople.com",
    "avature.net",
    "oraclecloud.com",
    "ultipro.com",
    "paylocity.com",
    "gem.com",
    "successfactors.com",
    "successfactors.eu",
)

_URL = re.compile(r"https?://[^\s\"'<>\\]{8,180}", re.I)
_TITLE = re.compile(r"<title[^>]*>(.*?)</title>", re.I | re.S)


def folded_host(host):
    host = (host or "").lower()
    if host.startswith("www."):
        host = host[4:]
    return host.split(":")[0]


def host_kind(host, terms):
    host = folded_host(host)
    if any(board in host for board in ATS_HOSTS):
        return "ats"
    labels = set(terms.get("host_labels") or ())
    parts = host.split(".")
    if not parts or not parts[0]:
        return ""
    if parts[0] in labels:
        return "career"
    if parts[-1] in labels:
        return "career"
    if len(parts) >= 3 and parts[-2] in labels:
        return "career"
    soft = set(terms.get("soft_labels") or ())
    if parts[0] in soft:
        return "soft"
    return ""


def anchor_hit(text, terms):
    folded = re.sub(r"\s+", " ", (text or "").lower()).strip()
    if not folded or len(folded) > 90:
        return False
    for phrase in terms.get("anchor_phrases") or ():
        if len(phrase) <= 6:
            if re.search(rf"(?<![a-zа-я]){re.escape(phrase)}(?![a-zа-я])", folded):
                return True
        elif phrase in folded:
            return True
    return False


def path_hit(path, terms):
    text = (path or "").lower()
    for token in terms.get("tokens") or ():
        if len(token) < 3:
            continue
        if re.search(rf"(?<![a-z0-9]){re.escape(token)}(?![a-z0-9])", text):
            return True
    return False


def rank_career(url, terms, text=""):
    parsed = urlparse(url)
    host = folded_host(parsed.netloc)
    path = parsed.path or "/"
    if path != "/" and path.endswith("/"):
        path = path[:-1]
    path = path.lower()
    rejected = any(part in path for part in terms.get("reject") or ())
    kind = host_kind(host, terms)
    if rejected and kind != "ats":
        return -1
    if kind == "ats":
        return 40
    if kind == "career":
        return 28
    score = 18 if path_hit(path, terms) else 0
    if anchor_hit(text, terms):
        score = max(score, 16)
    if path in ("", "/") and score == 0:
        return -1
    return score or -1


def page_title(html):
    match = _TITLE.search(html or "")
    if not match:
        return ""
    return re.sub(r"\s+", " ", match.group(1)).strip().lower()


def confirms_career(url, html, terms):
    if rank_career(url, terms) >= 28:
        return True
    title = page_title(html)
    if any(flag in title for flag in ("404", "not found", "page doesn't exist", "page does not exist")):
        return False
    if anchor_hit(title, terms) or path_hit(title, terms):
        return True
    sample = (html or "")[:120_000].lower()
    return any(board in sample for board in ATS_HOSTS)


def embedded_career_urls(html, terms):
    found = []
    seen = set()
    for match in _URL.finditer((html or "")[:250_000]):
        url = match.group(0).rstrip(").,;'\"")
        if rank_career(url, terms) < 16:
            continue
        key = url.split("#")[0]
        if key in seen:
            continue
        seen.add(key)
        found.append(key)
    return found
