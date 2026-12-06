"""Фразы вакансии, которых нет в словаре навыков.

Словарь знает SQL и manual testing. Он не знает механику продукта:
депозиты, ставки, бонусы, проводки. Такие перечни — это и есть отличие
вакансии. Их показываем отдельным вопросом: опыт в компании, своим
пользованием, или оба варианта.
"""
import hashlib
import re

from . import terms as tm
from .vacancy import QUESTIONS_MARK


_SUPPORT = re.compile(
    r'\b(sql|jira|git|postman|confluence|excel|chatgpt|claude|english|llm|automation)\b', re.I)
_SKIP_THEME = re.compile(
    r'\b(team|remote|hybrid|on-?site|full[ -]?time|part[ -]?time|native|contract|freelance)\b', re.I)
_DOMAIN = re.compile(
    r'\b(crypto|wallet|casino|bet|bonus|ledger|blockchain|on-chain|onchain|deposit|withdrawal|'
    r'payout|wager|igaming|i-gaming|payment|fintech|balance|game|player|chain)\b', re.I)
_MONEY = re.compile(r'\b(deposit|withdrawal|settlement|bonus|ledger|payout|wager)\b', re.I)
_PROCESS = re.compile(r'^(trace|work|test|use|flag|verify|close|play|think|hunt)\b', re.I)
_COMPANY_VOICE = re.compile(
    r"\b(we love|we believe|you'll join|we are a|we're a|founded by|top-notch|office spaces|"
    r"our culture|equal opportunity)\b", re.I)


def title_themes(title):
    """Тема из скобок названия: Crypto Casino, не AI-Native Team и не Remote."""
    found = []
    for inner in re.findall(r'\(([^)]+)\)', title or ''):
        for part in re.split(r'\s*/\s*|\s*,\s*', inner):
            part = part.strip(' .')
            if len(part) < 3 or _SKIP_THEME.search(part):
                continue
            if part.lower() not in [x.lower() for x in found]:
                found.append(part)
    return found[:2]


def extract(text):
    body = (text or '').split(QUESTIONS_MARK)[0]
    ranked = []
    seen = set()
    for sentence in _sentences(body):
        chunks = _chunks(sentence)
        if len(chunks) < 3:
            continue
        if _COMPANY_VOICE.search(sentence):
            continue
        if _skill_list(chunks):
            continue
        if _SUPPORT.search(sentence[:48]) and not _DOMAIN.search(sentence):
            continue
        domain = len(_DOMAIN.findall(sentence))
        score = len(chunks) * 2 + min(domain, 4)
        if _MONEY.search(sentence):
            score += 3
        if _PROCESS.match(sentence):
            score -= 6
        if score < 8:
            continue
        line = re.sub(r'\s+', ' ', sentence).strip()
        if len(line) > 240:
            continue
        if re.search(r'\b(years of|strong experience|strong knowledge|communication skills|ability to)\b', sentence, re.I):
            continue
        key = line.lower()
        if key in seen:
            continue
        seen.add(key)
        ranked.append((score, {
            'id': 'h:' + hashlib.md5(key.encode()).hexdigest()[:10],
            'label': _label(sentence, chunks),
            'line': line[:320],
        }))
    ranked.sort(key=lambda item: -item[0])
    return [item for _, item in ranked[:2]]


def _sentences(text):
    flat = re.sub(r'\s+', ' ', text or '').strip()
    return [part.strip() for part in re.split(r'(?<=[.!?])\s+', flat) if len(part.strip()) > 40]


def _chunks(sentence):
    body = sentence
    if ':' in sentence:
        tail = sentence.split(':')[-1]
        if tail.count(',') >= 2:
            body = tail
    clean = []
    for part in body.split(','):
        part = re.sub(r'^and\s+', '', part.strip(' .'), flags=re.I).strip()
        words = part.split()
        if 1 <= len(words) <= 8 and 3 <= len(part) <= 60:
            clean.append(part)
    return clean


def _skill_list(chunks):
    known = 0
    for chunk in chunks:
        if tm.find_in(chunk.lower()):
            known += 1
    return known * 2 >= len(chunks)


def _label(sentence, chunks):
    if len(chunks[0].split()) >= 3:
        label = chunks[0]
    else:
        head = sentence.split(':')[0].strip(' .')
        label = head if 8 < len(head) <= 60 else ', '.join(chunks[:3])
    return label[:70]
