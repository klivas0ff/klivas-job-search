import json
import re
from pathlib import Path
from urllib.parse import urlparse

from scout.http_client import HttpClient


ROOT = Path(__file__).resolve().parents[1]
EXTRA_PATH = ROOT / "data" / "scout" / "seeds" / "cyprus_extra.json"
CACHE_PATH = ROOT / "data" / "scout" / "seeds" / "cyprus.json"
CYSEC_DOMAINS = "https://www.cysec.gov.cy/en-GB/entities/investment-firms/approved-domains/"

SKIP_HOSTS = {
    "facebook.com",
    "linkedin.com",
    "instagram.com",
    "twitter.com",
    "x.com",
    "youtube.com",
    "t.me",
    "google.com",
    "cysec.gov.cy",
    "europa.eu",
}


def _host(value):
    text = value.strip().lower()
    if not text or text.startswith("n/a"):
        return ""
    if "://" not in text:
        text = "https://" + text
    host = urlparse(text).netloc or urlparse("https://" + value.strip()).netloc
    host = host.split("@")[-1].split(":")[0]
    if host.startswith("www."):
        host = host[4:]
    if "." not in host or any(host == item or host.endswith("." + item) for item in SKIP_HOSTS):
        return ""
    return host


def _name(raw):
    text = re.sub(r"<[^>]+>", " ", raw)
    return re.sub(r"\s+", " ", text).strip()


def from_cysec(html):
    rows = []
    pattern = re.compile(
        r"<td[^>]*>\s*\d+\.\s*</td>\s*<td[^>]*>\s*<a[^>]*>(.*?)</a>.*?</td>\s*<td[^>]*>(.*?)</td>",
        re.I | re.S,
    )
    for name_raw, domains_raw in pattern.findall(html):
        name = _name(name_raw)
        plain = re.sub(r"<[^>]+>", " ", domains_raw)
        for piece in re.split(r"[;\n,]+", plain):
            host = _host(piece)
            if host:
                rows.append({"name": name, "domain": host, "sector": "cif", "source": "cysec"})
    return rows


def load_extra():
    data = json.loads(EXTRA_PATH.read_text(encoding="utf-8"))
    rows = []
    for item in data:
        host = _host(item["domain"])
        if host:
            rows.append(
                {
                    "name": item["name"],
                    "domain": host,
                    "sector": item.get("sector") or "extra",
                    "source": "extra",
                }
            )
    return rows


def build_seed(client=None, refresh=True):
    if not refresh and CACHE_PATH.exists():
        return json.loads(CACHE_PATH.read_text(encoding="utf-8"))
    client = client or HttpClient(timeout=20)
    merged = {}
    cysec = client.get(CYSEC_DOMAINS, limit=1_500_000)
    batches = []
    if cysec["status"] == 200:
        batches.append(from_cysec(cysec["body"]))
    batches.append(load_extra())
    for batch in batches:
        for row in batch:
            current = merged.get(row["domain"])
            if current is None:
                merged[row["domain"]] = row
                continue
            if row["source"] == "extra":
                current["sector"] = row["sector"]
                current["name"] = row["name"]
    rows = sorted(merged.values(), key=lambda item: item["domain"])
    CACHE_PATH.parent.mkdir(parents=True, exist_ok=True)
    CACHE_PATH.write_text(json.dumps(rows, ensure_ascii=False, indent=2), encoding="utf-8")
    return rows
