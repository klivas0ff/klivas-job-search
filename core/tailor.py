"""Подгонка CV под конкретную вакансию.

На входе: базовый профиль + claims.json (что Vlad отметил как «у меня это есть»
и что ответил на отсекающие условия). На выходе — готовое cv.json этого треда.
Ничего не добавляется само: только то, что отмечено галочкой.
"""
import copy
import os
import re

from . import ai
from . import dates
from . import fit as fitmod
from . import highlights as hl
from . import labels
from . import normalize as nz
from . import skills_out
from . import structure as st
from . import terms as tm

# Куда какая категория ключевого слова попадает в блоке Skills
GROUP_BY_CAT = {
    'tool': 'Tools and technologies',
    'automation': 'Automation',
    'lang': 'Tools and technologies',
    'devops': 'Tools and technologies',
    'tech': 'Tools and technologies',
    'type': 'Testing types',
    'platform': 'Platforms',
    'process': 'Process and leadership',
    'domain': 'Domains',
    'soft': 'Process and leadership',
    'seniority': None,
    'cert': None,
    'edu': None,
}

BULLET_TEMPLATES = {
    'tool': 'Hands-on with %s as part of day-to-day QA work%s.',
    'automation': 'Used %s for automated checks%s.',
    'lang': 'Used %s in testing and internal tooling%s.',
    'devops': 'Worked with %s in the delivery pipeline%s.',
    'tech': 'Worked with %s%s.',
    'type': 'Performed %s across releases%s.',
    'platform': 'Tested on %s%s.',
    'process': 'Owned %s within the QA workflow%s.',
    'domain': 'Experience in %s%s.',
    'soft': '%s%s.',
}

# Частые ответы на отсекающие условия: русский -> английский, без обращения к сети
RU_EN = [
    (r'практическ\w*\s+опыт\w*.*(computer science|компьютер\w*|разработк\w*|it)',
     'Equivalent practical experience in software engineering instead of a formal CS degree'),
    (r'(нет|без)\s+(диплом\w*|образован\w*)', 'No formal degree in the field; equivalent practical experience'),
    (r'(гибк\w*|flexible).*(overlap|us|штат\w*|сша)', 'Flexible to work with overlap for US-based teams'),
    (r'(готов|могу).*(overlap|пересеч\w*).*(us|сша|штат\w*)', 'Flexible to work with overlap for US-based teams'),
    (r'(без фото|no photo|фото нет)', 'CV submitted without a photo'),
    (r'(есть|имею)\s+(разрешени\w*|permit|право)\s*(на работу)?', 'Holds a valid work permit'),
    (r'(удал\w*|remote)', 'Open to remote work'),
    (r'(релокац\w*|готов\w* к переезд\w*)', 'Open to relocation'),
    (r'(гибрид\w*|hybrid)', 'Open to a hybrid setup'),
    (r'(офис\w*|on-?site)', 'Open to on-site work'),
]


def _is_cyrillic(text):
    return bool(re.search(r'[Ѐ-ӿ]', text or ''))


def to_english(note, queue=None):
    """Английская формулировка заметки. Русский: словарь -> API -> очередь на перевод."""
    note = (note or '').strip()
    if not note:
        return ''
    if not _is_cyrillic(note):
        return note
    low = note.lower()
    for pattern, english in RU_EN:
        if re.search(pattern, low):
            return english
    via_ai = ai.to_english(note)
    if via_ai:
        return via_ai
    if queue is not None:
        queue.append(note)
    return ''


def suggest_title(vacancy_analysis, profile):
    """Должность в шапке CV — как в вакансии, на английском. Строка-визитка
    профиля («QA Lead | GameDev | …») сюда не подставляется."""
    raw = re.sub(r'\s+', ' ', (vacancy_analysis.get('title') or '')).strip()
    if re.search(r'\b(qa|quality|test|tester|sdet)\b', raw, re.I) and len(raw) <= 90:
        return raw
    fallback = profile.get('title') or 'Senior QA Engineer'
    if '|' in fallback:
        variants = profile.get('title_variants') or []
        fallback = next((v for v in variants if '|' not in v), 'Senior QA Engineer')
    return fallback


_HEADER_SUPPORT = re.compile(
    r'\b(sql|jira|git|postman|confluence|excel|chatgpt|claude|llm|automation)\b', re.I)
_HEADER_ASIDE = re.compile(
    r'^(regression|functional|exploratory|end-to-end|integration|ui/ux|smoke|sanity) testing$|^test cases?$', re.I)
_HEADER_COMPOSED = (
    (re.compile(r'\bios\b.{0,50}\bandroid\b|\bandroid\b.{0,50}\bios\b|\bmobile\b', re.I),
     'Mobile testing', ('mobile', 'ios', 'android')),
    (re.compile(r'\bautomated testing\b|\bautomated tests?\b|\btest automation\b', re.I),
     'Automated testing', ('python', 'appium', 'automation')),
    (re.compile(r'\bapis?\b|client-server|client server', re.I),
     'API testing', ('api_testing',)),
    (re.compile(r'\bbackend\b|\bback-end\b|server-side', re.I),
     'Backend testing', ('backend',)),
    (re.compile(r'\bmanual\b|\bhands-on\b|testing yourself', re.I),
     'Manual testing', ('manual_testing',)),
    (re.compile(r'\bgamedev\b|\bgame testing\b|\bgames?\b', re.I),
     'Game testing', ('game_testing',)),
    (re.compile(r'\bweb\b', re.I),
     'Web testing', ('web',)),
)


def suggest_tagline(vacancy_analysis, profile, claims=None):
    """Первая строка CV: 2–3 навыка из начала «что будешь делать» и «что ждём».

    iOS и Android вместе — это mobile testing, не отдельное слово iOS.
    Годы и сертификат здесь не повторяем: они уже в summary ниже.
    """
    claims = claims or {}
    have = set(k for k, v in claims.get('keywords', {}).items() if v.get('status') == 'have')
    cv_ids = set(tm.find_in(nz.flat(_profile_text(profile)))) | have
    text = (vacancy_analysis or {}).get('text') or ''
    parts = st.classify(text) if text else {}
    lines = (parts.get('responsibilities') or [])[:4] + (parts.get('requirements') or [])[:3]
    picked = []

    def overlaps(label):
        low = (label or '').strip().lower()
        if not low:
            return True

        def family(text):
            if 'mobile' in text or text in ('ios', 'android'):
                return 'mobile'
            if 'automat' in text:
                return 'automat'
            return text

        fam = family(low)
        return any(family(other.lower()) == fam or low in other.lower() or other.lower() in low
                   for other in picked)

    def add(label):
        label = (label or '').strip()
        if label and not overlaps(label) and len(picked) < 3:
            picked.append(label)
            return True
        return False

    for line in lines:
        found = []
        for pattern, label, ids in _HEADER_COMPOSED:
            if not any(term_id in cv_ids for term_id in ids):
                continue
            match = pattern.search(line)
            if match:
                found.append((match.start(), label))
        for tid, term in tm.find_in(nz.flat(line)).items():
            if tid not in cv_ids or term.get('cat') in ('tool', 'soft', 'seniority', 'edu', 'cert'):
                continue
            label = term.get('label') or ''
            if _HEADER_SUPPORT.search(label) or _HEADER_ASIDE.match(label):
                continue
            if label.lower() in ('ios', 'android') and any(item[1] == 'Mobile testing' for item in found):
                continue
            if re.search(r'automat', label, re.I) and any(item[1] == 'Automated testing' for item in found):
                continue
            alias = (term.get('matched_aliases') or [label])[0]
            at = line.lower().find(alias.lower())
            found.append((at if at >= 0 else 999, label))
        for _, label in sorted(found, key=lambda item: item[0]):
            add(label)
            if len(picked) == 3:
                break
        if len(picked) == 3:
            break
    if len(picked) < 2:
        for claim in (claims.get('highlights') or {}).values():
            if claim.get('status') == 'have' and add(claim.get('label')):
                break
    return ' · '.join(picked) if picked else (profile.get('tagline') or '')


def suggest_summary_key(vacancy_analysis, profile=None):
    """Вариант summary под вакансию.

    Игровая роль берёт текст, который человек сам написал про GameDev:
    совпадение по словам здесь проигрывает теме. Для остальных ролей
    остаётся вариант с лучшим покрытием.
    """
    variants = (profile or {}).get('summary_variants') or {}
    text = (vacancy_analysis or {}).get('text') or ''
    parts = st.classify(text) if text else {}
    key_blob = '\n'.join(
        [vacancy_analysis.get('title') or '']
        + (parts.get('responsibilities') or [])
        + (parts.get('requirements') or []))
    if 'gamedev' in variants and re.search(r'gamedev|game\s*dev|\bgames?\b|игр', key_blob, re.I):
        return 'gamedev'
    if profile and variants:
        from . import match as matcher
        from . import render
        scored = []
        for key in [''] + sorted(profile['summary_variants']):
            probe = copy.deepcopy(profile)
            if key:
                probe['summary'] = profile['summary_variants'][key]
            result = matcher.match(render.plain_text(probe), vacancy_analysis)
            scored.append((result['coverage'], result['must_coverage'], key))
        scored.sort(reverse=True)
        return scored[0][2]
    ids = (set(vacancy_analysis.get('must', {})) | set(vacancy_analysis.get('nice', {}))
           | set(vacancy_analysis.get('context', {})))
    if 'game_testing' in ids or 'unity' in ids or 'playable' in ids:
        return 'gamedev'
    if 'test_automation' in ids and ('python' in ids or 'playwright' in ids or 'selenium' in ids):
        return 'automation'
    if 'macos' in ids or ('manual_testing' in ids and 'mobile' not in ids):
        return 'manual_desktop'
    if 'mobile' in ids or 'android' in ids or 'ios' in ids:
        return 'mobile'
    return ''


def _profile_text(profile):
    chunks = [profile.get('summary', ''), profile.get('tagline', '')]
    for group in profile.get('skills', []):
        chunks.append(group['group'] + ': ' + ', '.join(group['items']))
    for job in profile.get('experience', []):
        chunks.append(job['title'] + ' ' + job['company'])
        chunks += [b['text'] for b in job.get('bullets', [])]
    return '\n'.join(chunks)


def _join(items):
    items = list(dict.fromkeys(items))
    if len(items) == 1:
        return items[0]
    return ', '.join(items[:-1]) + ' and ' + items[-1]


def _add_to_group(profile, group_name, item):
    if not group_name or not item:
        return
    for group in profile['skills']:
        for i, existing in enumerate(group['items']):
            if labels.same(existing, item):
                group['items'][i] = labels.prefer(existing, item)
                return
    for group in profile['skills']:
        if group['group'].lower() == group_name.lower():
            group['items'].append(item)
            return
    profile['skills'].append({'group': group_name, 'items': [item]})


def _put_stack(job, label):
    if not label:
        return
    stack = job.setdefault('stack', [])
    for i, existing in enumerate(stack):
        if labels.same(existing, label):
            stack[i] = labels.prefer(existing, label)
            return
    stack.append(label)


def _dedupe_profile(profile):
    if profile.get('skills'):
        profile['skills'], _ = labels.unique_skill_groups(profile['skills'])
    for job in profile.get('experience') or []:
        job['stack'], _ = labels.unique_stack(job.get('stack') or [])
        evidence = job.get('_skill_evidence') or []
        if evidence:
            job['_skill_evidence'], _ = labels.unique(evidence)


LEAD_PHRASES = [
    (r'\bqa lead\b|\blead role\b|\bteam lead\b',
     '3+ years in QA leadership', '3+ years in a QA Lead role'),
]


def adapt_phrases(text, vacancy_analysis):
    """Подгоняет наши формулировки под слова вакансии, не меняя сути."""
    haystack = nz.flat(vacancy_analysis.get('text', ''))
    for trigger, ours, theirs in LEAD_PHRASES:
        if re.search(trigger, haystack) and ours in text:
            text = text.replace(ours, theirs)
    return text


def _term_for_claim(tid, vacancy_analysis):
    """Словарный термин или инструмент вне словаря (ChatGPT и подобные, id x:…)."""
    term = tm.term_by_id(tid)
    if term:
        return term
    vac_term = None
    for bucket in ('must', 'nice', 'context'):
        vac_term = (vacancy_analysis.get(bucket) or {}).get(tid)
        if vac_term:
            break
    if not vac_term:
        return None
    cat = vac_term.get('cat') or 'tool'
    if cat == 'unknown':
        cat = 'tool'
    label = vac_term.get('label') or tid.split(':', 1)[-1]
    return {'id': tid, 'label': label, 'cat': cat,
            'aliases': vac_term.get('matched_aliases') or [label]}


def _language_tenure(tid, label, bucket, knockouts, profile):
    """Уровень языка — не стаж в годах, если вакансия не просит именно годы этого языка."""
    if tid != 'english' and not re.search(r'\benglish\b', label or '', re.I):
        return None
    for ko in knockouts:
        if not str(ko.get('code', '')).startswith('years'):
            continue
        if any(re.search(r'\benglish\b', s or '', re.I) for s in (ko.get('skills') or [])):
            return None
    need = ''
    for ko in knockouts:
        if not str(ko.get('code', '')).startswith('language'):
            continue
        if not re.search(r'english|англ', (ko.get('line') or '') + (ko.get('value') or ''), re.I):
            continue
        need = fitmod.level_of(ko.get('value') or ko.get('line') or '') or need
    if not need:
        need = fitmod.level_of(label)
    low, high, _src = fitmod.my_english(profile, profile.get('apply') or {})
    if low and high:
        shown = low.upper() if low == high else '%s–%s' % (low.upper(), high.upper())
    else:
        shown = 'уровень не указан'
    enough = bool(low) and (not need or fitmod.CEFR.index(low) >= fitmod.CEFR.index(need))
    note = ('нужно %s' % need.upper()) if need else 'уровень языка'
    return {'id': tid, 'label': label, 'bucket': bucket, 'months': 0, 'human': shown,
            'companies': [], 'expected_years': '', 'unassigned': not enough, 'enough': enough,
            'mode': 'level', 'note': note}


def _apply_highlights(profile, claims, added_skills, added_bullets, queue):
    """Подтверждённая механика продукта: в навыки, в компанию и/или отдельной строкой."""
    lines = []
    saved = []
    for claim in (claims.get('highlights') or {}).values():
        if claim.get('status') != 'have':
            continue
        label = (claim.get('label') or '').strip()
        detail = (claim.get('line') or label).strip().rstrip('.')
        if not label or not detail:
            continue
        text = (claim.get('english') or '').strip() or to_english(claim.get('note') or '', queue)
        if not text:
            text = 'Practical understanding of %s.' % label
        _add_to_group(profile, 'Domains', label)
        added_skills.append(label)
        jobs = claim.get('jobs') or []
        if jobs:
            bullet = 'Worked through %s.' % _lower_first(detail)
            for company in jobs:
                for job in profile['experience']:
                    if job['company'] == company:
                        job.setdefault('bullets', []).append(
                            {'text': bullet, 'tags': ['claimed'], 'claimed': True})
                        added_bullets.append((company, bullet))
                        break
        if claim.get('personal') or not jobs:
            lines.append({'label': label, 'text': text})
        saved.append({'label': label, 'text': text, 'personal': bool(claim.get('personal')), 'jobs': jobs})
    profile['_highlights'] = saved
    return lines


def _lower_first(text):
    if text and text[0].isupper() and not re.match(r'[A-Z]{2}', text):
        return text[0].lower() + text[1:]
    return text


def apply_claims(profile, claims, vacancy_analysis):
    """Собирает cv.json треда: шапка под вакансию + отмеченные навыки + ответы на условия."""
    p = copy.deepcopy(profile)
    claims = claims or {}
    queue = []

    p['title'] = (claims.get('title') or '').strip() or suggest_title(vacancy_analysis, profile)
    p['tagline'] = (claims.get('tagline') or '').strip() or suggest_tagline(vacancy_analysis, profile, claims)
    summary_key = claims.get('summary_key') or suggest_summary_key(vacancy_analysis, profile)
    if summary_key and summary_key in p.get('summary_variants', {}):
        p['summary'] = p['summary_variants'][summary_key]
    years = dates.total_years(p['experience'])
    p['summary'] = adapt_phrases(p['summary'].replace('{years}', str(years)), vacancy_analysis)
    p['_summary_key'] = summary_key
    p['_years_total'] = years

    added_skills, added_bullets, pending = [], [], {}
    for tid, claim in (claims.get('keywords') or {}).items():
        if claim.get('status') != 'have':
            continue
        term = _term_for_claim(tid, vacancy_analysis)
        if not term or term.get('cat') in ('seniority', 'edu', 'cert'):
            continue
        label = claim.get('label_override') or term['label']
        # если вакансия называет это иначе — берём формулировку вакансии
        vac_term = (vacancy_analysis.get('must', {}).get(tid)
                    or vacancy_analysis.get('nice', {}).get(tid)
                    or vacancy_analysis.get('context', {}).get(tid))
        if vac_term and vac_term.get('matched_aliases'):
            vac_words = vac_term['matched_aliases'][0]
            # формулировку вакансии дописываем в скобках, но только если это
            # действительно другие слова, а не тот же текст с другой пунктуацией
            flat_label = re.sub(r'[^a-z]', '', term['label'].lower())
            flat_alias = re.sub(r'[^a-z]', '', vac_words.lower())
            if flat_alias and flat_alias not in flat_label and 2 < len(vac_words) < 30:
                label = '%s (%s)' % (term['label'], vac_words)
        _add_to_group(p, GROUP_BY_CAT.get(term['cat']), label)
        added_skills.append(label)

        companies = claim.get('jobs') or ([claim['job']] if claim.get('job') else [])
        many = len(companies) > 2
        if companies:
            note_en = to_english(claim.get('note', ''), queue)
            suffix = ' - ' + note_en.rstrip('.') if note_en else ''
            for job_company in companies:
                # главное: навык попадает в привязку к КОНКРЕТНОЙ компании — парсеры
                # Textkernel и Daxtra считают стаж по навыку именно так, и от этого
                # зависит секция "Стаж по требованиям вакансии" — это должно работать
                # для ЛЮБОЙ отмеченной галочки, включая soft/язык, а не только для
                # категорий, которые реально печатаются в CV.
                for job in p['experience']:
                    if job['company'] == job_company:
                        evidence = job.setdefault('_skill_evidence', [])
                        if term['label'].lower() not in [x.lower() for x in evidence]:
                            evidence.append(term['label'])
                        # мягкие качества (attention to detail, ownership...) в строке
                        # инструментов компании смотрятся нелепо — их печатаем только
                        # в общем блоке Skills, но стаж по ним всё равно считаем выше
                        if term['cat'] != 'soft':
                            _put_stack(job, term['label'])
                        break
                if not many:
                    pending.setdefault((job_company, term['cat'], suffix), []).append(term['label'])

    removed = []
    for tid, claim in (claims.get('keywords') or {}).items():
        if claim.get('status') != 'exclude':
            continue
        term = _term_for_claim(tid, vacancy_analysis)
        if not term:
            continue
        aliases = [a.strip().lower() for a in term['aliases']] + [term['label'].lower()]
        patterns = [re.compile(r'(?<![a-z0-9])' + re.escape(a) + r'(?![a-z0-9])') for a in aliases if a]

        def hit(item):
            low = item.lower()
            return any(pat.search(low) for pat in patterns)

        for group in p['skills']:
            keep = [i for i in group['items'] if not hit(i)]
            if len(keep) != len(group['items']):
                removed += [i for i in group['items'] if hit(i)]
                group['items'] = keep
        for job in p['experience']:
            stack = job.get('stack') or []
            job['stack'] = [i for i in stack if not hit(i)]
            evidence = job.get('_skill_evidence') or []
            job['_skill_evidence'] = [i for i in evidence if not hit(i)]
    p['_removed'] = removed
    p['_excluded_ids'] = [tid for tid, c in (claims.get('keywords') or {}).items()
                          if c.get('status') == 'exclude']

    for (job_company, cat, suffix), labels in pending.items():
        tpl = BULLET_TEMPLATES.get(cat, 'Worked with %s%s.')
        text = tpl % (_join(labels), suffix)
        for job in p['experience']:
            if job['company'] == job_company:
                job.setdefault('bullets', []).append({'text': text, 'tags': ['claimed'], 'claimed': True})
                added_bullets.append((job_company, text))
                break

    highlight_lines = _apply_highlights(p, claims, added_skills, added_bullets, queue)

    extras = []
    for code, ko in (claims.get('knockouts') or {}).items():
        # ответы анкеты и ожидание по зарплате остаются в форме отклика.
        # В Additional Information резюме они выглядят как случайная цифра.
        if code.startswith('formq-') or code.startswith('salary'):
            continue
        if ko.get('status') not in ('ok', 'partial'):
            continue
        answer = (ko.get('english') or '').strip() or to_english(ko.get('answer', ''), queue)
        if answer and not re.fullmatch(r'[\d\s.,$€£]+', answer):
            extras.append({'label': ko.get('label') or code, 'text': answer})
    extras.extend(highlight_lines)
    if extras:
        p['additional'] = extras

    _dedupe_profile(p)
    p['_skill_years'] = skill_years(p, vacancy_analysis)
    p['_added_skills'] = added_skills
    p['_added_bullets'] = [{'company': c, 'text': t} for c, t in added_bullets]
    p['_translate_queue'] = queue
    return p


def write_queue(thread_dir, queue):
    """Заметки, которые не удалось перевести локально — в файл для любого AI."""
    path = os.path.join(thread_dir, 'translate-queue.md')
    if not queue:
        if os.path.exists(path):
            try:
                os.remove(path)
            except OSError:
                pass
        return None
    body = ['# Заметки, которые нужно перевести на английский', '',
            'Переведи каждую строку в короткую профессиональную английскую формулировку для CV,',
            'ничего не добавляя от себя, и впиши результат в `claims.json` в поле `english`.', '']
    body += ['- ' + n for n in queue]
    with open(path, 'w', encoding='utf-8') as fh:
        fh.write('\n'.join(body) + '\n')
    return path


def skill_years(profile, vacancy_analysis):
    """Сколько стажа набирается по каждому требованию вакансии из стеков компаний."""
    out = []
    wanted = {}
    for bucket in ('must', 'nice'):
        for tid, term in vacancy_analysis.get(bucket, {}).items():
            wanted.setdefault(tid, (term['label'], bucket))
    expected = ''
    for ko in vacancy_analysis.get('knockouts', []):
        if ko.get('expected'):
            expected = ko['expected']
            break
    knockouts = vacancy_analysis.get('knockouts') or []
    for tid, (label, bucket) in wanted.items():
        term = vacancy_analysis.get('must', {}).get(tid) or vacancy_analysis.get('nice', {}).get(tid) or {}
        level = _language_tenure(tid, label, bucket, knockouts, profile)
        if level:
            out.append(level)
            continue
        if term.get('cat') in ('seniority', 'edu', 'cert'):
            continue
        months, where = dates.skill_months(profile['experience'], label.split(' (')[0])
        if not months and bucket != 'must':
            continue
        out.append({'id': tid, 'label': label, 'bucket': bucket,
                    'phrase': term.get('phrase') or '',
                    'months': months,
                    'human': skills_out.years_text(months) or 'не отмечено ни в одной компании',
                    'companies': where, 'expected_years': expected,
                    'unassigned': not months, 'mode': 'tenure',
                    'enough': bool(months) and ((not expected) or (months >= int(expected) * 12))})
    return sorted(out, key=lambda x: -x['months'])
