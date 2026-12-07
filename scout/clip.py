"""Scout mode: you copy a LinkedIn page (Cmd+A, Cmd+C) and paste it into the extension.

Nothing here talks to LinkedIn. Posts are split, grouped (take / look / skip) with a reason and kept in
data/scout/clip/; a post goes to the Posts tab when you give its link. A copied jobs page goes to the vacancies list.
The second screen is the same one the ATS search uses (ats_search/claude_scout/policy/screen.py).
"""
from __future__ import annotations

import hashlib
import html as html_lib
import json
import os
import re
import sys
import threading
import unicodedata
from datetime import datetime, timezone
from pathlib import Path

from core.home import data_root
from scout import jobs_clip
from scout.clip_history import load, url_key
from claude_scout.policy.screen import screen  # path set by jobs_clip

ROOT = data_root()
STORE = ROOT / "data" / "scout" / "clip"
OUT = ROOT / "out" / "scout"
PERMALINK = re.compile(r"^https://(?:lnkd\.in/p/|(?:www\.)?linkedin\.com/(?:posts|feed/update)/)[^\s\"'<>]+$")
_LOCK = threading.Lock()
I = re.I

TIME = re.compile(r"^\s*\d+\s?(?:s|m|h|d|w|mo|yr|y|сек\.?|мин\.?|ч\.?|дн\.?|д\.?|нед\.?|мес\.?|г\.?)\s*•", I)
DEGREE = re.compile(r"•\s*(?:1st|2nd|3rd\+?|Following|[123]-?й)(?!\w)", I)
FOLLOWERS = re.compile(r"^[\d.,\s]+(?:followers|подписчик\w*)$", I)
CHROME = re.compile(r"^(?:feed post|follow|\+ follow|following|connect|visit my website|view my newsletter|подписаться|…\s*more|…\s*see more|\.\.\.more|…ещё|show translation|see translation|activate to view larger image,?|image|premium|verified)$", I)
MORE = re.compile(r"(?:…|\.\.\.)\s*(?:more|see more|ещё)\s*$", I)

QA = re.compile(r"\bQA\b|quality assurance|\btesters?\b|\btest(?:ing)? (?:engineer|lead|analyst|manager|specialist|consultant)|head of (?:QA|quality|testing)|\bSDET\b|тестировщик|тестувальник|инженер по тестированию|інженер з тестування|\bQC engineer", I)
SEEKER = re.compile(r"#open ?to ?work|\bI(?:'|’)?m (?:now |currently |actively )?(?:open to|looking for|seeking)\b[^.]{0,60}(?:opportunit|role|job|position)|\bI am (?:now |currently |actively )?(?:open to|looking for|seeking)\b[^.]{0,60}(?:opportunit|role|job|position)|looking for my next|colleague[^.]{0,80}available for hire|great QA looking for a new position|open to (?:new )?(?:work|opportunities)\b|ищу (?:работу|новые возможности|проект)|шукаю (?:роботу|нові можливості|проєкт)|в поиске (?:работы|новых возможностей)|у пошуку (?:роботи|нових можливостей)", I)
MASS = re.compile(r"\bGC\s*/\s*USC\b|\bUSC\s*/\s*GC\b|green card holders|\bC2C\b|corp[- ]to[- ]corp|\bW[- ]?2\b|\bhot ?list\b|bench ?sales|\bH1-?B\b|global talent (?:network|pool|community)", I)
COURSE = re.compile(r"free (?:demo|training|webinar)|\bbootcamp\b|enrol+ (?:now|today)|placement (?:assistance|support)|new batch|join our (?:course|training)|interview prep|one[- ]time payment|premium (?:whatsapp )?job|training (?:starts|programs?\b)|experience program|register today|book now", I)
HIRING = re.compile(r"#hiring|\bhiring\b(?! (?:pipeline|managers?|process))|looking for (?:a |an |our |talented |experienced |skilled |passionate )|we(?:'|’)?re (?:now )?looking|we are (?:now )?looking|\bvacanc|open (?:positions?|roles?)|apply (?:here|now|today|via|at|directly)|send (?:your |us (?:your )?)?(?:cv|resume)|share (?:your )?(?:updated )?(?:cv|resume)|join (?:our|the) (?:\w+ )?team|job (?:description|alert|opening)|\brecruiting\b|recrutons|buscamos|contratando|szukamy|poszukujemy|шукаємо|шукаєм|\bищем\b|вакансі|ваканси|new (?:contract )?(?:role|opportunity)|is seeking|are seeking|\bseeks\b", I)
NOT_SOFT = re.compile(r"QA\s*/\s*Q[CE]\b|QC\s*/\s*QA|\bQAQC\b|pharm\w*|\bGMP\b|medical (?:coding|billing|device)|dental|denial|\bAR callers?\b|construction|\bcivil\b|mechanical|electrical|welding|oil (?:&|and) gas|\bfoods?\b|manufactur\w*|power plant|steel|solar|sterile|\bQMS\b|first response|higher education|\bQA Travel\b|ultrasound|call cent(?:er|re)|insurance claims", I)
SOFT = re.compile(r"software|web ?(?:app|site|application)|mobile app|\bAPI\b|test cases?|regression|\bJira\b|\bSQL\b|selenium|playwright|cypress|manual testing|bug (?:report|track)|\bUAT\b|\bSaaS\b", I)
OTHER_ROLE = re.compile(r"developer|software engineer|expert|specialist|annotat|scrum master|product (?:owner|manager)", I)
AGGREGATOR = re.compile(r"jobsrmine\.com", I)
CARD_MODE = re.compile(r"^(.*?)\s*\((On-?site|Hybrid|Remote)\)\s*$", I)
CARD_NEW = re.compile(r"^We(?:'|’)?re #hiring a new .+ in (.+?)\. Apply today", I)
TAIL = re.compile(r"^(?:view (?:image|company: .*|job)|[\d.,\s+·•]+|.*\b\d+ (?:reactions?|comments?|reposts?)\d*.*|actively reviewing applicants|you(?:'|’)d be a top applicant|\d+ interested|interested)$", I)
EXCLUDED_MARKET = re.compile(r"₹|\bsurat\b|\branchi\b|\bthane\b|\bnepal\b|gujarat|madurai|sri ?lanka|\bcolombo\b|\bamman\b|\+91[\s-]?\d{5}|\bpvt\.? ltd\b|\blacs\b|\bLPA\b|coimbatore|mohali|siruseri|karnataka|tamil ?nadu|madhya pradesh|rajasthan|\bkochi\b|cochin|ahmedabad|kolkata|indore|\bjakarta\b|saudi|\bKSA\b|riyadh|rabigh|\bdubai\b|\bUAE\b|abu dhabi|\bqatar\b|\boman\b|bahrain|kuwait|yerevan|armenia|dhaka|islamabad|\bindia\b|bengaluru|bangalore|hyderabad|\bpune\b|chennai|noida|gurgaon|gurugram|mumbai|\bdelhi\b|pakistan|lahore|karachi|bangladesh|vietnam|philippines|manila|indonesia|malaysia|thailand|\bchina\b|\bjapan\b|singapore|\brussia\b|moscow|москв\w*|росси[яи]|казахстан\w*|kazakhstan|almaty|алматы|астан\w*", I)
POLAND_EU = re.compile(r"\bpoland\b|warsaw|warszawa|\bEurope\b|\bEU\b|\bEEA\b|\bEMEA\b|worldwide|anywhere|польш\w*|польщ\w*|варшав\w*|європ\w*|европ\w*", I)

WHY = {"GEO_EXPLICIT_DENY": "география не подходит", "GEO_RESIDENCY": "нужно жить в другой стране", "GEO_WORK_AUTH": "нужно разрешение на работу в другой стране",
       "GEO_CLOSED_LIST": "закрытый список стран", "OFFICE_REQUIRED": "офис или гибрид в другой стране", "AUTO_CODING_REQUIRED": "нужно писать автотесты",
       "AUTO_HANDS_ON_REQUIRED": "обязателен практический опыт автоматизации", "LANGUAGE_REQUIRED": "обязателен другой язык", "DOMAIN_MISMATCH": "это не тестирование ПО",
       "LEVEL_JUNIOR": "начальный уровень"}


def _norm(text: str) -> str:
    return re.sub(r"\W+", "", MORE.sub("", text or "").lower())


def split(raw: str) -> list[dict]:
    """The text of a copied page -> [{author, text, when, collapsed}]. A post is found by its age line ("2d • Edited •")."""
    lines = [" ".join(x.split()) for x in raw.replace("\r", "").split("\n")]
    marks = [i for i, x in enumerate(lines) if TIME.match(x)]
    heads = []
    for n, i in enumerate(marks):
        floor = marks[n - 1] + 1 if n else 0
        back = [j for j in range(max(floor, i - 12), i) if lines[j]]
        start, author = None, ""
        for pos in range(len(back) - 1, -1, -1):
            j = back[pos]
            if DEGREE.search(lines[j]) or FOLLOWERS.match(lines[j]):
                own = "" if FOLLOWERS.match(lines[j]) else lines[j].split("•")[0].strip()
                if own:
                    start, author = j, own
                elif pos:
                    start, author = back[pos - 1], lines[back[pos - 1]]
                break
        if start is None and back:
            j = back[max(0, len(back) - 2)]
            start, author = j, lines[j]
        heads.append((start if start is not None else i, i, author))
    posts = []
    for n, (_, i, author) in enumerate(heads):
        end = heads[n + 1][0] if n + 1 < len(heads) else len(lines)
        for j in range(i + 1, end):
            if lines[j] in ("Like", "Нравится") and any(x in ("Comment", "Комментировать") for x in lines[j + 1:j + 4]):
                end = j
                break
        body = []
        for x in lines[i + 1:end]:
            x = MORE.sub("", x).strip()  # a copied page carries the whole text even when "…more" is not opened
            if x and not CHROME.match(x) and x != "Feed post":
                body.append(x)
        while body and (TAIL.match(body[-1]) and body[-1].lower() != "view job" or re.fullmatch(r".{0,60} and [\d.,]+ others?", body[-1])):
            body.pop()
        if body:
            posts.append({"author": re.sub(r"^View company:\s*", "", author), "text": "\n".join(body), "when": lines[i].split("•")[0].strip()})
    return posts


def card(rows: list[str]) -> tuple[str, str]:
    """(place, mode) from the job card or the standard "We're #hiring a new X in Y" line."""
    for i, x in enumerate(rows):
        if x.lower() == "view job":
            for y in rows[max(0, i - 4):i][::-1]:
                if m := CARD_MODE.match(y):
                    return m.group(1).strip(), m.group(2).lower().replace("-", "")
    for x in rows:
        if m := CARD_NEW.match(x):
            return m.group(1), ""
    return "", ""


def classify(post: dict) -> dict:
    """-> {group: take | look | skip, why, quote, title, place}"""
    text = unicodedata.normalize("NFKC", post["text"])  # "bold" Unicode letters hide words from the rules
    rows = [x for x in text.split("\n") if x.strip()]
    head = "\n".join(rows[:7])[:600]
    named = rows[:7] + [x for x in rows[7:] if re.match(r"^\W*(?:position|role|job title|title)\b", x, I)]
    title = next((x for x in named if QA.search(x)), rows[0] if rows else "")[:120]
    place, mode = card(rows)
    place = place or next((re.sub(r"^\W*(?:(?:job )?location\s*[:\-–]\s*)?", "", x, flags=I)[:100] for x in rows if re.match(r"^\W*(?:job )?location\s*[:\-–]|^\s*📍", x, I)), "")

    def out(group, why, quote=""):
        return {"group": group, "why": why, "quote": quote[:200], "title": title, "place": place}

    def around(m, source=text):
        return " ".join(source[max(0, m.start() - 60): m.end() + 60].split())

    if m := SEEKER.search(text):
        return out("skip", "человек сам ищет работу", around(m))
    if m := COURSE.search(text):
        return out("skip", "реклама курсов или программы", around(m))
    if not QA.search(text) and not re.search(r"QA\s*/\s*QC", text, I):
        return out("skip", "нет QA-роли")
    if not HIRING.search(text):
        return out("skip", "это не вакансия (статья, новость, достижение)")
    if m := MASS.search(text):
        return out("skip", "массовая рассылка рекрутеров (C2C/W2)", around(m))
    lead = next((x for x in rows[:4] if re.search(r"hiring|role|position|opportunity", x, I) and OTHER_ROLE.search(x)), "")
    if lead and not any(QA.search(x) for x in rows[:3]):
        return out("skip", "ищут не QA: тестирование только упомянуто", lead)
    soft = len({x.lower() for x in SOFT.findall(text)})
    if (m := NOT_SOFT.search(head + "\n" + place)) and soft < 2:
        return out("skip", "это не тестирование ПО", around(m, head + "\n" + place))
    if not any(QA.search(x) for x in named):
        return out("skip", "ищут не QA: тестирование только упомянуто", rows[0] if rows else "")
    m = EXCLUDED_MARKET.search(place) or (None if POLAND_EU.search(text) else EXCLUDED_MARKET.search(text))
    if m:
        return out("skip", "рынок вне поиска (Азия, Россия, Казахстан)", place or around(m))
    if mode in ("onsite", "hybrid") and not re.search(r"poland|warsaw|warszawa", place, I):
        return out("skip", "офис или гибрид в другой стране", f"{place} ({mode})")
    if m := AGGREGATOR.search(text):
        return out("skip", "перепост сайта-агрегатора (jobsrmine)", around(m))
    if re.search(r"\bautomation\b", title, I) and not re.search(r"manual", title, I):
        return out("skip", "автоматизация в названии роли", title)
    if mode == "remote" and re.fullmatch(r"United States|United Kingdom|Canada|.+, [A-Z]{2}", place.strip()):
        return out("skip", "удалённо только внутри другой страны", place)
    r = screen(title, place, text, "remote" if mode == "remote" else "")
    if r["verdict"] == "RED":
        code, quote = r["reasons"][0]
        return out("skip", WHY.get(code, code), quote)
    tools = re.search(r"^\W*skills?\s*:.*\b(?:selenium|playwright|cypress|appium|webdriver\w*)\b.*$", text, I | re.M)
    if tools:
        return out("look", "в навыках инструменты автотестов: проверить требования", tools.group(0))
    if r["verdict"] == "GREEN":
        return out("take", "QA, блокеров нет, из Польши можно", r["allowed"] or place)
    if r["verdict"] == "LIKELY":
        return out("look", "похоже, набирают только в своей стране", place)
    notes = {c for c, _ in r["notes"]}
    if not re.search(r"remote|удал[её]н|віддален|zdaln|télétravail|remoto", text, I):
        why = "удалёнка не названа"
    elif "AUTO_SUPPORT_UNCLEAR" in notes:
        why = "проверить объём автоматизации"
    else:
        why = "удалённо, но не сказано откуда" if "GEO_UNKNOWN" in notes else "проверить условия"
    return out("look", why, next((q for _, q in r["notes"] if q), ""))


def reclassify(store: Path = STORE) -> int:
    """Judge the kept posts again after a rule change; links and the owner's marks stay."""
    with _LOCK:
        known = _read(store / "posts.json", {})
        for row in known.values():
            if row.get("kind") == "job":
                continue
            text = [MORE.sub("", x).strip() for x in row["text"].split("\n")]
            while text and (TAIL.match(text[-1]) and text[-1].lower() != "view job" or not text[-1]):
                text.pop()
            row["text"] = "\n".join(x for x in text if x)
            row["author"] = re.sub(r"^View company:\s*", "", row["author"])
            row.pop("collapsed", None)
            seen_there = row.get("why") == "уже есть на вашей доске"
            row.update(classify(row))
            if seen_there:
                row.update(group="skip", why="уже есть на вашей доске")
        _save(store / "posts.json", known)
    return len(known)


def _read(path: Path, default):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return default


def _save(path: Path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(value, ensure_ascii=False, indent=1), encoding="utf-8")
    os.replace(tmp, path)


def board_signatures() -> set[str]:
    data = _read(OUT / "v2-data.json", {})
    return {_norm(p.get("text"))[:80] for p in data.get("posts") or []}


def paste(raw: str, store: Path = STORE, on_board: set[str] | None = None, html: str = "") -> dict:
    """Split and judge a pasted page; remember every post so it is reported as new only once."""
    if jobs_clip.is_jobs_page(html):
        return paste_jobs(raw, html, store)
    found = split(raw)
    on_board = board_signatures() if on_board is None else on_board
    now = datetime.now(timezone.utc).isoformat(timespec="seconds")
    with _LOCK:
        known = _read(store / "posts.json", {})
        fresh, repeated = [], 0
        for p in found:
            key = hashlib.sha1((p["author"].lower() + "|" + _norm(p["text"])[:80]).encode()).hexdigest()[:16]
            old = known.get(key)
            if old:
                repeated += 1
                continue
            row = {"id": key, **p, **classify(p), "seen": now, "url": (old or {}).get("url", ""), "state": ""}
            if _norm(p["text"])[:80] in on_board:
                row["group"], row["why"] = "skip", "уже есть на вашей доске"
            known[key] = row
            fresh.append(row)
        _save(store / "posts.json", known)
    return {"found": len(found), "new": fresh, "repeated": repeated, "open": pending(store)}


def _publish_jobs(rows_file: Path) -> dict:
    """Add vacancy cards to the vacancies list of this app."""
    from scout.v2_page import load_v2_payload, write_v2

    payload = load_v2_payload(OUT)
    jobs = payload.get("jobs") or []
    known = {url_key(j.get("url")) for j in jobs}
    stamp = datetime.now(timezone.utc).isoformat(timespec="seconds")
    new = [{"title": r["title"], "url": r["url"], "company": r["company"], "location": r["location"], "workplace": r["workplace"],
            "kind": "qa", "sources": ["LinkedIn"], "geo": r.get("country") or "", "foundAt": stamp, "via": "scout-clip",
            "channel": "linkedin"} for r in _read(rows_file, []) if url_key(r["url"]) not in known]
    if new:
        payload["jobs"] = new + jobs
        write_v2(OUT / "v2.html", payload)
    return {"added": len(new)}


def paste_jobs(raw: str, html: str, store: Path = STORE, history=None, publish=_publish_jobs) -> dict:
    """A copied jobs page: every card is judged; what qualifies goes straight to the vacancies list."""
    found = jobs_clip.cards(html)
    open_id, body = jobs_clip.description(raw, found)
    history = history or load()
    now = datetime.now(timezone.utc).isoformat(timespec="seconds")
    with _LOCK:
        known = _read(store / "posts.json", {})
        fresh, repeated, to_add = [], 0, []
        for c in found:
            key, text = "job-" + c["job"], body if c["job"] == open_id else ""
            old = known.get(key)
            # a card seen before is judged again only when its description arrives for the first time
            if old and (old.get("state") or old.get("described") or not text):
                repeated += 1
                continue
            verdict, why = jobs_clip.judge(c, text, history)
            row = {"id": key, "kind": "job", "author": c["company"], "title": c["title"], "place": c["location"],
                   "text": "\n".join(x for x in (c["title"], f"{c['location']} {c['workplace']}".strip(), text[:6000]) if x),
                   "when": c["when"].replace("Posted ", ""), "url": c["url"], "quote": "", "seen": now, "state": "",
                   "described": bool(text), "group": {"add": "take", "look": "look", "skip": "skip"}[verdict], "why": why}
            known[key] = row
            fresh.append(row)
            if verdict == "add":
                to_add.append((row, jobs_clip.board_row(c, bool(text))))
        answer = {}
        if to_add:
            rows_file = store / "jobs-take.json"
            _save(rows_file, [r for _, r in to_add])
            answer = publish(rows_file)
            if not answer.get("error"):
                for row, _ in to_add:
                    row["state"] = "taken"
            else:
                for row, _ in to_add:
                    row["why"] += "; записать не удалось: " + answer["error"]
        _save(store / "posts.json", known)
    added = sum(r["state"] == "taken" for r, _ in to_add)
    return {"found": len(found), "new": fresh, "repeated": repeated, "added": added, "open": pending(store)}


def take_job(key: str, store: Path = STORE, publish=_publish_jobs) -> dict:
    """The owner decided on a vacancy card that was waiting: its address is already known."""
    with _LOCK:
        known = _read(store / "posts.json", {})
        row = known.get(key)
        if not row:
            return {"ok": False, "error": "вакансия не найдена"}
        card = {"title": row["title"], "url": row["url"], "company": row["author"], "location": row.get("place") or "",
                "workplace": row["text"].split("\n")[1].split()[-1] if "\n" in row["text"] else ""}
        if card["workplace"] not in ("remote", "hybrid", "onsite"):
            card["workplace"] = ""
        rows_file = store / "jobs-take.json"
        _save(rows_file, [jobs_clip.board_row(card, bool(row.get("described")))])
        answer = publish(rows_file)
        if answer.get("error"):
            return {"ok": False, "error": "не записано: " + answer["error"]}
        row["state"] = "taken"
        _save(store / "posts.json", known)
    return {"ok": True, "note": "добавлена в список вакансий", "open": pending(store)}


def pending(store: Path = STORE) -> list[dict]:
    rows = [r for r in _read(store / "posts.json", {}).values() if r["group"] != "skip" and not r.get("state")]
    rows.sort(key=lambda r: r["seen"], reverse=True)
    return sorted(rows, key=lambda r: r["group"] != "take")


def everything(store: Path = STORE) -> list[dict]:
    return list(_read(store / "posts.json", {}).values())


def drop(key: str, store: Path = STORE) -> dict:
    with _LOCK:
        known = _read(store / "posts.json", {})
        if key not in known:
            return {"ok": False, "error": "пост не найден"}
        known[key]["state"] = "dropped"
        _save(store / "posts.json", known)
    return {"ok": True, "open": pending(store)}


def _publish(post: dict) -> str:
    """Add one post to the Posts tab. -> "added" or "duplicate"."""
    from scout.v2_page import load_v2_payload, write_v2

    payload = load_v2_payload(OUT)
    posts = payload.get("posts") or []
    known = {p.get("url") for p in posts} | set(payload.get("passed_posts") or [])
    if post["url"] in known or any(_norm(p.get("text"))[:80] == _norm(post["text"])[:80] for p in posts):
        return "duplicate"
    payload["posts"] = [post] + posts
    write_v2(OUT / "v2.html", payload)
    return "added"


def take(key: str, url: str, store: Path = STORE, publish=_publish) -> dict:
    """You gave the post's own link: put it on the Posts tab."""
    if key.startswith("job-"):
        return take_job(key, store)
    url = url.strip().split("?")[0]
    if not PERMALINK.match(url):
        return {"ok": False, "error": "это не ссылка на пост: нужна из «Copy link to post»"}
    with _LOCK:
        known = _read(store / "posts.json", {})
        row = known.get(key)
        if not row:
            return {"ok": False, "error": "пост не найден"}
        result = publish({"author": row["author"], "text": row["text"], "url": url, "query": "скаут: " + row["why"], "via": "scout-clip",
                          "foundAt": datetime.now(timezone.utc).isoformat(timespec="seconds"), "workplace": "unknown"})
        row["state"], row["url"] = "taken", url
        _save(store / "posts.json", known)
    return {"ok": True, "note": "добавлен на доску" if result == "added" else "уже был на доске", "open": pending(store)}


def handle(message: dict) -> dict:
    if message.get("action") == "take":
        return take(str(message.get("id")), str(message.get("url")))
    if message.get("action") == "drop":
        return drop(str(message.get("id")))
    return paste(str(message.get("text") or ""), html=str(message.get("html") or ""))


def page() -> str:
    """Every pasted post and vacancy with its verdict, for reading; actions stay in the extension."""
    names = {"take": "Брать", "look": "Глянуть", "skip": "Отсеяно"}
    rows = sorted(everything(), key=lambda r: ("take", "look", "skip").index(r["group"]))
    esc = html_lib.escape
    items = "".join(
        f"<details data-g='{r['group']}'><summary><b class='{r['group']}'>{names[r['group']]}</b> <span class=why>{esc(r['why'])}</span> · "
        f"{esc(r['author'] or '?')} — {esc(r['title'])}</summary><pre>{esc(r['text'])}</pre></details>" for r in rows)
    buttons = "".join(f"<button onclick=\"f('{g}')\">{names[g]} {sum(r['group'] == g for r in rows)}</button>" for g in names)
    return ("<!doctype html><meta charset=utf-8><meta name=viewport content='width=device-width,initial-scale=1'><title>Скаут</title>"
            "<style>body{font:14px/1.45 system-ui;margin:16px auto;max-width:900px;padding:0 12px;color-scheme:light dark}"
            "details{border-bottom:1px solid #8884;padding:7px 0}summary{cursor:pointer}pre{white-space:pre-wrap;overflow-wrap:anywhere;font:13px/1.45 system-ui}"
            ".take{color:#1a9c4a}.look{color:#c98a00}.skip{color:#888}.why{color:#888}button{margin:0 6px 10px 0;padding:5px 10px}</style>"
            f"<h2>Скаут: {len(rows)}</h2><button onclick=\"f('')\">Все</button>{buttons}{items}"
            "<script>function f(g){document.querySelectorAll('details').forEach(d=>d.hidden=!!g&&d.dataset.g!==g)}</script>")
