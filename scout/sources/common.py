import re
from urllib.parse import urlparse


JUNK_HOSTS = (
    "linkedin.com",
    "facebook.com",
    "instagram.com",
    "twitter.com",
    "x.com",
    "youtube.com",
    "wikipedia.org",
    "crunchbase.com",
    "fliarbi.com",
    "revenuebase.ai",
    "glassdoor.",
    "indeed.com",
    "zoominfo.com",
    "rocketreach.co",
    "signalhire.com",
    "theorg.com",
    "bloomberg.com",
    "reddit.com",
    "medium.com",
    "duckduckgo.com",
    "google.com",
    "bing.com",
    "yahoo.com",
    "github.com",
    "apple.com",
    "microsoft.com",
    "fonts.gstatic.com",
    "fonts.googleapis.com",
    "gstatic.com",
    "schema.org",
    "w3.org",
    "cloudflare.com",
    "jsdelivr.net",
    "bootstrapcdn.com",
    "clarity.ms",
    "googletagmanager.com",
    "bbc.co.uk",
    "bbc.com",
    "reuters.com",
    "theigaming.eu",
    "sigma.world",
    "prnewswire.com",
    "businesswire.com",
    "techcrunch.com",
    "venturebeat.com",
    "gamesindustry.biz",
    "igamingbusiness.com",
    "calvinayre.com",
    "yogonet.com",
    "gamblinginsider.com",
    "igamingvoice.com",
    "cysec.gov.cy",
    "centralbank.cy",
    "gov.cy",
    "play.google.com",
    "apps.apple.com",
    "trustpilot.com",
    "similarweb.com",
    "owler.com",
    "pitchbook.com",
    "craft.co",
    "clutch.co",
    "goodfirms.co",
    "designrush.com",
    "fandom.com",
    "steampowered.com",
    "namepros.com",
    "sedo.com",
    "afternic.com",
    "dan.com",
    "godaddy.com",
    "hugedomains.com",
)

PLACE = re.compile(
    r"\b(cyprus|limassol|lemesos|nicosia|lefkosia|larnaca|larnaka|paphos|pafos|germasogeia|yermasoyia)\b",
    re.I,
)

GENERIC_WORDS = {
    "limited",
    "ltd",
    "plc",
    "llc",
    "inc",
    "gmbh",
    "cyprus",
    "europe",
    "european",
    "global",
    "group",
    "holdings",
    "holding",
    "services",
    "service",
    "solutions",
    "solution",
    "payment",
    "payments",
    "systems",
    "system",
    "technologies",
    "technology",
    "tech",
    "gaming",
    "games",
    "game",
    "studio",
    "studios",
    "international",
    "company",
    "public",
}


def host_of(url):
    host = urlparse(url).netloc.lower().split("@")[-1].split(":")[0]
    if host.startswith("www."):
        host = host[4:]
    return host


def junk_host(host):
    return any(piece in host for piece in JUNK_HOSTS)


def short_name(name):
    cut = re.split(r"\(|formerly|operating under", name, flags=re.I)[0]
    return " ".join(cut.split())


def name_tokens(name):
    words = re.findall(r"[a-z0-9]{4,}", short_name(name).lower())
    return [word for word in words if word not in GENERIC_WORDS]


def host_matches_name(host, name):
    short = short_name(name).lower().strip()
    if "." in short and " " not in short:
        return host == short or host.endswith("." + short)
    bare = host.split(".")[0].replace("-", "")
    tokens = name_tokens(name)
    strong = [token for token in tokens if len(token) >= 5]
    if any(bare == token or bare.startswith(token) for token in strong):
        return True
    legal = {"ltd", "limited", "plc", "llc", "inc", "gmbh", "cif"}
    words = [word for word in re.findall(r"[a-z0-9]+", short) if word not in legal]
    compact = "".join(words)
    if len(compact) < 5 or len(bare) < 4:
        return False
    return bare == compact or bare.startswith(compact) or compact.startswith(bare)


def blank(name, domain, sector, link, source, evidence):
    return {
        "name": short_name(name) or domain,
        "domain": domain,
        "sectors": [sector] if sector and sector != "mixed" else [],
        "links": [link] if link else [],
        "sources": [source] if source else [],
        "evidence": [evidence] if evidence else [],
    }


def merge_record(store, row):
    domain = row["domain"]
    if not domain or junk_host(domain):
        return
    current = store.get(domain)
    if current is None:
        store[domain] = {
            "name": row["name"],
            "domain": domain,
            "sectors": list(row["sectors"]),
            "links": list(row["links"]),
            "sources": list(row["sources"]),
            "evidence": list(row["evidence"]),
        }
        return
    if len(row["name"]) > len(current["name"]) and row["name"].lower() not in {"", domain}:
        if current["name"] == domain or len(row["name"]) < 60:
            current["name"] = row["name"]
    for key in ("sectors", "links", "sources", "evidence"):
        for item in row[key]:
            if item and item not in current[key]:
                current[key].append(item)
