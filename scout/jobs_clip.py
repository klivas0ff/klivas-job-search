"""A copied LinkedIn jobs page. Nothing here talks to LinkedIn: every card in the copied HTML carries its own job id,
so each vacancy gets a real address. The description is present only for the vacancy that was open on the page.

Added to the list at once: a QA role, remote from Poland or Europe, not met before, company not on the list yet.
Without a description the row is marked "❓". Warsaw office or hybrid waits for you; the rest is left out with a reason.
"""

from __future__ import annotations

import html as htmllib
import re
import sys
from pathlib import Path

sys.path.append(str(Path(__file__).resolve().parents[1] / "ats_search"))
from claude_scout.policy.screen import EUROPE_RX, POLAND, screen  # noqa: E402  the ATS search's own rules
from scout.clip_history import BOARD_FIRMS, company_key, same_company

I = re.I
MARK = re.compile(r'componentkey="job-card-component-ref-(\d+)"')
QA_TITLE = re.compile(r"softwaretest\w*|\btestare\b|testledare|testingenj\w*|testspecialist\w*|testco[oö]rdinator\w*|testkoordinator\w*|systemtest\w*|testconsultant|testtekniker|teststrateg|\btestador\w*|\bpruebas\b|\bQA\b|quality assurance|quality engineer|\btest(?:s|er|ers|ing|ów|y)?\b|\btestowa\w+|\btesteu(?:r|se)\w*|\btest(?:ingenieur|manager)\w*|zapewniania jakości|тестир|тестув", I)
OTHER_QUALITY = re.compile(r"supplier|customer quality|food|pharma|\bGMP\b|manufactur|construction|laborator", I)
AUTOMATION = re.compile(r"testautomat\w*|automation|automat(?:yz|yc)|\bSDET\b|\bAQA\b|engineer in test\b", I)
STALE = re.compile(r"\b(?:[6-9]|1[01]) months? ago|\byears? ago", I)
JUNIOR = re.compile(r"\bjunior\b|\bintern(?:ship)?\b|\btrainee\b|stażyst", I)
WARSAW = re.compile(r"warsaw|warszawa|варшав", I)
PLACE = re.compile(
    r"^(.*?)\s*\((On-?site|Hybrid|Remote|Удал[её]нн\w*[^)]*|Работа\s+в\s+офисе|Гибридн\w*[^)]*|Zdaln\w*|Hybryd\w*|Stacjonarn\w*)\)\s*$",
    I,
)
MODE_MAP = (
    (re.compile(r"remote|удал|zdaln", I), "remote"),
    (re.compile(r"hybrid|гибрид|hybryd", I), "hybrid"),
    (re.compile(r"on-?site|офис|stacjonarn", I), "onsite"),
)
EU_PLACE = re.compile(
    r"poland|polsk|польш|польщ|warsaw|warszawa|варшав|"
    r"luxembourg|люксембург|germany|deutschland|герман|"
    r"denmark|danmark|дани\w*|spain|españa|испани|"
    r"netherlands|nederland|нидерланд|holland|голланд|"
    r"belgium|belgi\w*|бельги|austria|österreich|австри|"
    r"ireland|éire|ирланди|sweden|sverige|швеци|"
    r"portugal|португал|italy|italia|итали|czech|česk|чехи|"
    r"finland|suomi|финлян|norway|norge|норвег|"
    r"romania|românia|румын|hungary|magyar|венгри|"
    r"slovakia|slovensko|словаки|slovenia|slovenija|словени|"
    r"croatia|hrvatsk|хорват|greece|ελλάδα|греци|"
    r"bulgaria|българ|болгар|estonia|eesti|эстон|"
    r"latvia|latvija|латви|lithuania|lietuva|литв|"
    r"malta|cyprus|кипр|europe|европ|eu\b|eea\b|emea\b|cee\b|"
    r"worldwide|anywhere|global|remote",
    I,
)
TITLE_NOISE = re.compile(
    r"^Selected,\s*|\s*\((?:Verified job|подтвержденная вакансия|zweryfikowana oferta)\)",
    I,
)
POSTED = re.compile(r"^(?:Posted |Вакансия размещена |Opublikowano )", I)
ABOUT = re.compile(r"(?:About the job|О вакансии|Informacje o ofercie)", I)
ABOUT_END = re.compile(
    r"\n\s*(?:See how you compare|About the company|Set alert for similar|Exclusive Job Seeker|"
    r"О компании|Установить сигнал|Porównaj się|O firmie)",
)


def is_jobs_page(page_html: str) -> bool:
    return bool(MARK.search(page_html or ""))


def _mode(label: str) -> str:
    for rx, name in MODE_MAP:
        if rx.search(label or ""):
            return name
    return ""


def _lines(fragment: str) -> list[str]:
    fragment = fragment[fragment.find(">") + 1:]
    fragment = re.sub(r"<(script|style|svg)\b.*?</\1>", "", fragment, flags=re.S)
    return [htmllib.unescape(x).strip() for x in re.split(r"<[^>]*>", fragment) if x.strip() and not x.lstrip().startswith("<")]


def cards(page_html: str) -> list[dict]:
    parts = MARK.split(page_html)
    found: dict[str, dict] = {}
    for i in range(1, len(parts), 2):
        job, rows = parts[i], _lines(parts[i + 1][:30000])
        if len(rows) < 3 or rows[0].startswith("<"):
            continue
        title = TITLE_NOISE.sub("", rows[0]).strip()
        at = 2 if TITLE_NOISE.sub("", rows[1]).strip() == title else 1
        if len(rows) <= at + 1 or job in found:
            continue
        company, where = rows[at], rows[at + 1]
        if company == title and len(rows) > at + 2:
            company, where = rows[at + 1], rows[at + 2]
            at = at + 1
        m = PLACE.match(where)
        mode = _mode(m.group(2) if m else "") or _mode(title)
        found[job] = {"job": job, "title": title, "company": company, "location": m.group(1) if m else where,
                      "workplace": mode,
                      "when": next((x for x in rows[at + 2:at + 8] if POSTED.match(x)), ""),
                      "url": f"https://www.linkedin.com/jobs/view/{job}/"}
    return list(found.values())


def description(text: str, rows: list[dict]) -> tuple[str, str]:
    """-> (job id, description) of the vacancy that was open on the copied page."""
    m = ABOUT.search(text or "")
    if not m:
        return "", ""
    at = m.start()
    head, body = text[:at][-1500:], text[m.end():]
    end = ABOUT_END.search(body)
    body = body[:end.start()] if end else body[:12000]
    for c in rows:
        near = head[-900:]
        if c["title"] in near and c["company"] in near and (f"{c['company']} •" in near or f"Company logo for, {c['company']}" in near):
            return c["job"], body.strip()
    return "", ""


def judge(card: dict, text: str, history) -> tuple[str, str]:
    """-> (add | look | skip, why)"""
    title, place, mode = card["title"], card["location"], card["workplace"]
    if not QA_TITLE.search(title) or OTHER_QUALITY.search(title):
        return "skip", "это не тестирование ПО"
    if AUTOMATION.search(title) and not re.search(r"manual", title, I):
        return "skip", "автоматизация в названии роли"
    if JUNIOR.search(title):
        return "skip", "начальный уровень"
    status = history.status(card)[0]
    if status != "new":
        return "skip", {"applied": "уже откликались", "marked": "стоит ваша отметка", "company_applied": "в компании уже есть отклик",
                        "company_hidden": "компания скрыта", "closed": "отмечена закрытой", "on_old_board": "уже в списке"}.get(status, status)
    firm = company_key(card["company"])
    if firm and firm not in BOARD_FIRMS and any(same_company(firm, f) for f, _ in history.board_roles if f):
        return "skip", "компания уже есть в списке"
    in_reach = bool(POLAND.search(place) or EUROPE_RX.search(place) or EU_PLACE.search(place) or re.search(r"worldwide|anywhere", place, I))
    if mode != "remote" and not WARSAW.search(place):
        return "skip", "офис или формат не remote вне Варшавы"
    if mode == "remote" and not in_reach:
        return "skip", "удалённо, но в другой стране"
    verdict = screen(title, place, text, mode) if text else None
    if verdict and verdict["verdict"] == "RED":
        code, quote = verdict["reasons"][0]
        return "skip", f"по описанию не подходит ({code}): {quote[:120]}"
    if mode != "remote":
        return "look", "Варшава, не remote: решать вам"
    if verdict and verdict["verdict"] != "GREEN":
        return "look", "описание прочитано, но есть вопросы"
    if STALE.search(card.get("when") or ""):
        return "look", "объявлению полгода или больше"
    return "add", "remote, блокеров по описанию нет" if verdict else "remote, описание не скопировано"


def board_row(card: dict, described: bool) -> dict:
    title = card["title"] if described else f"❓ {card['title']} — требования не прочитаны"
    return {"title": title, "url": card["url"], "company": card["company"], "location": card["location"],
            "workplace": card["workplace"] or "unknown", "sources": ["linkedin"], "country": ""}
