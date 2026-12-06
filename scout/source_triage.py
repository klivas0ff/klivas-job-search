import base64
import json
import re
from hashlib import sha256
from pathlib import Path


OUT = Path(__file__).resolve().parents[1] / "out" / "scout"
PATH = OUT / "source-triage.json"
SHOTS = OUT / "triage-shots"
_VERDICTS = {"", "keep", "drop"}
_DATA_URL = re.compile(r"^data:image/(png|jpeg|jpg|webp);base64,([A-Za-z0-9+/=\s]+)$", re.I)


def load():
    if not PATH.exists():
        return {}
    try:
        payload = json.loads(PATH.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return {}
    sites = payload.get("sites") if isinstance(payload, dict) else None
    if not isinstance(sites, dict):
        return {}
    return clean_sites(sites)


def save(sites):
    cleaned = clean_sites(sites)
    OUT.mkdir(parents=True, exist_ok=True)
    tmp = PATH.with_suffix(".json.tmp")
    tmp.write_text(json.dumps({"sites": cleaned}, ensure_ascii=False, indent=2), encoding="utf-8")
    tmp.replace(PATH)
    return cleaned


def clean_sites(sites):
    if not isinstance(sites, dict):
        return {}
    cleaned = {}
    for url, row in sites.items():
        if not isinstance(url, str) or not url.startswith("http") or len(url) > 500 or not isinstance(row, dict):
            continue
        verdict = row.get("verdict") or ""
        if verdict not in _VERDICTS:
            verdict = ""
        shot = str(row.get("shot") or "")
        if ".." in shot or not shot.startswith("triage-shots/") or not (OUT / shot).is_file():
            shot = ""
        cleaned[url] = {
            "name": str(row.get("name") or "")[:200],
            "seenAt": str(row.get("seenAt") or "")[:40],
            "verdict": verdict,
            "note": str(row.get("note") or "")[:4000],
            "shot": shot,
            "updatedAt": str(row.get("updatedAt") or "")[:40],
        }
    return cleaned


def store_shot(url, data_url):
    match = _DATA_URL.match(data_url or "")
    if not match or not isinstance(url, str) or not url.startswith("http"):
        raise ValueError("bad image")
    raw = base64.b64decode(re.sub(r"\s+", "", match.group(2)), validate=True)
    if not raw or len(raw) > 2_500_000:
        raise ValueError("bad image")
    SHOTS.mkdir(parents=True, exist_ok=True)
    name = sha256(url.encode("utf-8")).hexdigest()[:24] + ".jpg"
    (SHOTS / name).write_bytes(raw)
    return f"triage-shots/{name}"
