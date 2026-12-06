import json
import re
from pathlib import Path

from scout.role_pack import load_pack


ROOT = Path(__file__).resolve().parents[1]
ROLE_PATH = ROOT / "data" / "scout" / "qa_role.json"


def load_role(path=ROLE_PATH):
    if path == ROLE_PATH:
        data = load_pack()
    else:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
    tokens = [re.compile(rf"(?<![A-Za-z]){re.escape(token)}(?![A-Za-z])", re.I) for token in data.get("include_tokens") or []]
    return {
        "exclude": [phrase.lower() for phrase in data.get("exclude_phrases") or []],
        "phrases": [phrase.lower() for phrase in data.get("include_phrases") or []],
        "tokens": tokens,
        "stubs": [phrase.lower() for phrase in data.get("stubs") or []],
        "role_id": data.get("role_id") or "qa",
        "display_name": data.get("display_name") or "",
    }


def is_stub(title, role):
    text = title.lower()
    return any(phrase in text for phrase in role["stubs"])


def is_qa_title(title, role):
    text = " ".join(title.split())
    if not text or is_stub(text, role):
        return False
    lowered = text.lower()
    if any(phrase in lowered for phrase in role["exclude"]):
        return False
    if any(phrase in lowered for phrase in role["phrases"]):
        return True
    return any(pattern.search(text) for pattern in role["tokens"])
