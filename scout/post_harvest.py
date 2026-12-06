import json
import re
from datetime import datetime, timezone
from pathlib import Path

from scout.author_screen import indian_author
from scout.hands_on import hands_on_automation
from scout.hiring import _ONLY_RU, auto_block, level_block
from scout.post_role import classify
from scout.jobs_fresh import PAGE, load_page
from scout.author_place import outside_author
from scout.post_screen import hardware_role, is_remote, language_must, latam_place, localization_role, unwanted_office
from scout.us_place import us_place
from scout.v2_page import write_v2
from scout.v2_posts import _POST_OUTSIDE


OUT = Path(__file__).resolve().parents[1] / "out" / "scout" / "posts"
RAW = OUT / "raw.jsonl"
KEPT = OUT / "kept.jsonl"
REJECTED = OUT / "rejected.jsonl"


def _stamp():
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def append_raw(rows):
    OUT.mkdir(parents=True, exist_ok=True)
    with RAW.open("a", encoding="utf-8") as handle:
        for row in rows:
            row.setdefault("foundAt", _stamp())
            handle.write(_line(row))
    return len(rows)


def load_raw():
    if not RAW.exists():
        return []
    rows = []
    for line in RAW.read_text(encoding="utf-8").splitlines():
        if line.strip():
            rows.append(json.loads(line))
    return rows


_CHROME = {"feed post", "follow", "show translation", "… more"}
_INDUSTRIAL_POST = re.compile(
    r"qa/?qc|qc/?qa|construction qa|civil works|manufacturing|iso coordinator|mechanical|food safety|semiconductor|pharmaceutical|\bpharmacy\b|\bgmp\b|tech burner",
    re.I,
)


def _clean(text, author):
    lines = []
    for line in (text or "").splitlines():
        item = line.strip()
        if not item or item.lower() in _CHROME or item == author:
            continue
        if item.startswith("•") and "3rd" in item:
            continue
        if re.match(r"sorry, something went wrong|give your good wishes|share your support|open https://|open mailto:|follow\b|view hashtag:|view company:", item, re.I):
            continue
        lines.append(item)
    for index, item in enumerate(lines):
        if re.fullmatch(r"\d+[smhdw]|now", item, re.I):
            return "\n".join(lines[index + 1:])
    return "\n".join(lines)


_REVIEWED = (
    "yulia-bas-61625a204",
    "oginni-adiguntoyin",
    "cristina-voicu",
    "mariia-stepanenko",
    "huyenbtran",
)


def _reason(row):
    author = row.get("author") or ""
    url = row.get("url") or ""
    blob = " ".join(part for part in (row.get("text"), row.get("title"), row.get("headline")) if part)
    text = _clean(blob, author)
    if any(token in url for token in _REVIEWED):
        return "reviewed"
    if re.search(r"(recruitment|hiring)[^@\s]{0,24}@gmail\.com", blob, re.I):
        return "spam"
    if indian_author(author):
        return "indian-name"
    if re.search(r"портфоліо", text, re.I) and re.search(r"комерційн\w+\s+досвід", text, re.I):
        return "not-vacancy"
    if re.search(r"ошибок в резюме|помилок у резюме|підготовкою профілю|професійним позиціонуванням", text, re.I):
        return "not-vacancy"
    if outside_author(url, text) or _ONLY_RU.search(text):
        return "outside"
    if unwanted_office(text):
        return unwanted_office(text)
    if us_place(text, row.get("location") or "", row.get("title") or "", author):
        return "us-location"
    kind = classify(text)
    if kind:
        return kind
    if latam_place(text) or latam_place(author):
        return "latam"
    if language_must(text):
        return "language"
    if localization_role(text):
        return "localization"
    if hardware_role(text):
        return "hardware"
    if _INDUSTRIAL_POST.search(text):
        return "industrial"
    if hands_on_automation(text) or auto_block(text):
        return "hands-on-automation"
    if _POST_OUTSIDE.search(text) or _POST_OUTSIDE.search(author) or re.search(r"infotech\.com|shadbox\.com", blob, re.I):
        return "outside"
    if level_block(text):
        return "level"
    return ""


def screen():
    seen = set()
    kept = []
    rejected = []
    for row in load_raw():
        key = (row.get("url") or "") or (row.get("author", "") + "|" + (row.get("text") or "")[:180])
        if key in seen:
            continue
        seen.add(key)
        reason = _reason(row)
        if reason:
            rejected.append({**row, "reason": reason})
        else:
            kept.append(row)
    OUT.mkdir(parents=True, exist_ok=True)
    KEPT.write_text("".join(_line(row) for row in kept), encoding="utf-8")
    REJECTED.write_text("".join(_line(row) for row in rejected), encoding="utf-8")
    return {"raw": len(load_raw()), "unique": len(seen), "kept": len(kept), "rejected": len(rejected)}


def _title(row):
    text = row.get("text") or ""
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    skip = {"feed post", "follow", "show translation", "… more"}
    for line in lines:
        low = line.lower()
        if low in skip or low == (row.get("author") or "").lower():
            continue
        if re.fullmatch(r"\d+[smhdw]|now|• 3rd\+", line, re.I):
            continue
        if len(line) < 24:
            continue
        return line[:110]
    return (row.get("author") or "Post")[:110]


def _blob(row):
    return " ".join(part for part in (row.get("title"), row.get("text"), row.get("headline")) if part)


def _plain(text):
    cleaned = text.encode("utf-16", "surrogatepass").decode("utf-16", "replace")
    return cleaned.replace("\u2028", " ").replace("\u2029", " ")


def _line(row):
    return _plain(json.dumps(row, ensure_ascii=False)) + "\n"


def publish():
    payload = load_page()
    posts = [post for post in (payload.get("posts") or []) if post.get("via") != "linkedin-login"]
    known = {post.get("url") for post in posts}
    ranked = sorted(load_kept(), key=lambda row: row.get("foundAt") or "", reverse=True)
    ranked.sort(key=lambda row: 0 if is_remote(_blob(row)) else 1)
    added = 0
    fresh = []
    for row in ranked:
        url = row.get("url") or ""
        if not url or url in known:
            continue
        remote = is_remote(_blob(row))
        fresh.append({
            "title": _title(row),
            "url": url,
            "author": row.get("author") or "",
            "when": row.get("when") or "",
            "text": (row.get("text") or "")[:900],
            "via": "linkedin-login",
            "workplace": "remote" if remote else "",
            "foundAt": row.get("foundAt") or _stamp(),
        })
        known.add(url)
        added += 1
    payload["posts"] = fresh + posts
    write_v2(PAGE, payload)
    return added


def load_kept():
    if not KEPT.exists():
        return []
    return [json.loads(line) for line in KEPT.read_text(encoding="utf-8").splitlines() if line.strip()]
