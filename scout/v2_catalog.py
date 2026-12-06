import json
import re
from pathlib import Path
from urllib.parse import urlparse


ROOT = Path(__file__).resolve().parents[1]
CATALOG_PATH = ROOT / "data" / "scout" / "v2_catalog.json"
BRIEF = ROOT / "docs" / "QA_Job_Discovery_V2_Cursor_Task.md"

SECTIONS = (
    ("8.1", "gamedev"),
    ("8.2", "igaming"),
    ("8.3", "poland"),
    ("8.4", "ukraine_east"),
    ("8.5", "international"),
    ("8.6", "qa_community"),
    ("8.7", "national"),
    ("8.8", "extra_market"),
    ("8.9", "company"),
)
_URL = re.compile(r"https?://[^\s|<>]+", re.I)
_SKIP_NAME = {
    "источник",
    "страна / рынок",
    "страна",
    "рынок",
    "компания",
    "url",
    "направление",
    "тип",
}


def canonical(url):
    text = (url or "").strip().rstrip(").,;")
    parsed = urlparse(text)
    host = parsed.netloc.lower()
    if host.startswith("www."):
        host = host[4:]
    path = parsed.path.rstrip("/") or ""
    return f"{parsed.scheme.lower()}://{host}{path}"


def _cells(line):
    return [cell.strip() for cell in line.strip().strip("|").split("|")]


def _urls(cell):
    found = []
    for match in _URL.findall(cell or ""):
        found.append(match.rstrip(").,;"))
    return found


def parse_brief(path=BRIEF):
    text = path.read_text(encoding="utf-8")
    chunks = re.split(r"\n(?=## )", text)
    by_key = {}
    order = []
    for chunk in chunks:
        heading = chunk.splitlines()[0]
        matched = None
        for number, category in SECTIONS:
            if heading.startswith(f"## {number}"):
                matched = (number, category)
                break
        if not matched:
            continue
        number, category = matched
        multi = number in {"8.7", "8.8"}
        for line in chunk.splitlines():
            if not line.startswith("|"):
                continue
            cells = _cells(line)
            if len(cells) < 2 or set(cells[0].replace("-", "")) == set() or "---" in cells[0]:
                continue
            name = re.sub(r"\s+", " ", cells[0]).strip()
            if name.lower() in _SKIP_NAME or name.startswith("---"):
                continue
            urls = _urls(cells[1])
            if not urls and len(cells) > 2:
                urls = _urls(" ".join(cells[1:]))
            kind = ""
            sector = ""
            if category == "qa_community" and len(cells) > 2:
                kind = cells[2].strip()
            if category == "company" and len(cells) > 2:
                sector = cells[2].strip()
            for url in urls:
                key = canonical(url)
                if not key.startswith("http"):
                    continue
                label = name if not multi else urlparse(key).netloc
                row = by_key.get(key)
                if row is None:
                    row = {
                        "name": label,
                        "url": url.rstrip(").,;"),
                        "canonical": key,
                        "category": category,
                        "section": number,
                        "countries": [],
                        "kind": kind,
                        "sector": sector,
                    }
                    by_key[key] = row
                    order.append(key)
                if multi and name not in row["countries"]:
                    row["countries"].append(name)
                if sector and not row["sector"]:
                    row["sector"] = sector
                if kind and not row["kind"]:
                    row["kind"] = kind
    return [by_key[key] for key in order]


def save_catalog(rows, path=CATALOG_PATH):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(rows, ensure_ascii=False, indent=2), encoding="utf-8")
    return path


def load_catalog(path=CATALOG_PATH):
    if not path.exists():
        rows = parse_brief()
        save_catalog(rows, path)
        return rows
    return json.loads(path.read_text(encoding="utf-8"))
