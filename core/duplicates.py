import html
import json
import os
import re

from scout.job_identity import company_key as _raw_company_key
from scout.job_identity import same_role

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LEDGER = os.path.join(ROOT, 'data', 'applications.json')
THREADS = os.path.join(ROOT, 'threads')

_PREFIX = re.compile(r'^(jobs at|careers at|work at|вакансии)\s+', re.I)
_NOISE = re.compile(
    r'\b(remote|hybrid|onsite|careers|jobs|hiring|www|удаленно|віддалено)\b', re.I)
_DOMAIN = re.compile(r'\.(com|io|ai|net|ua|de|pl|co)\b', re.I)
_WORD = re.compile(r'[a-zа-яіїєґ0-9]{4,}', re.I)
_STOP = {
    'with', 'from', 'that', 'this', 'your', 'have', 'will', 'about', 'role', 'team',
    'work', 'working', 'experience', 'years', 'year', 'testing', 'test', 'tests',
    'engineer', 'manual', 'senior', 'middle', 'junior', 'quality', 'assurance',
    'responsibilities', 'requirements', 'looking', 'skills', 'ability', 'strong',
    'including', 'using', 'across', 'within', 'their', 'they', 'what', 'when',
    'which', 'where', 'into', 'also', 'such', 'other', 'than', 'been', 'being',
    'must', 'need', 'well', 'good', 'plus', 'would', 'should', 'could', 'make',
    'product', 'products', 'company', 'join', 'apply', 'application',
}


_AGGREGATORS = {
    'ingame', 'ingamejob', 'djinni', 'dou', 'linkedin', 'indeed', 'glassdoor',
    'reed', 'xing', 'hitmarker', 'remotive', 'arbeitnow', 'wellfound', 'greenhouse',
    'lever', 'ashby', 'workable', 'notion', 'justjoin', 'nofluffjobs', 'cypruswork',
    'jobsch', 'meteojob', 'jobware', 'pracuj', 'stepstone', 'totaljobs', 'himalayas',
    'jobindex',
}


def is_aggregator(name):
    return company_key(name) in _AGGREGATORS


def company_key(name):
    raw = html.unescape(name or '')
    raw = raw.split('|')[0].split('·')[0]
    raw = _PREFIX.sub('', raw.strip())
    raw = _NOISE.sub(' ', raw)
    raw = _DOMAIN.sub(' ', raw)
    return _raw_company_key(raw)


def _core_role(role):
    text = role or ''
    text = re.sub(r'\s*\(\s*qa\b[^)]*$', '', text, flags=re.I)
    text = re.sub(
        r'\s+[-–—]\s*(poland|warsaw|warszawa|cyprus|kyiv|kiev|remote|london|'
        r'limassol|berlin|germany|ukraine)\s*$',
        '', text, flags=re.I)
    return text.strip(' -–—')


def _roles_match(left, right):
    if same_role(left, right) or same_role(right, left):
        return True
    a, b = _core_role(left), _core_role(right)
    return bool(a and b and (same_role(a, b) or same_role(b, a)))


def _tokens(text):
    return {word.lower() for word in _WORD.findall(text or '') if word.lower() not in _STOP}


def _jaccard(left, right):
    if not left or not right:
        return 0.0
    shared = left & right
    if not shared:
        return 0.0
    return len(shared) / len(left | right)


def _read_text(slug):
    path = os.path.join(THREADS, slug, 'vacancy.txt')
    if not os.path.exists(path):
        return ''
    try:
        with open(path, encoding='utf-8') as fh:
            text = fh.read()
    except OSError:
        return ''
    mark = text.find('===== Вопросы формы отклика')
    if mark >= 0:
        text = text[:mark]
    return text[:6000]


def load_ledger():
    if not os.path.exists(LEDGER):
        return []
    try:
        with open(LEDGER, encoding='utf-8') as fh:
            data = json.load(fh)
    except (OSError, json.JSONDecodeError):
        return []
    return data if isinstance(data, list) else []


def candidates(threads):
    rows = []
    for meta in threads or []:
        slug = meta.get('slug') or ''
        rows.append({
            'slug': slug,
            'company': meta.get('company') or '',
            'role': meta.get('role') or '',
            'applied': bool(meta.get('applied')),
            'via': meta.get('applied_via') or '',
            'open': 'http://localhost:8765/#%s' % slug if slug else '',
            'text': _read_text(slug),
        })
    known = {company_key(row['company']) for row in rows}
    for item in load_ledger():
        key = company_key(item.get('company'))
        if not key or key in known:
            continue
        rows.append({
            'slug': '',
            'company': item.get('company') or '',
            'role': item.get('role') or '',
            'applied': bool(item.get('applied', True)),
            'via': item.get('via') or '',
            'open': '',
            'text': '',
        })
    return rows


def find_alerts(company, role, text, found_slug, threads):
    page_company = company_key(company)
    page_role = role or ''
    page_tokens = _tokens(text)
    found = []
    others = []
    for row in candidates(threads):
        saved_company = company_key(row['company'])
        company_hit = bool(page_company and saved_company and not is_aggregator(company) and not is_aggregator(row['company']) and (
            page_company == saved_company
            or (min(len(page_company), len(saved_company)) >= 4
                and (page_company in saved_company or saved_company in page_company)
                and min(len(page_company), len(saved_company)) / max(len(page_company), len(saved_company)) >= 0.6)
        ))
        role_hit = _roles_match(page_role, row['role'])
        overlap = _jaccard(page_tokens, _tokens(row['text']))
        kind = ''
        rank = 0
        if row['slug'] and row['slug'] == found_slug:
            kind, rank = 'saved', 100
        elif company_hit and role_hit:
            kind, rank = 'role', 80
        elif overlap >= 0.58:
            kind, rank = 'text', 75
        elif company_hit and overlap >= 0.34:
            kind, rank = 'text', 70
        elif company_hit:
            kind, rank = 'company', 45
        if not kind:
            continue
        item = {
            'kind': kind,
            'rank': rank,
            'applied': row['applied'],
            'via': row['via'],
            'company': row['company'],
            'role': row['role'],
            'slug': row['slug'],
            'open': row['open'],
        }
        if kind == 'saved':
            found.append(item)
        else:
            others.append(item)
    others.sort(key=lambda item: (item['applied'], item['rank']), reverse=True)
    alerts = found[:1] + others[:2]
    for item in alerts:
        item.pop('rank', None)
    return alerts


def same_posting(company, role, text, threads, skip_slug=''):
    """Та же вакансия на другой странице: компания совпала и роль или текст почти те же.

    Одной компании мало: вторая роль в Tickmill не должна съесть первую.
    Совпадение только по тексту, без компании, тоже не склеивает поиск и вакансию.
    """
    page_company = company_key(company)
    page_tokens = _tokens(text)
    best = None
    best_rank = 0
    for row in candidates(threads):
        if not row['slug'] or row['slug'] == skip_slug:
            continue
        saved_company = company_key(row['company'])
        company_hit = bool(
            page_company and saved_company and page_company == saved_company
            and not is_aggregator(company) and not is_aggregator(row['company']))
        if not company_hit and page_company and saved_company and not is_aggregator(company) and not is_aggregator(row['company']):
            short, long = sorted((page_company, saved_company), key=len)
            company_hit = len(short) >= 4 and short in long and len(short) / len(long) >= 0.6
        if not company_hit:
            continue
        overlap = _jaccard(page_tokens, _tokens(row['text']))
        rank = 0
        if _roles_match(role, row['role']):
            rank = 80
        elif overlap >= 0.55:
            rank = 70
        if rank > best_rank:
            best, best_rank = row, rank
    if not best:
        return None
    return {'slug': best['slug'], 'company': best['company'], 'role': best['role']}
