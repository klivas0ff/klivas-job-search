import io
import json
import re
import zipfile
from pathlib import Path
from xml.etree import ElementTree as ET

from concurrent.futures import ThreadPoolExecutor

from scout.sources.common import blank, short_name
from scout.sources.sites import first_live


ROOT = Path(__file__).resolve().parents[2]
CYSEC_CACHE = ROOT / "data" / "scout" / "seeds" / "cyprus.json"
NS = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
RID = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}id"

EMI_URL = (
    "https://www.centralbank.cy/images/media/redirectfile/"
    "Electronic%20Money%20Institutions/EMI-REGISTER-28092026.xlsx"
)
PI_URL = (
    "https://www.centralbank.cy/images/media/redirectfile/"
    "Payment%20Institutions/PI-register-05102026.xlsx"
)


def cysec_rows():
    if not CYSEC_CACHE.exists():
        return []
    rows = []
    for item in json.loads(CYSEC_CACHE.read_text(encoding="utf-8")):
        if item.get("source") != "cysec":
            continue
        rows.append(
            blank(
                item["name"],
                item["domain"],
                "fintech",
                "registration",
                "CySEC approved domains",
                "https://www.cysec.gov.cy/en-GB/entities/investment-firms/approved-domains/",
            )
        )
    return rows


def _shared_strings(archive):
    if "xl/sharedStrings.xml" not in archive.namelist():
        return []
    root = ET.fromstring(archive.read("xl/sharedStrings.xml"))
    values = []
    for item in root.findall(f"{NS}si"):
        values.append("".join((node.text or "") for node in item.iter(f"{NS}t")))
    return values


def _sheet_rows(archive, target, shared):
    path = target if target.startswith("xl/") else "xl/" + target.lstrip("/")
    sheet = ET.fromstring(archive.read(path))
    table = []
    for row in sheet.findall(f"{NS}sheetData/{NS}row"):
        values = []
        for cell in row.findall(f"{NS}c"):
            node = cell.find(f"{NS}v")
            if node is None or node.text is None:
                continue
            value = shared[int(node.text)] if cell.get("t") == "s" else node.text
            values.append(value.replace("\n", " ").strip())
        if values:
            table.append(values)
    return table


def _named_sheet(data, wanted):
    archive = zipfile.ZipFile(io.BytesIO(data))
    shared = _shared_strings(archive)
    rels = ET.fromstring(archive.read("xl/_rels/workbook.xml.rels"))
    targets = {rel.get("Id"): rel.get("Target") for rel in rels}
    workbook = ET.fromstring(archive.read("xl/workbook.xml"))
    for sheet in workbook.findall(f"{NS}sheets/{NS}sheet"):
        if sheet.get("name") != wanted:
            continue
        target = targets.get(sheet.get(RID) or "")
        if not target:
            return []
        if not target.startswith("xl/"):
            target = "xl/" + target.lstrip("/")
        return _sheet_rows(archive, target, shared)
    return []


def _institution_names(table):
    names = []
    for row in table[2:]:
        label = row[0] if row else ""
        if not re.search(r"\b(ltd|limited|plc|llc|inc)\b", label, re.I):
            continue
        names.append(short_name(label))
    return list(dict.fromkeys(names))


def _resolve_name(client, name, sector, source, evidence):
    domain = first_live(client, name)
    if not domain:
        return None
    return blank(name, domain, sector, "registration", source, evidence)


def cbc_rows(client):
    rows = []
    jobs = (
        (EMI_URL, "EMIs", "CBC electronic money institutions"),
        (PI_URL, "PI licensed in CY", "CBC payment institutions"),
    )
    for url, sheet, source in jobs:
        try:
            rows.extend(_cbc_from_bytes(client, url, sheet, source))
        except Exception as exc:
            print(f"register skip {source} {type(exc).__name__}", flush=True)
    return rows


def _cbc_from_bytes(client, url, sheet, source):
    import ssl
    from urllib.request import Request, urlopen

    request = Request(url, headers={"User-Agent": client.user_agent})
    with urlopen(request, timeout=30, context=ssl.create_default_context()) as response:
        data = response.read()
    names = _institution_names(_named_sheet(data, sheet))
    print(f"register {source} names {len(names)}", flush=True)

    def one(name, page=url, label=source):
        row = _resolve_name(client, name, "fintech", label, page)
        if row:
            print(f"  {name} -> {row['domain']}", flush=True)
        return row

    with ThreadPoolExecutor(max_workers=8) as pool:
        return [row for row in pool.map(one, names) if row]
