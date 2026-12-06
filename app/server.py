#!/usr/bin/env python3
"""Локальный сервер инструмента. Только стандартная библиотека Python.

Запуск: ./run.sh  ->  http://localhost:8765
"""
import base64
import html as html_lib
import json
import os
import re
import sys
import time
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

_CODE_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, _CODE_ROOT)

from core.home import code_root, data_root  # noqa: E402
from core import ai, cvcheck, docxout, extract, letter as letter_mod, pdfout  # noqa: E402
from core import fit as fitmod, i18n, lang as lg  # noqa: E402
from core import highlights as hl, match as matcher, memory, render, skills_out, store, structure as st, tailor, terms as tm, vacancy as vac  # noqa: E402
from core import duplicates as dup  # noqa: E402
from app import scout_mount  # noqa: E402
from auth.config import load_config  # noqa: E402
from auth import http_api as auth_http  # noqa: E402
from auth import store as auth_store  # noqa: E402

ROOT = str(data_root())
CODE_ROOT = str(code_root())
STATIC = os.path.join(CODE_ROOT, 'app', 'static')
PORT = int(os.environ.get('PORT', '8765'))
AUTH_CFG = load_config(PORT)


# ---------------------------------------------------------------- вспомогательное
def paths(slug):
    base = store.thread_dir(slug)
    return {
        'base': base,
        'meta': os.path.join(base, 'meta.json'),
        'cv': os.path.join(base, 'cv.json'),
        'claims': os.path.join(base, 'claims.json'),
        'versions': os.path.join(base, 'versions.json'),
        'vacancy': os.path.join(base, 'vacancy.txt'),
        'letter': os.path.join(base, 'cover-letter.md'),
        'out': os.path.join(base, 'out'),
    }


def empty_claims():
    return {'title': '', 'tagline': '', 'summary_key': '', 'keywords': {}, 'knockouts': {}, 'highlights': {}}


def focus_highlights(text):
    """Механика продукта только из обязанностей и требований, не из рассказа о компании."""
    body = (text or '').split(vac.QUESTIONS_MARK)[0]
    parts = st.classify(body)
    blob = '\n'.join(parts['requirements'] + parts['responsibilities'] + parts['other'])
    return hl.extract(blob)


def merge_claims(claims, incoming):
    incoming = incoming or {}
    for key in ('title', 'tagline', 'summary_key'):
        if key in incoming:
            claims[key] = incoming[key]
    for section in ('keywords', 'knockouts', 'highlights'):
        claims.setdefault(section, {})
        for k, v in (incoming.get(section) or {}).items():
            if v is None:
                claims[section].pop(k, None)
            else:
                claims[section][k] = v
    return claims


def prune_claims(claims, analysis, highlights):
    """Навык, условие или механика, которых в новом тексте нет, из отметок уходят."""
    live_kw = set()
    for bucket in ('must', 'nice', 'context'):
        live_kw.update(analysis.get(bucket) or {})
    live_ko = {k.get('id') for k in analysis.get('knockouts') or [] if k.get('id')}
    live_hl = {h.get('id') for h in highlights or [] if h.get('id')}
    for section, live in (('keywords', live_kw), ('knockouts', live_ko), ('highlights', live_hl)):
        box = claims.setdefault(section, {})
        for key in list(box):
            if key not in live:
                box.pop(key, None)
    return claims


def keep_manual_cv(previous, cv):
    """Ручной текст из формы остаётся поверх пересчёта из профиля."""
    if not previous or not previous.get('_manual'):
        return cv
    for key in ('title', 'tagline', 'summary', 'summary_variants', 'skills',
                'education', 'certifications', 'languages', 'additional'):
        if key in previous:
            cv[key] = previous[key]
    old_jobs = {job.get('company'): job for job in previous.get('experience') or []}
    for job in cv.get('experience') or []:
        prev = old_jobs.get(job.get('company'))
        if not prev:
            continue
        for key in ('title', 'bullets', 'stack'):
            if key in prev:
                job[key] = prev[key]
    cv['_manual'] = True
    cv['_added_bullets'] = []
    return cv


def rebuild_cv(slug):
    """Пересобирает cv.json треда из базового профиля + claims."""
    p = paths(slug)
    claims = store.read_json(p['claims'], empty_claims())
    with open(p['vacancy'], encoding='utf-8') as fh:
        analysis = vac.analyze(fh.read())
    profile = store.load_profile()
    if memory.recall(claims, analysis, profile):
        store.write_json(p['claims'], claims)
    previous = store.read_json(p['cv'], {})
    cv = tailor.apply_claims(profile, claims, analysis)
    queue = cv.pop('_translate_queue', [])
    tailor.write_queue(p['base'], queue)
    cv = keep_manual_cv(previous, cv)
    tailor._dedupe_profile(cv)
    store.write_json(p['cv'], cv)
    return cv, analysis, queue


def _lines(value, limit):
    out = []
    for line in value or []:
        text = str(line).strip().strip(',')
        if text and text not in out:
            out.append(text[:limit])
    return out


def save_cv_text(slug, data):
    """Пишет правки из формы в cv.json, не собирая CV заново из профиля."""
    p = paths(slug)
    cv = store.read_json(p['cv'])
    if not cv:
        return None
    title = str(data.get('title') or '').strip()
    if title:
        cv['title'] = title[:200]
    cv['summary'] = str(data.get('summary') or '').strip()
    groups = {group.get('group'): group for group in cv.get('skills') or []}
    for incoming in data.get('skills') or []:
        group = groups.get(incoming.get('group'))
        if group is None:
            continue
        group['items'] = _lines(incoming.get('items'), 160)
    jobs = cv.get('experience') or []
    for index, incoming in enumerate(data.get('jobs') or []):
        if not incoming or index >= len(jobs):
            continue
        job = jobs[index]
        role = str(incoming.get('title') or '').strip()
        if role:
            job['title'] = role[:160]
        old = job.get('bullets') or []
        fresh = []
        for bullet_index, bullet in enumerate(incoming.get('bullets') or []):
            if not bullet:
                continue
            text = str(bullet.get('text') or '').strip()
            if not text:
                continue
            if bullet_index < len(old):
                base = dict(old[bullet_index])
            else:
                base = {'tags': ['manual'], 'section': bullet.get('section') or 'scope'}
            base['text'] = text
            if bullet.get('section'):
                base['section'] = bullet['section']
            fresh.append(base)
        job['bullets'] = fresh
        job['stack'] = _lines(incoming.get('stack'), 80)
    education = cv.get('education') or []
    for index, incoming in enumerate(data.get('education') or []):
        if not incoming or index >= len(education):
            continue
        for key in ('school', 'degree', 'years'):
            education[index][key] = str(incoming.get(key) or '').strip()[:200]
    if data.get('certifications') is not None:
        cv['certifications'] = _lines(data.get('certifications'), 200)
    if data.get('languages') is not None:
        cv['languages'] = _lines(data.get('languages'), 120)
    cv['_manual'] = True
    store.write_json(p['cv'], cv)
    claims = store.read_json(p['claims'], empty_claims())
    if title:
        claims['title'] = cv['title']
    store.write_json(p['claims'], claims)
    return cv


def sync_auto_letter(slug):
    """Письмо из тех же фактов, что и CV. Ручная правка (letter_auto = false) не затирается."""
    p = paths(slug)
    meta = store.read_json(p['meta'], {})
    existing = ''
    if os.path.exists(p['letter']):
        with open(p['letter'], encoding='utf-8') as fh:
            existing = fh.read()
    if existing.strip() and not meta.get('letter_auto'):
        return existing
    payload = thread_payload(slug)
    with open(p['vacancy'], encoding='utf-8') as fh:
        analysis = vac.analyze(fh.read())
    variant = int(meta.get('letter_variant') or 0)
    text = letter_mod.draft(payload['cv'], payload['meta'], analysis, payload['rows'],
                            claims=payload['claims'], variant=variant)
    if not text.endswith('\n'):
        text += '\n'
    with open(p['letter'], 'w', encoding='utf-8') as fh:
        fh.write(text)
    meta = store.read_json(p['meta'], {})
    meta['letter_auto'] = True
    if 'letter_variant' not in meta:
        meta['letter_variant'] = variant
    store.write_json(p['meta'], meta)
    return text


def thread_payload(slug):
    p = paths(slug)
    meta = store.read_json(p['meta'], {})
    claims = store.read_json(p['claims'], empty_claims())
    with open(p['vacancy'], encoding='utf-8') as fh:
        vacancy_text = fh.read()
    analysis = vac.analyze(vacancy_text)
    cv = store.read_json(p['cv'])
    if cv is None:
        cv, analysis, _ = rebuild_cv(slug)
    letter_text = open(p['letter'], encoding='utf-8').read() if os.path.exists(p['letter']) else ''

    result = matcher.match(render.plain_text(cv), analysis)
    # честно показываем: что-то исключено из Skills, но осталось в тексте опыта
    excluded = set(cv.get('_excluded_ids', []))
    still = [r['label'] for r in result['rows'] if r['id'] in excluded and r['status'] == 'present']
    files = sorted(f for f in os.listdir(p['out'])) if os.path.isdir(p['out']) else []
    profile = store.load_profile()
    return {
        'meta': meta, 'cv': cv, 'claims': claims, 'letter': letter_text,
        'versions': store.read_json(p['versions'], []),
        'knockouts': fitmod.evaluate_all(analysis['knockouts'], cv, profile, apply_profile(profile),
                                          claims, vacancy_text, letter_text),
        'lang': lg.describe(analysis['lang']),
        'coverage': result['coverage'], 'must_coverage': result['must_coverage'],
        'rows': result['rows'], 'missing_must': result['missing_must'], 'renamed': result['renamed'],
        'files': [f for f in files if not f.startswith('.')],
        'themes': render.THEMES,
        'theme': render.theme_id(meta.get('theme')),
        'out_skills': bool(meta.get('out_skills')),
        'jobs': [{'company': j['company'], 'title': j['title'],
                  'period': '%s - %s' % (j['start'], j['end'])} for j in profile['experience']],
        'summary_variants': sorted(profile.get('summary_variants', {}).keys()),
        'suggestions': {'title': tailor.suggest_title(analysis, profile),
                        'tagline': tailor.suggest_tagline(analysis, profile, claims),
                        'summary_key': tailor.suggest_summary_key(analysis, profile)},
        'added_skills': cv.get('_added_skills', []),
        'removed': cv.get('_removed', []),
        'excluded_still_present': still,
        'skill_years': tailor.skill_years(cv, analysis),
        'years_total': cv.get('_years_total'),
        'added_bullets': cv.get('_added_bullets', []),
        'translate_queue': os.path.exists(os.path.join(p['base'], 'translate-queue.md')),
        'ai_available': ai.available(),
        'vacancy': vacancy_text,
        'highlights': focus_highlights(vacancy_text),
        'expectations': analysis.get('expectations') or [],
    }


def baseline():
    cv_dir = os.path.join(ROOT, 'inbox', 'cv')
    reports = []
    if os.path.isdir(cv_dir):
        for name in sorted(os.listdir(cv_dir)):
            if name.startswith('.') or not name.lower().endswith(('.pdf', '.docx')):
                continue
            path = os.path.join(cv_dir, name)
            try:
                views = extract.extract_all(path)
            except Exception as exc:  # noqa: BLE001
                reports.append({'file': name, 'error': str(exc)})
                continue
            per_view = []
            for view in views:
                rep = cvcheck.check(view['text'], view.get('pages'))
                per_view.append({'extractor': view['extractor'], 'parse_score': rep['parse_score'],
                                 'issues': rep['issues'], 'pages': rep['pages'], 'words': rep['words']})
            reports.append({'file': name, 'views': per_view,
                            'worst_score': min(v['parse_score'] for v in per_view)})
    return {'reports': reports}


def check_generated(slug, filename):
    path = os.path.join(paths(slug)['out'], filename)
    if not os.path.exists(path):
        return {'error': 'Файл не найден: ' + filename}
    out = []
    for view in extract.extract_all(path):
        rep = cvcheck.check(view['text'], view.get('pages'))
        out.append({'extractor': view['extractor'], 'parse_score': rep['parse_score'],
                    'issues': rep['issues'], 'pages': rep['pages'], 'words': rep['words']})
    return {'file': filename, 'views': out, 'worst_score': min(v['parse_score'] for v in out)}


# --------------------------------------------------- приём вакансии из расширения
JUNK_COMPANY = re.compile(
    r'\b(careers?|jobs?|hiring|vacanc\w*|apply|job board|поиск работы|вакансии)\b', re.I)


def _clean_company(raw, text=''):
    """Со страницы часто приезжает 'Acme Careers | Jobs' — оставляем имя компании.
    Имя доски (Notion, LinkedIn) компанией не является."""
    name = re.split(r'\s*[|·—–]\s*', (raw or '').strip())[0].strip(' -–—·,')
    name = JUNK_COMPANY.sub('', name).strip(' -–—·,|')
    name = re.sub(r'\s{2,}', ' ', name)
    named = vac.employer_name(text or '', name)
    return (named or name)[:60] or 'Company'


def _clean_role(raw, text):
    role = re.split(r'\s*[|·]\s*', (raw or '').strip())[0]
    role = re.split(r'\s+(?:at|в|@)\s+', role)[0].strip(' -–—·,')
    role = vac.strip_work_mode(role)
    role = re.sub(r'\s{2,}', ' ', role)
    if len(role) < 3 or len(role) > 80:
        role = (vac.guess_title(text) or '').strip()
    return role[:80] or 'Role'


QUESTIONS_MARK = '===== Вопросы формы отклика (application form) ====='


_APPLY_TAIL = re.compile(
    r'/(?:apply|application|apply-now|application-form|applications/new|c/new)$')


_TRACK = re.compile(r'^(utm_|fbclid$|gclid$|mc_)', re.I)


def page_link(url):
    """Адрес страницы как есть, без меток рекламы. Нужен, когда форма отклика живёт на другом сайте."""
    raw = (url or '').strip()
    if not raw:
        return ''
    parts = urllib.parse.urlsplit(raw)
    host = parts.netloc.lower()
    if host.startswith('www.'):
        host = host[4:]
    path = parts.path.rstrip('/') or '/'
    kept = [(key, value) for key, value in urllib.parse.parse_qsl(parts.query, keep_blank_values=False)
            if not _TRACK.match(key)]
    query = urllib.parse.urlencode(kept)
    return host + path + (('?' + query) if query else '')


def _job_key(url):
    """Одна вакансия = один ключ: описание и форма отклика (/apply, /c/new) — один тред."""
    u = (url or '').strip().lower()
    u = re.sub(r'^https?://', '', u)
    u = re.sub(r'^www\.', '', u)
    u = u.split('#')[0].split('?')[0].rstrip('/')
    prev = None
    while prev != u:
        prev = u
        u = _APPLY_TAIL.sub('', u).rstrip('/')
    # United Tech: /en/vacancies/apply-<slug> и /vacancies/<slug> — одна вакансия
    u = re.sub(r'/[a-z]{2}(?=/vacancies/)', '', u)
    u = re.sub(r'/vacancies/apply-', '/vacancies/', u)
    return u


def _same_job(a, b):
    if not a or not b:
        return False
    if a == b:
        return True
    short, long_ = (a, b) if len(a) <= len(b) else (b, a)
    return long_.startswith(short + '/')


def questions_block(questions, fields, url):
    """Вопросы формы отклика — тем же текстом, что и вакансия: их читает тот же разбор.

    Это важнее, чем кажется: по документации Greenhouse, Ashby и Comeet автоотказ
    срабатывает именно по ответам в форме, а не по ключевым словам резюме.
    """
    # ссылку на форму сюда НЕ пишем: починка переносов в normalize() приклеивает
    # к строке с URL следующую, и первый вопрос пропадал. Ссылка живёт в meta.form_url
    lines = [QUESTIONS_MARK, '']
    for q in questions:
        label = _question_label(q.get('label') or '')
        if not label:
            continue
        opts = [o for o in (q.get('options') or []) if o]
        tail = ' [%s]' % ' / '.join(opts[:6]) if opts else ''
        lines.append(('* ' if q.get('required') else '- ') + label + tail)
    shown = [clean for clean in (_question_label(field) for field in (fields or [])[:20]) if clean]
    if shown:
        lines.append('')
        lines.append('Поля формы (заполняются вручную): ' + ', '.join(shown))
    return '\n'.join(lines).strip()


def _question_label(label):
    """Звёздочка и «(required)» — это пометка обязательности, не часть вопроса."""
    label = (label or '').replace('\n', ' ')
    label = re.sub(r'\s*\(required\)\s*', ' ', label, flags=re.I)
    label = re.sub(r'\s*\*+\s*$', '', label)
    return re.sub(r'\s+', ' ', label).strip(' -:')


def _question_count(block):
    return sum(1 for line in (block or '').splitlines() if line.startswith('* ') or line.startswith('- '))


def remember_form(slug, questions, fields, url):
    """Вопросы с открытой анкеты пишет в вакансию, чтобы они были на странице условий.

    Оценка их и так видит. Страница инструмента читает только сохранённый файл,
    поэтому без этой записи First / Salary / Location в условиях не появляются.
    Более короткий повторный съём уже записанный список не затирает.
    """
    if not slug or not questions:
        return False
    p = paths(slug)
    with open(p['vacancy'], encoding='utf-8') as fh:
        current = fh.read()
    body, old = split_vacancy(current)
    fresh = questions_block(questions, fields, url)
    if not fresh or fresh == old or _question_count(fresh) < _question_count(old):
        return False
    with open(p['vacancy'], 'w', encoding='utf-8') as fh:
        fh.write((body + '\n\n' + fresh).strip() + '\n')
    saved = store.read_json(p['meta'], {})
    saved['form_fields'] = (fields or saved.get('form_fields') or [])[:20]
    if url:
        saved['form_url'] = url
    store.write_json(p['meta'], saved)
    return True


def seed_standing_answers(slug):
    """Имя, город и available from пишет в ответы анкеты, если их ещё не трогали.

    Зарплату не трогает: сумма задаётся отдельно на каждой вакансии.
    Уже сохранённый ответ, даже пустой, не затирает.
    """
    if not slug:
        return False
    p = paths(slug)
    if not os.path.isfile(p['vacancy']) or not os.path.isfile(p['claims']):
        return False
    with open(p['vacancy'], encoding='utf-8') as fh:
        analysis = vac.analyze(fh.read())
    claims = store.read_json(p['claims'], empty_claims())
    knock = claims.setdefault('knockouts', {})
    apply = apply_profile()
    changed = False
    for ko in analysis['knockouts']:
        if ko['code'] != 'form_q' or ko['id'] in knock:
            continue
        if re.search(r'salary|compensation|зарплат', ko.get('line') or '', re.I):
            continue
        value = fitmod.standing_answer(ko.get('line') or '', apply)
        if not value:
            continue
        knock[ko['id']] = {'label': ko['label'], 'answer': value}
        changed = True
    if changed:
        store.write_json(p['claims'], claims)
    return changed


def split_vacancy(text):
    at = text.find(QUESTIONS_MARK)
    if at < 0:
        return text.rstrip(), ''
    return text[:at].rstrip(), text[at:].strip()


def _stored_keys(meta):
    keys = []
    for item in (meta.get('source_key'), _job_key(meta.get('source_url', '')),
                 _job_key(meta.get('form_url', ''))):
        if item and item not in keys:
            keys.append(item)
    for item in meta.get('source_keys') or []:
        if item and item not in keys:
            keys.append(item)
    return keys


def find_thread_by_key(key):
    if not key:
        return None
    for meta in store.list_threads():
        if any(_same_job(stored, key) for stored in _stored_keys(meta)):
            return meta
    return None


def find_thread_by_link(url):
    want = page_link(url)
    if not want:
        return None
    for meta in store.list_threads():
        if want in (meta.get('linked_urls') or []):
            return meta
    return None


def find_thread_for(url, canon=''):
    found = find_thread_by_link(url) or (find_thread_by_link(canon) if canon else None)
    if found:
        return found
    found = find_thread_by_key(_job_key(url))
    if found:
        return found
    return find_thread_by_key(_job_key(canon)) if canon else None


def capture(data):
    """POST из расширения: весь текст страницы -> новый тред. Возвращает (код, тело)."""
    text = (data.get('text') or '').strip()
    questions = [q for q in (data.get('questions') or []) if not vac.form_chrome(q.get('label'))]
    fields = data.get('fields') or []
    url = (data.get('url') or '').strip()
    key = _job_key(url) or _job_key(data.get('canon'))
    if len(text) < 200 and not questions:
        return 400, {'error': i18n.t('err.short_text', i18n.ui_lang(data.get('ui')), chars=len(text))}

    company = _clean_company(data.get('company'), text)
    role = _clean_role(data.get('role'), text)

    found = find_thread_for(url, data.get('canon'))
    if not found:
        hit = dup.same_posting(company, role, text, store.list_threads())
        if hit:
            found = next((meta for meta in store.list_threads() if meta['slug'] == hit['slug']), None)
    if not found:
        # тред мог быть заведён руками, без ссылки — тогда узнаём его по компании и роли,
        # иначе рядом появится второй тред про ту же вакансию
        want = store.slugify('%s-%s' % (company, role))
        for meta in store.list_threads():
            if meta['slug'] == want and not meta.get('source_key'):
                found = meta
                break
    if found:
        return _merge_into(found, text, questions, fields, url, key, company)
    body = text
    if questions:
        body = (text + '\n\n' + questions_block(questions, fields, url)).strip()
    slug = store.create_thread(company, role, body)

    p = paths(slug)
    meta = store.read_json(p['meta'], {})
    meta.update({'source_url': url, 'source_key': key,
                 'source_site': (data.get('site') or '')[:80],
                 'location': (data.get('location') or '')[:120],
                 'captured': time.strftime('%Y-%m-%d %H:%M'),
                 'capture_method': data.get('method', ''),
                 'form_fields': fields[:20], 'form_url': url if questions else ''})
    store.write_json(p['meta'], meta)

    rebuild_cv(slug)
    payload = thread_payload(slug)
    store.add_version(slug, {'coverage': payload['coverage'],
                             'must_coverage': payload['must_coverage'],
                             'note': 'Снято со страницы расширением'})
    return 200, _capture_result(slug, company, role, payload, len(body), questions, 'created')


def _remember_page(slug, url, key, fields, questions):
    """Вторая страница той же вакансии остаётся тем же тредом: оба адреса ищутся."""
    p = paths(slug)
    saved = store.read_json(p['meta'], {})
    keys = []
    for item in (saved.get('source_key'), key, _job_key(url), _job_key(saved.get('source_url', ''))):
        if item and item not in keys:
            keys.append(item)
    for item in saved.get('source_keys') or []:
        if item and item not in keys:
            keys.append(item)
    saved['source_keys'] = keys[:8]
    if not saved.get('source_key'):
        saved['source_key'] = key
    if fields:
        saved['form_fields'] = fields[:20]
    if questions and url:
        saved['form_url'] = url
    store.write_json(p['meta'], saved)
    return saved


def _merge_into(meta, text, questions, fields, url, key, incoming_company=''):
    """Вторая вкладка той же вакансии (обычно форма отклика) — в тот же тред."""
    slug = meta['slug']
    p = paths(slug)
    with open(p['vacancy'], encoding='utf-8') as fh:
        current = fh.read()
    body, old_questions = split_vacancy(current)

    changed = []
    if len(text) > len(body) + 200:
        body = text
        changed.append('описание')
    if questions:
        fresh = questions_block(questions, fields, url)
        if fresh != old_questions:
            old_questions = fresh
            changed.append('вопросы формы')

    saved = _remember_page(slug, url, key, fields, questions)
    if incoming_company and saved.get('company', '').lower() == incoming_company.lower():
        saved['company'] = incoming_company
    if not saved.get('source_url'):
        saved['source_url'] = url
    store.write_json(p['meta'], saved)

    if not changed:
        payload = thread_payload(slug)
        return 200, _capture_result(slug, saved.get('company', ''), saved.get('role', ''),
                                    payload, len(current), questions, 'duplicate')

    with open(p['vacancy'], 'w', encoding='utf-8') as fh:
        fh.write((body + ('\n\n' + old_questions if old_questions else '')).strip() + '\n')

    rebuild_cv(slug)
    payload = thread_payload(slug)
    store.add_version(slug, {'coverage': payload['coverage'],
                             'must_coverage': payload['must_coverage'],
                             'note': 'Добавлено со страницы: ' + ' и '.join(changed)})
    result = _capture_result(slug, saved.get('company', ''), saved.get('role', ''),
                             payload, 0, questions, 'merged')
    result['added'] = changed
    return 200, result


def _capture_result(slug, company, role, payload, chars, questions, state):
    return {'slug': slug, 'company': company, 'role': role,
            'coverage': payload['coverage'], 'must_coverage': payload['must_coverage'],
            'knockouts': len(payload['knockouts']),
            'missing_must': len(payload['missing_must']),
            'questions': len(questions), 'chars': chars, 'state': state,
            'duplicate': state == 'duplicate',
            'open': _open_url(slug)}


def _cv_list(found=None):
    """Базовое CV всегда первым, дальше версии CV под ЭТУ вакансию по порядку; последняя —
    текущий cv.json треда («latest»). Старые версии — только если есть снимок. Чужих нет."""
    out = [{'id': 'base', 'kind': 'base'}]
    if found:
        slug = found['slug']
        versions = store.read_json(paths(slug)['versions'], [])
        snap_dir = os.path.join(os.path.dirname(paths(slug)['cv']), 'cv-versions')
        for v in versions[:-1]:
            if os.path.exists(os.path.join(snap_dir, 'v%d.json' % v['version'])):
                out.append({'id': '%s@%d' % (slug, v['version']), 'kind': 'version',
                            'version': v['version'], 'date': v.get('date', '')})
        last = versions[-1] if versions else {}
        out.append({'id': slug, 'kind': 'version', 'latest': True,
                    'version': last.get('version', 1), 'date': last.get('date', '')})
    return out


def _load_cv(cv_id, profile):
    if cv_id == 'base':
        return profile
    slug, _, ver = cv_id.partition('@')
    if ver:
        path = os.path.join(os.path.dirname(paths(slug)['cv']), 'cv-versions', 'v%s.json' % ver)
        return store.read_json(path, None) or profile
    return store.read_json(paths(slug)['cv'], None) or profile


def score(data):
    """Оценка без сохранения: показать совпадение прямо на странице вакансии."""
    text = (data.get('text') or '').strip()
    questions = [q for q in (data.get('questions') or []) if not vac.form_chrome(q.get('label'))]
    url = (data.get('url') or '').strip()
    found = find_thread_for(url, data.get('canon'))
    if found:
        remember_form(found['slug'], questions, data.get('fields') or [], url)
        seed_standing_answers(found['slug'])
    block = questions_block(questions, data.get('fields') or [], url) if questions else ''
    part = (data.get('part') or '').strip()

    # На вкладке отклика описания вакансии нет — одни вопросы анкеты. Считать по ним
    # «совпадение» нельзя: требований почти нет, и процент вылезает под 100 на пустом
    # месте. Поэтому описание берём из уже сохранённого треда, а если его нет —
    # честно говорим, что оценка тут не считается.
    from_stored = False
    body = text
    if found:
        with open(paths(found['slug'])['vacancy'], encoding='utf-8') as fh:
            stored, stored_questions = split_vacancy(fh.read())
        # вопросы анкеты, снятые раньше со страницы отклика, учитываем и на странице описания
        if not block and stored_questions:
            block = stored_questions
        # сохранённое описание берём, если на странице его нет или оно заметно короче:
        # это та же вакансия (тот же ключ), а страница могла отдать только часть блоков
        if part == 'application' or len(text) < 200 or len(stored) > len(text) * 1.3 or find_thread_by_link(url):
            body = stored
            from_stored = True
    full = (body + ('\n\n' + block if block else '')).strip()

    if len(body) < 200:
        return 200, {'no_description': True, 'questions': len(questions),
                     'knockouts': [{'label': k['label'], 'value': k['value'],
                                    'line': (k['line'] or '')[:140]}
                                   for k in vac.analyze(full)['knockouts']][:8],
                     'existing': found['slug'] if found else '',
                     'open': _open_url(found['slug']) if found else '',
                     'cv': 'base', 'cvs': _cv_list(found)}

    analysis = vac.analyze(full)
    profile = store.load_profile()
    # сравнивать можно только с базовым CV и с CV, подогнанным под ЭТУ вакансию
    cvs = _cv_list(found)
    cv_id = data.get('cv') or cvs[-1]['id']
    if cv_id not in [c['id'] for c in cvs]:
        cv_id = cvs[-1]['id']
    claims, letter = {}, ''
    if found:
        claims = store.read_json(paths(found['slug'])['claims'], empty_claims())
        if os.path.exists(paths(found['slug'])['letter']):
            with open(paths(found['slug'])['letter'], encoding='utf-8') as fh:
                letter = fh.read()
    ui = i18n.ui_lang(data.get('ui'))
    apply = apply_profile(profile)
    # роль не из твоего семейства (разработчик, дизайнер…) — самое сильное условие из всех
    role = fitmod.role_check(data.get('role') or analysis['title'], profile, ui)

    def rate(cv):
        res = matcher.match(render.plain_text(cv), analysis)
        chk = fitmod.evaluate_all(analysis['knockouts'], cv, profile, apply, claims, full, letter, ui)
        if role:
            chk.insert(0, role)
        return res, chk, fitmod.final_score(res['coverage'], chk)

    # каждое CV из списка считаем сразу: в выпадающем списке видно, какое сильнее
    picked = None
    for c in cvs:
        res, chk, fin = rate(_load_cv(c['id'], profile))
        c.update({'score': fin[0], 'coverage': res['coverage']})
        if c['id'] == cv_id:
            picked = (res, chk, fin)
    result, checked, (score_value, capped, fails, opened) = picked

    requirements = len(analysis['must']) + len(analysis['nice']) + len(analysis['context'])
    return 200, {
        # итог: совпадение навыков, ограниченное условиями (см. fit.final_score)
        'score': score_value, 'capped': capped, 'fails': fails, 'open_items': opened,
        'potential': result['coverage'],
        'coverage': result['coverage'], 'must_coverage': result['must_coverage'],
        'requirements': requirements, 'must_count': len(analysis['must']),
        'lang': lg.describe(analysis['lang'], ui), 'lang_code': analysis['lang']['primary'],
        # оценки нет, только если в тексте почти нет навыков вообще. Требования не выделены
        # явно — они выводятся из описания (inferred), а не дают «мало данных»
        'weak': requirements < 3 or not analysis['must'],
        'inferred': analysis.get('inferred', False),
        'from_stored': from_stored,
        'missing_must': [r['label'] for r in result['missing_must']][:10],
        'renamed': [r['label'] for r in result['renamed']][:6],
        'knockouts': [{'label': k['label'] if k['code'] == 'role' else i18n.label(k['code'], ui),
                       'value': i18n.localize_value(k['value'], ui), 'line': (k['line'] or '')[:140],
                       'code': k['code'], 'fit': k['fit']} for k in checked][:12],
        'cv': cv_id, 'cvs': cvs, 'cv_file': pdfout.export_name(
            _load_cv(cv_id, profile), store.read_json(paths(found['slug'])['meta'], {}) if found else {}, 'pdf'),
        'questions': len(questions),
        'existing': found['slug'] if found else '',
        'open': _open_url(found['slug']) if found else '',
    }


def _open_url(slug):
    return 'http://localhost:%d/app/#%s' % (PORT, slug)


def _cv_for_preview(q):
    """CV, которое плагин показывает в превью: выбранная версия, шаблон Centered."""
    cv_id = (q.get('cv') or '').strip()
    slug = (q.get('slug') or '').strip()
    profile = store.load_profile()
    if cv_id == 'base':
        return profile, {}, '', pdfout.export_name(profile, {}, 'pdf'), ''
    if '@' in cv_id and not slug:
        slug = cv_id.split('@', 1)[0]
    if not slug:
        slug = cv_id
    if not slug:
        return None, {}, '', '', ''
    meta = store.read_json(paths(slug)['meta'], {})
    cv = _load_cv(cv_id or slug, profile)
    ver = cv_id.partition('@')[2]
    return cv, meta, slug, pdfout.export_name(cv, meta, 'pdf'), ver


def cv_preview_html(q):
    cv, meta, slug, name, ver = _cv_for_preview(q)
    if not cv:
        return ''
    theme = render.theme_id((meta or {}).get('theme') or 'editorial')
    if meta is None or 'out_skills' not in meta:
        out_skills = True
    else:
        out_skills = bool(meta.get('out_skills'))
    src = '/cv.html?theme=%s&out_skills=%s&slug=%s&cv=%s' % (
        urllib.parse.quote(theme),
        '1' if out_skills else '0',
        urllib.parse.quote(slug),
        urllib.parse.quote(q.get('cv') or slug or 'base'),
    )
    ver_bit = (' · v' + ver) if ver else ''
    label = '%s · %s%s' % (
        html_lib.escape(name),
        html_lib.escape(render.THEMES.get(theme, {}).get('name') or theme),
        ' · OutSkills' if out_skills else '',
    )
    return '''<!doctype html>
<html lang="en"><head><meta charset="utf-8"><title>%s</title>
<style>
  html, body { margin: 0; height: 100%%; background: #11141a; color: #e6e9ef;
    font: 14px/1.4 -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif; }
  header { display: flex; align-items: baseline; gap: 12px; padding: 10px 16px;
    background: #161a21; border-bottom: 1px solid #2b313c; }
  header b { font-size: 15px; font-weight: 600; }
  header span { color: #c5cad6; font-size: 13px; }
  iframe { display: block; width: 100%%; height: calc(100vh - 46px); border: 0; background: #fff; }
</style></head>
<body>
<header><b>%s</b><span>CV preview%s · same file as auto-apply</span></header>
<iframe src="%s"></iframe>
</body></html>''' % (html_lib.escape(name), label, html_lib.escape(ver_bit), html_lib.escape(src))


def lookup(q):
    """Есть ли эта вакансия уже в системе — до любой оценки, чтобы не плодить дубли."""
    url = (q.get('url') or '').strip()
    found = find_thread_for(url, q.get('canon'))
    by = 'url'
    company = _clean_company(q.get('company'), q.get('text') or '') if q.get('company') else ''
    role = (q.get('role') or '').strip()
    cleaned = _clean_role(role, role) if role else ''
    if cleaned == 'Role':
        cleaned = ''
    if not found:
        hit = dup.same_posting(company, role, q.get('text') or '', store.list_threads())
        if hit:
            found = next((meta for meta in store.list_threads() if meta['slug'] == hit['slug']), None)
            by = 'same'
    if not found and company and cleaned:
        hits = [meta for meta in store.list_threads()
                if (meta.get('company') or '').strip().lower() == company.lower()
                and _clean_role(meta.get('role') or '', '') == cleaned]
        if len(hits) == 1:
            found, by = hits[0], 'company_role'
    if not found and company and role:
        want = store.slugify('%s-%s' % (company, _clean_role(role, role)))
        for meta in store.list_threads():
            if re.sub(r'-\d+$', '', meta['slug']) == want and not meta.get('source_key'):
                found, by = meta, 'company_role'
                break
    similar = []
    if not found and company:
        for meta in store.list_threads():
            if (meta.get('company') or '').strip().lower() == company.lower():
                similar.append({'slug': meta['slug'], 'company': meta.get('company', ''),
                                'role': meta.get('role', ''), 'open': _open_url(meta['slug'])})
    alerts = dup.find_alerts(
        company or ((found or {}).get('company') or ''),
        role or ((found or {}).get('role') or ''),
        q.get('text') or '',
        (found or {}).get('slug') or '',
        store.list_threads())
    if not found:
        return {'found': False, 'similar': similar[:3], 'alerts': alerts}
    return {'found': True, 'by': by, 'slug': found['slug'],
            'company': found.get('company', ''), 'role': found.get('role', ''),
            'coverage': found.get('last_coverage'), 'versions': found.get('versions'),
            'open': _open_url(found['slug']), 'similar': [], 'alerts': alerts,
            'applied': bool(found.get('applied'))}


def base_cv_ready(profile=None):
    profile = profile if profile is not None else store.load_profile()
    name = (profile.get('name') or '').strip()
    summary = (profile.get('summary') or '').strip()
    jobs = profile.get('experience') or []
    return bool(name and (jobs or summary))


def home():
    threads = store.list_threads()
    profile = store.load_profile()
    return {
        'count': len(threads),
        'base_cv_ready': base_cv_ready(profile),
        'threads': [{'slug': m['slug'], 'company': m.get('company', ''), 'role': m.get('role', ''),
                     'coverage': m.get('last_coverage'), 'open': _open_url(m['slug'])}
                    for m in threads[:5]],
    }


def base_cv_payload():
    profile = store.load_profile()
    jobs = [{'company': j['company'], 'title': j.get('title', ''),
             'period': '%s – %s' % (j.get('start', ''), j.get('end', ''))}
            for j in (profile.get('experience') or [])]
    return {
        'name': profile.get('name', ''),
        'title': profile.get('title', ''),
        'summary': profile.get('summary', ''),
        'themes': render.THEMES,
        'theme': render.theme_id(profile.get('cv_theme')),
        'out_skills': bool(profile.get('out_skills')),
        'jobs': jobs,
        'skill_companies': profile.get('skill_companies') or {},
        'skill_map': skills_out.build_groups(profile),
        'ready': base_cv_ready(profile),
    }


def save_base_cv(data):
    profile = store.load_profile()
    if 'theme' in data:
        profile['cv_theme'] = render.theme_id(data.get('theme'))
    if 'out_skills' in data:
        profile['out_skills'] = bool(data.get('out_skills'))
    if 'title' in data:
        profile['title'] = str(data.get('title') or '').strip()[:200]
    if 'summary' in data:
        profile['summary'] = str(data.get('summary') or '').strip()
    if 'skill_companies' in data:
        clean = {}
        for label, companies in (data.get('skill_companies') or {}).items():
            name = str(label or '').strip()
            if not name:
                continue
            clean[name] = [str(c).strip() for c in (companies or []) if str(c).strip()]
        merged = dict(profile.get('skill_companies') or {})
        merged.update(clean)
        profile['skill_companies'] = merged
    if data.get('seed'):
        skills_out.seed_companies(profile)
    store.write_json(store.PROFILE, profile)
    return base_cv_payload()


def vacancy_choices():
    threads = store.list_threads()
    rows = [{'slug': meta['slug'], 'company': meta.get('company', ''), 'role': meta.get('role', ''),
             'created': meta.get('created', '')}
            for meta in threads]
    return {'threads': rows}


def link_page(data):
    slug = (data.get('slug') or '').strip()
    key = page_link(data.get('url') or '')
    if not slug or not key:
        return 400, {'error': 'need slug and url'}
    meta_path = paths(slug)['meta']
    if not os.path.isfile(meta_path):
        return 404, {'error': 'not found'}
    meta = store.read_json(meta_path, {})
    links = [item for item in (meta.get('linked_urls') or []) if item]
    if key not in links:
        links.append(key)
    meta['linked_urls'] = links[:12]
    if data.get('has_form') and data.get('url'):
        meta['form_url'] = str(data.get('url')).split('#')[0][:300]
    store.write_json(meta_path, meta)
    return 200, {'ok': True, 'slug': slug, 'company': meta.get('company', ''),
                 'role': meta.get('role', ''), 'open': _open_url(slug), 'linked': key}


APPLY_KEYS = ('first_name', 'last_name', 'email', 'phone', 'city', 'country', 'address',
              'linkedin', 'website', 'headline', 'salary_amount', 'salary_currency',
              'salary_period', 'salary_type', 'notice_period', 'available_from', 'english_level')


def apply_profile(profile=None):
    """Данные для автозаполнения форм. В CV не попадают — только в анкету отклика."""
    profile = profile or store.load_profile()
    saved = dict(profile.get('apply') or {})
    name = (profile.get('name') or '').split()
    place = [x.strip() for x in (profile.get('location') or '').split(',') if x.strip()]
    defaults = {
        'first_name': name[0] if name else '', 'last_name': ' '.join(name[1:]),
        'email': profile.get('email', ''), 'phone': profile.get('phone', ''),
        'city': place[0] if place else '', 'country': place[-1] if len(place) > 1 else '',
        'address': '', 'linkedin': profile.get('linkedin', ''), 'website': '',
        'headline': profile.get('title', ''), 'salary_amount': '', 'salary_currency': 'EUR',
        'salary_period': 'month', 'salary_type': 'gross', 'notice_period': '',
        'available_from': 'Today', 'english_level': '',
    }
    return {k: (saved.get(k) if saved.get(k) not in (None, '') else defaults[k]) for k in APPLY_KEYS}


CURRENCY = [('EUR', r'\b(eur|euros?)\b|€'), ('USD', r'\b(usd|dollars?)\b|\$'), ('PLN', r'\b(pln|zł|zloty)\b'),
            ('GBP', r'\b(gbp|pounds?)\b|£'), ('CHF', r'\bchf\b'), ('NOK', r'\bnok\b'), ('CAD', r'\bcad\b')]


def _salary_answer(apply, label, ui='ru'):
    """Зарплата под формулировку вопроса. Валюту не пересчитываем — только предупреждаем."""
    amount = re.sub(r'[^\d.]', '', str(apply.get('salary_amount') or ''))
    if not amount:
        return '', ''
    low = label.lower()
    value = float(amount)
    period = apply.get('salary_period') or 'month'
    asks_month = bool(re.search(r'per month|monthly|/ ?month|в месяц', low))
    asks_year = bool(re.search(r'per year|annual|yearly|/ ?year|в год', low))
    if asks_month and period == 'year':
        value, period = value / 12, 'month'
    elif asks_year and period == 'month':
        value, period = value * 12, 'year'
    shown = str(int(round(value)))
    warn = []
    asked_cur = next((code for code, pat in CURRENCY if re.search(pat, low)), '')
    mine = (apply.get('salary_currency') or 'EUR').upper()
    if asked_cur and asked_cur != mine:
        warn.append(i18n.t('auto.warn_cur', ui, asked=asked_cur, mine=mine))
    kind = apply.get('salary_type') or 'gross'
    if re.search(r'\bgross\b', low) and kind == 'net':
        warn.append(i18n.t('auto.warn_gross', ui))
    if re.search(r'\bnet\b', low) and kind == 'gross':
        warn.append(i18n.t('auto.warn_net', ui))
    if asked_cur or asks_month or asks_year:
        return shown, '; '.join(warn)
    return '%s %s %s per %s' % (shown, mine, kind, period), '; '.join(warn)


def _build_cv_file(slug, cv, meta, theme=None):
    """PDF с именем «Имя_Фамилия_Роль». DOCX — только если PDF собрать не удалось.

    Тема и OutSkills берутся из meta треда (то, что выбрано в инструменте).
    """
    out = paths(slug)['out']
    os.makedirs(out, exist_ok=True)
    theme = theme or (meta or {}).get('theme') or 'editorial'
    if meta is None:
        out_skills = True
    elif 'out_skills' in meta:
        out_skills = bool(meta.get('out_skills'))
    else:
        out_skills = True
    name = pdfout.export_name(cv, meta, 'pdf')
    target = os.path.join(out, name)
    try:
        pdfout.write_pdf(render.build_html(cv, theme, out_skills=out_skills), target)
        if not pdfout.within_limit(target):
            raise RuntimeError('PDF больше 10 МБ')
        kind, mime = 'pdf', 'application/pdf'
    except Exception:
        name = pdfout.export_name(cv, meta, 'docx')
        target = docxout.build_cv_docx(cv, os.path.join(out, name), out_skills=out_skills)
        kind = 'docx'
        mime = 'application/vnd.openxmlformats-officedocument.wordprocessingml.document'
    return name, target, kind, mime


def _pack_file(name, target, kind, mime):
    with open(target, 'rb') as fh:
        blob = fh.read()
    return {'filename': name, 'mime': mime, 'kind': kind,
            'b64': base64.b64encode(blob).decode('ascii'), 'bytes': len(blob)}


def _cv_file(slug, cv, meta, apply):
    """CV для автозаполнения: PDF до 10 МБ из theme+out_skills треда (как в превью)."""
    theme = (meta or {}).get('theme') or 'editorial'
    name, target, kind, mime = _build_cv_file(slug, cv, meta, theme=theme)
    return _pack_file(name, target, kind, mime)


def _letter_file(slug, cv, meta, letter_text):
    """PDF/DOCX письма для Cover letter — тот же шаблон, что /letter.html и letter-preview."""
    text = (letter_text or '').strip()
    if not text:
        return None
    out = paths(slug)['out']
    os.makedirs(out, exist_ok=True)
    name = pdfout.letter_name(cv, meta, 'pdf')
    target = os.path.join(out, name)
    html = render.build_cover_letter_html(
        cv, text, meta.get('company', ''), meta.get('role', ''))
    try:
        pdfout.write_pdf(html, target)
        if not pdfout.within_limit(target):
            raise RuntimeError('PDF больше 10 МБ')
        return _pack_file(name, target, 'pdf', 'application/pdf')
    except Exception:
        name = pdfout.letter_name(cv, meta, 'docx')
        target = docxout.build_letter_docx(cv, text, os.path.join(out, name),
                                            meta.get('company', ''), meta.get('role', ''))
        mime = 'application/vnd.openxmlformats-officedocument.wordprocessingml.document'
        return _pack_file(name, target, 'docx', mime)


def letter_preview_html(q):
    slug = (q.get('slug') or '').strip()
    if not slug or not os.path.isdir(paths(slug)['base']):
        return ''
    data = thread_payload(slug)
    meta = data.get('meta') or {}
    name = '%s · %s' % (meta.get('company') or slug, meta.get('role') or 'Cover letter')
    src = '/letter.html?slug=%s' % urllib.parse.quote(slug)
    pdf = '/letter.pdf?slug=%s' % urllib.parse.quote(slug)
    return '''<!doctype html>
<html lang="en"><head><meta charset="utf-8"><title>%s</title>
<style>
  html, body { margin: 0; height: 100%%; background: #11141a; color: #e6e9ef;
    font: 14px/1.4 -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif; }
  header { display: flex; align-items: baseline; gap: 12px; flex-wrap: wrap; padding: 10px 16px;
    background: #161a21; border-bottom: 1px solid #2b313c; }
  header b { font-size: 15px; font-weight: 600; }
  header span { color: #c5cad6; font-size: 13px; }
  header a { color: #93c5fd; font-size: 13px; margin-left: auto; }
  iframe { display: block; width: 100%%; height: calc(100vh - 46px); border: 0; background: #fff; }
</style></head>
<body>
<header><b>%s</b><span>Cover letter · same file as Auto apply</span>
<a href="%s">Download PDF</a></header>
<iframe src="%s"></iframe>
</body></html>''' % (
        html_lib.escape(name),
        html_lib.escape(name),
        html_lib.escape(pdf),
        html_lib.escape(src),
    )


def autofill(q):
    """Всё, что плагин подставит в форму отклика. Форму отправляет сам человек."""
    ui = i18n.ui_lang(q.get('ui'))
    slug = q.get('slug') or ''
    if not slug and q.get('url'):
        found = find_thread_for(q.get('url'), q.get('canon'))
        slug = found['slug'] if found else ''
    if not slug or not os.path.isdir(paths(slug)['base']):
        return 404, {'error': i18n.t('err.not_saved', ui)}

    p = paths(slug)
    meta = store.read_json(p['meta'], {})
    cv = store.read_json(p['cv']) or store.load_profile()
    claims = store.read_json(p['claims'], empty_claims())
    with open(p['vacancy'], encoding='utf-8') as fh:
        analysis = vac.analyze(fh.read())
    apply = apply_profile()
    letter_text = ''
    if os.path.exists(p['letter']):
        with open(p['letter'], encoding='utf-8') as fh:
            letter_text = fh.read().strip()
    if not letter_text:
        letter_text = (sync_auto_letter(slug) or '').strip()
        meta = store.read_json(p['meta'], meta)
    letter_field = render._letter_body_text(cv, letter_text) if letter_text else ''

    answers, unanswered = [], []
    for ko in analysis['knockouts']:
        if ko['code'] != 'form_q':
            continue
        label = ko['line']
        boolean = bool(re.search(r'\b(yes|no|да|нет)\b', ko['value'], re.I))
        claim = (claims.get('knockouts') or {}).get(ko['id']) or {}
        if re.search(r'cover letter|сопроводительн', label, re.I):
            if letter_field:
                answers.append({'question': label, 'kind': 'text', 'value': letter_field,
                                'source': i18n.t('auto.src_letter', ui)})
            elif ko.get('required'):
                unanswered.append({'question': label, 'why': i18n.t('auto.no_letter', ui)})
            continue
        if boolean:
            status = claim.get('status')
            if status not in ('ok', 'no'):
                hint = fitmod.evaluate(ko, cv, store.load_profile(), apply, claims, ui=ui).get('suggest')
                if hint:
                    answers.append({'question': label, 'kind': 'boolean', 'value': hint,
                                    'source': i18n.t('auto.src_country', ui)})
                    continue
            if status in ('ok', 'no'):
                answers.append({'question': label, 'kind': 'boolean',
                                'value': 'yes' if status == 'ok' else 'no', 'source': i18n.t('auto.src_answer', ui)})
            elif ko.get('required'):
                unanswered.append({'question': label,
                                   'why': i18n.t('auto.partial', ui) if status == 'partial'
                                   else i18n.t('auto.no_yesno', ui)})
            continue
        if fitmod.name_field(label):
            continue
        value = (claim.get('english') or '').strip()
        if not value and claim.get('answer'):
            value = tailor.to_english(claim['answer'])
        source, warn = i18n.t('auto.src_answer', ui), ''
        if not value and re.search(r'salary|compensation|pay expectation|зарплат', label, re.I):
            value, warn = _salary_answer(apply, label, ui)
            source = i18n.t('auto.src_salary', ui)
        if not value and re.search(r'notice', label, re.I):
            value, source = (apply.get('notice_period') or '').strip(), i18n.t('auto.src_notice', ui)
        if not value:
            stood = fitmod.standing_answer(label, apply)
            if stood:
                value = stood
                source = i18n.t('auto.src_available' if re.search(r'available|start date', label, re.I)
                                else 'auto.src_place', ui)
        if value:
            answers.append({'question': label, 'kind': 'text', 'value': value, 'source': source, 'warn': warn})
        elif ko.get('required'):
            why = i18n.t('auto.no_translation' if claim.get('answer') else 'auto.no_answer', ui)
            unanswered.append({'question': label, 'why': why})

    fields = dict(apply)
    fields['full_name'] = ('%s %s' % (apply['first_name'], apply['last_name'])).strip()
    fields['location'] = fitmod.standing_answer('Location', apply)
    fields['summary'] = (cv.get('summary') or '').strip()
    low, _high, _src = fitmod.my_english(store.load_profile(), apply)
    if low and not fields.get('english_level'):
        fields['english_level'] = low
    profile = store.load_profile()
    experience = [{
        'title': item.get('title', ''), 'company': item.get('company', ''),
        'start': item.get('start', ''), 'end': item.get('end', ''),
        'location': item.get('location', ''),
    } for item in (profile.get('experience') or [])[:1]]
    education = [{
        'school': item.get('school', ''), 'degree': item.get('degree', ''),
        'years': item.get('years', ''),
    } for item in (profile.get('education') or [])[:1]]
    missing = [k for k in ('first_name', 'last_name', 'email') if not fields.get(k)]
    picks = []
    company_low = (meta.get('company') or '').lower()
    if 'jit' in company_low or slug.startswith('jit-team'):
        import datetime as _dt
        today = _dt.date.today()
        monday = today + _dt.timedelta(days=(7 - today.weekday()) % 7 or 7)
        fields['salary_from'] = '16000'
        fields['salary_to'] = '25000'
        fields['salary_currency'] = 'PLN'
        fields['salary_period'] = 'month'
        fields['salary_type'] = 'gross'
        fields['city'] = 'Warszawa'
        fields['available_from'] = monday.strftime('%Y/%m/%d')
        fields['notice_period'] = 'without notice period'
        banking = (
            'Yes. I have hands-on experience testing large production systems that included '
            'payment pages, checkout flows and payment mechanisms end to end — covering '
            'functional, regression and integration checks around those payment paths.'
        )
        office = 'Yes — Warsaw.'
        for label, value, kind in (
            ('Preferred form of cooperation', 'B2B', 'choice'),
            ('Your specialization', 'Manual Tester', 'choice'),
            ('Rate type (hourly / daily / monthly)', 'Monthly', 'choice'),
            ('Currency', 'PLN', 'choice'),
            ('Net or gross', 'Gross', 'choice'),
            ('Notice period', 'without notice period', 'choice'),
            ('Expected rate from', '16000', 'text'),
            ('Expected rate to', '25000', 'text'),
            ('Available from (if you know the exact date)', fields['available_from'], 'text'),
            ('How many years of hands-on experience do you have in functional, integration, and end-to-end',
             '10+', 'text'),
            ('Do you have experience testing applications in the Banking or Financial Services sector',
             banking, 'text'),
            ('Are you able to work from the office in Gdynia, Gdańsk, or Warsaw', office, 'text'),
        ):
            if not any(re.search(re.escape(label[:40]), a.get('question', ''), re.I) for a in answers):
                answers.append({'question': label, 'kind': kind if kind != 'choice' else 'text',
                                'value': value, 'source': 'Jit Team form'})
        for title in ('Manual testing', 'Functional testing', 'Integration testing',
                      'Mobile testing', 'Postman', 'Jira', 'Regression testing', 'Test case design'):
            picks.append({'label': 'Your key skills', 'value': '^' + re.escape(title) + '$', 'multi': True})
        picks.extend([
            {'label': 'Preferred form of cooperation', 'value': r'^B2B$'},
            {'label': 'Your specialization', 'value': r'^Manual Tester$'},
            {'label': 'Rate type', 'value': r'^Monthly$'},
            {'label': 'Currency', 'value': r'^PLN$'},
            {'label': 'Net or gross', 'value': r'^Gross$'},
            {'label': 'Notice period', 'value': r'^without notice period$'},
        ])
    return 200, {'slug': slug, 'company': meta.get('company', ''), 'role': meta.get('role', ''),
                 'fields': fields, 'answers': answers, 'unanswered': unanswered, 'picks': picks,
                 'cover_letter': letter_field, 'cv': _cv_file(slug, cv, meta, apply),
                 'letter_file': _letter_file(slug, cv, meta, letter_text),
                 'experience': experience, 'education': education,
                 'missing_profile': missing, 'open': _open_url(slug)}


class Handler(BaseHTTPRequestHandler):
    server_version = 'JobSearchToolkit'

    def log_message(self, fmt, *args):
        sys.stderr.write('  %s\n' % (fmt % args))

    def _send(self, code, body, ctype='application/json; charset=utf-8', extra=None):
        if isinstance(body, (dict, list)):
            body = json.dumps(body, ensure_ascii=False).encode('utf-8')
        elif isinstance(body, str):
            body = body.encode('utf-8')
        self.send_response(code)
        self.send_header('Content-Type', ctype)
        self.send_header('Content-Length', str(len(body)))
        self.send_header('Cache-Control', 'no-store')
        # CORS отвечаем только своему расширению (chrome-extension://…), никогда «*»:
        # иначе любая открытая вкладка прочитала бы профиль, список вакансий и данные
        # для автозаполнения прямо с localhost
        origin = self.headers.get('Origin') or ''
        if origin.startswith('chrome-extension://') or origin.startswith('moz-extension://'):
            self.send_header('Access-Control-Allow-Origin', origin)
            self.send_header('Access-Control-Allow-Headers', 'Content-Type, Authorization')
            self.send_header('Vary', 'Origin')
        for k, v in (extra or {}).items():
            if k == '_set_cookies':
                for cookie in v:
                    self.send_header('Set-Cookie', cookie)
            else:
                self.send_header(k, v)
        self.end_headers()
        self.wfile.write(body)

    def _body(self):
        return json.loads(self.rfile.read(int(self.headers.get('Content-Length', 0))) or b'{}')

    def _query(self):
        return dict(urllib.parse.parse_qsl(urllib.parse.urlparse(self.path).query))

    def _origin_ok(self):
        """К /api/ пускаем только сам инструмент и своё расширение.

        Браузер ставит Origin на запросы с чужих сайтов: по нему любая страница из
        интернета, открытая, пока запущен сервер, отсекается и не может ни прочитать,
        ни изменить данные (защита от CSRF на localhost).
        """
        origin = self.headers.get('Origin')
        if not origin or origin.startswith('chrome-extension://') or origin.startswith('moz-extension://'):
            return True
        allowed = {
            'http://localhost:%d' % PORT,
            'http://127.0.0.1:%d' % PORT,
            AUTH_CFG.public_base_url,
        }
        return origin in allowed

    def do_OPTIONS(self):
        route = urllib.parse.urlparse(self.path).path
        origin = self.headers.get('Origin') or ''
        if not route.startswith('/api/') or not (
            origin.startswith('chrome-extension://') or origin.startswith('moz-extension://')
        ):
            return self._send(403, {'error': 'forbidden'})
        self.send_response(204)
        self.send_header('Access-Control-Allow-Origin', origin)
        self.send_header('Vary', 'Origin')
        self.send_header('Access-Control-Allow-Methods', 'GET, POST, OPTIONS')
        self.send_header('Access-Control-Allow-Headers', 'Content-Type, Authorization')
        self.send_header('Content-Length', '0')
        self.end_headers()

    def do_GET(self):
        self.auth_cfg = AUTH_CFG
        route = urllib.parse.urlparse(self.path).path
        q = self._query()
        if auth_http.handle_get(self, route, q):
            return
        if auth_http.maybe_gate(self, route):
            return
        if route.startswith('/api/') and not self._origin_ok():
            return self._send(403, {'error': 'forbidden'})
        try:
            scout_api = scout_mount.handle_scout_api_get(self.path)
            if scout_api is not None:
                code, body, ctype = scout_api
                return self._send(code, body, ctype)
            scout_file = scout_mount.handle_scout_get(self.path)
            if scout_file is not None:
                code, body, ctype = scout_file
                return self._send(code, body, ctype)
            if route == '/api/lookup':
                return self._send(200, lookup(q))
            if route == '/api/home':
                return self._send(200, home())
            if route == '/api/base-cv':
                return self._send(200, base_cv_payload())
            if route == '/api/vacancies':
                return self._send(200, vacancy_choices())
            if route == '/api/autofill':
                code, payload = autofill(q)
                return self._send(code, payload)
            if route == '/api/apply-profile':
                return self._send(200, {'apply': apply_profile()})
            if route in ('/', '/index.html', '/hub.html'):
                with open(os.path.join(STATIC, 'hub.html'), encoding='utf-8') as fh:
                    return self._send(200, fh.read(), 'text/html; charset=utf-8')
            if route in ('/app', '/app/', '/app/index.html', '/otkliki', '/otkliki/'):
                with open(os.path.join(STATIC, 'index.html'), encoding='utf-8') as fh:
                    return self._send(200, fh.read(), 'text/html; charset=utf-8')
            if route.startswith('/static/'):
                name = route[len('/static/'):]
                if not name or '..' in name.split('/'):
                    return self._send(404, {'error': 'not found'})
                target = os.path.join(STATIC, name)
                if not os.path.isfile(target):
                    return self._send(404, {'error': 'not found'})
                if name.endswith('.svg'):
                    ctype = 'image/svg+xml; charset=utf-8'
                elif name.endswith('.png'):
                    ctype = 'image/png'
                elif name.endswith('.css'):
                    ctype = 'text/css; charset=utf-8'
                elif name.endswith('.js'):
                    ctype = 'application/javascript; charset=utf-8'
                else:
                    ctype = 'application/octet-stream'
                with open(target, 'rb') as fh:
                    return self._send(200, fh.read(), ctype)
            if route == '/api/state':
                return self._send(200, {'threads': store.list_threads(),
                                        'profile': store.load_profile(),
                                        'themes': render.THEMES,
                                        'ai_available': ai.available()})
            if route == '/api/thread':
                return self._send(200, thread_payload(q['slug']))
            if route == '/api/baseline':
                return self._send(200, baseline())
            if route == '/cv-preview':
                page = cv_preview_html(q)
                if not page:
                    return self._send(404, {'error': 'cv not found'})
                return self._send(200, page, 'text/html; charset=utf-8')
            if route == '/letter-preview':
                page = letter_preview_html(q)
                if not page:
                    return self._send(404, {'error': 'letter not found'})
                return self._send(200, page, 'text/html; charset=utf-8')
            if route == '/letter.html':
                data = thread_payload(q['slug'])
                body = render.build_cover_letter_html(
                    data['cv'], data['letter'],
                    data['meta'].get('company', ''),
                    data['meta'].get('role', ''))
                return self._send(200, body, 'text/html; charset=utf-8')
            if route == '/letter.pdf':
                data = thread_payload(q['slug'])
                packed = _letter_file(q['slug'], data['cv'], data['meta'], data['letter'])
                if not packed:
                    return self._send(404, {'error': 'no letter'})
                blob = base64.b64decode(packed['b64'])
                return self._send(
                    200, blob, packed['mime'],
                    {'Content-Disposition': 'attachment; filename="%s"' % packed['filename']})
            if route == '/cv.html':
                picked = (q.get('cv') or '').strip()
                theme = q.get('theme') or 'editorial'
                if 'out_skills' in q:
                    out_skills = str(q.get('out_skills') or '').lower() in ('1', 'true', 'yes')
                else:
                    out_skills = None
                if picked == 'base' or not q.get('slug'):
                    profile = store.load_profile()
                    theme = q.get('theme') or profile.get('cv_theme') or theme
                    if out_skills is None:
                        out_skills = bool(profile.get('out_skills')) if 'out_skills' in profile else True
                    body = render.build_html(profile, theme, out_skills=out_skills)
                else:
                    data = thread_payload(q['slug'])
                    theme = q.get('theme') or data['theme'] or theme
                    if out_skills is None:
                        out_skills = bool(data.get('out_skills')) if 'out_skills' in data else True
                    cv = _load_cv(picked, store.load_profile()) if picked else data['cv']
                    body = render.build_html(cv, theme, out_skills=out_skills)
                return self._send(200, body, 'text/html; charset=utf-8')
            if route == '/base.pdf':
                profile = store.load_profile()
                theme = q.get('theme') or profile.get('cv_theme') or 'editorial'
                out_skills = bool(profile.get('out_skills')) if 'out_skills' in profile else True
                html_body = render.build_html(profile, theme, out_skills=out_skills)
                out_dir = os.path.join(ROOT, 'out')
                os.makedirs(out_dir, exist_ok=True)
                want_docx = str(q.get('format') or '').lower() == 'docx'
                if want_docx:
                    name = pdfout.export_name(profile, {'role': profile.get('title', 'CV')}, 'docx')
                    target = docxout.build_cv_docx(
                        profile, os.path.join(out_dir, name), out_skills=out_skills)
                    with open(target, 'rb') as fh:
                        blob = fh.read()
                    return self._send(
                        200, blob,
                        'application/vnd.openxmlformats-officedocument.wordprocessingml.document',
                        {'Content-Disposition': 'attachment; filename="%s"' % name})
                name = pdfout.export_name(profile, {'role': profile.get('title', 'CV')}, 'pdf')
                target = os.path.join(out_dir, name)
                try:
                    pdfout.write_pdf(html_body, target)
                    with open(target, 'rb') as fh:
                        blob = fh.read()
                    return self._send(200, blob, 'application/pdf',
                                       {'Content-Disposition': 'attachment; filename="%s"' % name})
                except Exception:
                    name = pdfout.export_name(profile, {'role': profile.get('title', 'CV')}, 'docx')
                    target = docxout.build_cv_docx(
                        profile, os.path.join(out_dir, name), out_skills=out_skills)
                    with open(target, 'rb') as fh:
                        blob = fh.read()
                    return self._send(
                        200, blob,
                        'application/vnd.openxmlformats-officedocument.wordprocessingml.document',
                        {'Content-Disposition': 'attachment; filename="%s"' % name})
            if route == '/cv.pdf':
                data = thread_payload(q['slug'])
                name, target, kind, mime = _build_cv_file(q['slug'], data['cv'], data['meta'])
                with open(target, 'rb') as fh:
                    blob = fh.read()
                return self._send(200, blob, mime,
                                   {'Content-Disposition': 'attachment; filename="%s"' % name})
            if route in ('/cv.docx', '/letter.docx'):
                data = thread_payload(q['slug'])
                out_dir = paths(q['slug'])['out']
                os.makedirs(out_dir, exist_ok=True)
                if route == '/cv.docx':
                    name = pdfout.export_name(data['cv'], data['meta'], 'docx')
                    target = docxout.build_cv_docx(
                        data['cv'], os.path.join(out_dir, name),
                        out_skills=bool(data.get('out_skills')))
                else:
                    name = pdfout.letter_name(data['cv'], data['meta'], 'docx')
                    target = docxout.build_letter_docx(data['cv'], data['letter'],
                                                       os.path.join(out_dir, name),
                                                       data['meta'].get('company', ''),
                                                       data['meta'].get('role', ''))
                with open(target, 'rb') as fh:
                    blob = fh.read()
                return self._send(
                    200, blob,
                    'application/vnd.openxmlformats-officedocument.wordprocessingml.document',
                    {'Content-Disposition': 'attachment; filename="%s"' % name})
            return self._send(404, {'error': 'not found'})
        except Exception as exc:  # noqa: BLE001
            import traceback
            traceback.print_exc()
            return self._send(500, {'error': str(exc)})

    def do_POST(self):
        self.auth_cfg = AUTH_CFG
        route = urllib.parse.urlparse(self.path).path
        if not self._origin_ok():
            return self._send(403, {'error': 'forbidden'})
        try:
            data = self._body()
            if auth_http.handle_post(self, route, data if isinstance(data, dict) else {}):
                return
            if auth_http.maybe_gate(self, route):
                return
            scout_post = scout_mount.handle_scout_api_post(self.path, data if isinstance(data, dict) else {})
            if scout_post is not None:
                code, payload = scout_post
                return self._send(code, payload)
            if route == '/api/intel':
                from core.intel.service import analyze_vacancy
                return self._send(200, analyze_vacancy(data if isinstance(data, dict) else {}))
            slug = data.get('slug')
            if route == '/api/threads/delete':
                moved = store.delete_thread(slug)
                return self._send(200, {'ok': True, 'moved_to': os.path.relpath(moved, ROOT)})

            if route == '/api/threads/order':
                store.save_order(data.get('slugs') or [])
                return self._send(200, {'ok': True})

            if route == '/api/apply-profile':
                profile = store.load_profile()
                incoming = data.get('apply') or {}
                profile['apply'] = {k: str(incoming.get(k, '')).strip()[:300] for k in APPLY_KEYS}
                store.write_json(store.PROFILE, profile)
                return self._send(200, {'apply': apply_profile(profile)})

            if route == '/api/base-cv':
                return self._send(200, save_base_cv(data))

            if route == '/api/capture':
                code, payload = capture(data)
                return self._send(code, payload)

            if route == '/api/lookup':
                return self._send(200, lookup(data))

            if route == '/api/link':
                code, payload = link_page(data)
                return self._send(code, payload)

            if route == '/api/score':
                code, payload = score(data)
                # последняя проверка со страницы — чтобы разобрать, что именно плагин прочитал
                # на сайте (LinkedIn и т.п.). Один файл, перезаписывается, в git не идёт.
                try:
                    os.makedirs(os.path.join(ROOT, 'out', 'debug'), exist_ok=True)
                    store.write_json(os.path.join(ROOT, 'out', 'debug', 'last-score.json'),
                                     {'request': {k: data.get(k) for k in ('url', 'role', 'cv', 'text', 'questions')},
                                      'result': {k: payload.get(k) for k in ('score', 'coverage', 'weak', 'must_count',
                                                                             'requirements', 'knockouts')}})
                except Exception:  # noqa: BLE001 — отладка не должна ломать оценку
                    pass
                return self._send(code, payload)

            if route == '/api/threads':
                vacancy = (data.get('vacancy') or '').strip()
                if not vacancy:
                    return self._send(400, {'error': 'Вставь текст вакансии'})
                guessed = vac.guess_header(vacancy)
                company = (data.get('company') or '').strip() or guessed['company']
                role = (data.get('role') or '').strip() or guessed['role']
                slug = store.create_thread(company, role, vacancy)
                p = paths(slug)
                meta = store.read_json(p['meta'], {})
                meta['capture_method'] = 'вручную'
                store.write_json(p['meta'], meta)
                rebuild_cv(slug)
                payload = thread_payload(slug)
                store.add_version(slug, {'coverage': payload['coverage'],
                                         'must_coverage': payload['must_coverage'],
                                         'note': 'Добавлено вручную, без страницы'})
                return self._send(200, {'slug': slug})

            if route == '/api/vacancy':
                text = data.get('text') or ''
                if not text.strip():
                    return self._send(400, {'error': 'Пустой текст'})
                with open(paths(slug)['vacancy'], 'w', encoding='utf-8') as fh:
                    fh.write(text if text.endswith('\n') else text + '\n')
                meta = store.read_json(paths(slug)['meta'], {})
                guessed = vac.guess_header(text)
                company = str(data.get('company') or '').strip()[:80]
                role = str(data.get('role') or '').strip()[:120]
                if company:
                    meta['company'] = company
                elif guessed['company'] != 'Без компании':
                    meta['company'] = guessed['company']
                if role:
                    meta['role'] = role
                elif guessed['role'] != 'Роль':
                    meta['role'] = guessed['role']
                store.write_json(paths(slug)['meta'], meta)
                claims = store.read_json(paths(slug)['claims'], empty_claims())
                merge_claims(claims, data.get('claims'))
                analysis = vac.analyze(text)
                prune_claims(claims, analysis, focus_highlights(text))
                profile = store.load_profile()
                if memory.remember(profile, claims):
                    store.save_profile(profile)
                store.write_json(paths(slug)['claims'], claims)
                rebuild_cv(slug)
                sync_auto_letter(slug)
                payload = thread_payload(slug)
                store.add_version(slug, {'coverage': payload['coverage'],
                                         'must_coverage': payload['must_coverage'],
                                         'note': 'Текст и отметки пересчитаны'})
                return self._send(200, payload)

            if route == '/api/claims':
                p = paths(slug)
                claims = store.read_json(p['claims'], empty_claims())
                merge_claims(claims, data.get('claims'))
                with open(p['vacancy'], encoding='utf-8') as fh:
                    vac_text = fh.read()
                prune_claims(claims, vac.analyze(vac_text), focus_highlights(vac_text))
                profile = store.load_profile()
                if memory.remember(profile, claims):
                    store.save_profile(profile)
                store.write_json(p['claims'], claims)
                rebuild_cv(slug)
                sync_auto_letter(slug)
                return self._send(200, thread_payload(slug))

            if route == '/api/analyze':
                rebuild_cv(slug)
                payload = thread_payload(slug)
                entry = store.add_version(slug, {'coverage': payload['coverage'],
                                                 'must_coverage': payload['must_coverage'],
                                                 'note': data.get('note', 'После правок')})
                return self._send(200, entry)

            if route == '/api/meta':
                p = paths(slug)
                meta = store.read_json(p['meta'], {})
                for key in ('theme',):
                    if key in data:
                        meta[key] = render.theme_id(data[key])
                if 'out_skills' in data:
                    meta['out_skills'] = bool(data.get('out_skills'))
                store.write_json(p['meta'], meta)
                return self._send(200, meta)

            if route == '/api/cv/text':
                if not save_cv_text(slug, data):
                    return self._send(404, {'error': 'cv not found'})
                return self._send(200, thread_payload(slug))

            if route == '/api/letter':
                with open(paths(slug)['letter'], 'w', encoding='utf-8') as fh:
                    fh.write(data.get('text', ''))
                meta = store.read_json(paths(slug)['meta'], {})
                meta['letter_auto'] = False
                store.write_json(paths(slug)['meta'], meta)
                return self._send(200, {'ok': True})

            if route == '/api/letter/draft':
                payload = thread_payload(slug)
                with open(paths(slug)['vacancy'], encoding='utf-8') as fh:
                    analysis = vac.analyze(fh.read())
                claims = store.read_json(paths(slug)['claims'], empty_claims())
                claimed = []
                for tid, c in (claims.get('keywords') or {}).items():
                    if c.get('status') == 'have':
                        term = tm.term_by_id(tid)
                        if term:
                            claimed.append(term['label'])
                letter_path = paths(slug)['letter']
                previous = ''
                if os.path.exists(letter_path):
                    with open(letter_path, encoding='utf-8') as fh:
                        previous = fh.read().strip()
                start = int(payload['meta'].get('letter_variant') or 0)
                variant, text = start + 1, ''
                for step in range(1, 10):
                    variant = start + step
                    text = letter_mod.draft(payload['cv'], payload['meta'], analysis,
                                             payload['rows'], claimed, variant=variant,
                                             claims=claims)
                    if text.strip() != previous:
                        break
                payload['meta']['letter_variant'] = variant
                payload['meta']['letter_auto'] = True
                store.write_json(paths(slug)['meta'], payload['meta'])
                with open(letter_path, 'w', encoding='utf-8') as fh:
                    fh.write(text)
                return self._send(200, {'text': text, 'variant': variant})

            if route == '/api/checkcv':
                # CV-чекер: любой загруженный файл, без привязки к треду
                blob = base64.b64decode(data.get('data_b64', ''))
                name = os.path.basename(data.get('filename', 'cv.pdf')) or 'cv.pdf'
                updir = os.path.join(ROOT, 'out', 'checker')
                os.makedirs(updir, exist_ok=True)
                target = os.path.join(updir, name)
                with open(target, 'wb') as fh:
                    fh.write(blob)
                views = []
                for view in extract.extract_all(target):
                    rep = cvcheck.check(view['text'], view.get('pages'))
                    views.append({'extractor': view['extractor'], 'parse_score': rep['parse_score'],
                                  'issues': rep['issues'], 'pages': rep['pages'], 'words': rep['words'],
                                  'sections': rep['sections'],
                                  'terms': sorted(t['label'] for t in rep['terms_found'].values())})
                return self._send(200, {'file': name, 'views': views,
                                        'worst_score': min(v['parse_score'] for v in views)})

            if route == '/api/checkfile':
                return self._send(200, check_generated(slug, data['filename']))
            return self._send(404, {'error': 'not found'})
        except Exception as exc:  # noqa: BLE001
            import traceback
            traceback.print_exc()
            return self._send(500, {'error': str(exc)})


def main():
    os.makedirs(store.THREADS, exist_ok=True)
    auth_store.connect()
    try:
        from scout.run_control import start_background_timer
        start_background_timer()
    except Exception as exc:  # noqa: BLE001
        print('  Scout timer: off (%s)' % exc)
    bind = AUTH_CFG.bind_host
    srv = ThreadingHTTPServer((bind, PORT), Handler)
    print('\n  KLIVAS -> http://%s:%d' % (bind, PORT))
    print('  Вакансии (scout)     -> http://localhost:%d/vacancies/' % PORT)
    print('  Отклики (plugin)     -> http://localhost:%d/app/' % PORT)
    print('  Login / Privacy      -> /login  /privacy  /legal/regions')
    print('  Перевод заметок через AI: %s\n' % ('включён (есть API-ключ)' if ai.available()
                                                else 'выключен — заметки уйдут в translate-queue.md'))
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        print('\n  Остановлен.')


if __name__ == '__main__':
    main()
