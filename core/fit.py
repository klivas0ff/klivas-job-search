"""Сверка отсекающих условий вакансии с тобой: проходишь ты или нет.

Вердикты:
  ok    — проходишь (и написано почему: «нужен A2, у тебя B2–C1»);
  fail  — не сходится, скорее всего отсекут;
  check — данных не хватает или решать тебе (переезд, право на работу);
  todo  — вопрос анкеты без ответа: его надо заполнить до отклика.
Твоя явная отметка в инструменте всегда важнее автоматики.
Гражданство и статус проживания не угадываем — только спрашиваем.
"""
import re

from . import dates
from .i18n import t

CEFR = ['a1', 'a2', 'b1', 'b2', 'c1', 'c2']
LEVEL_WORDS = [  # длинные фразы раньше коротких: «upper-intermediate» до «intermediate»
    ('pre-intermediate', 'a2'), ('pre intermediate', 'a2'), ('upper-intermediate', 'b2'),
    ('upper intermediate', 'b2'), ('intermediate', 'b1'), ('elementary', 'a2'), ('beginner', 'a1'),
    ('advanced', 'c1'), ('fluent', 'c1'), ('proficient', 'c1'), ('native', 'c2'), ('bilingual', 'c2'),
    ('вільн', 'c1'), ('свободн', 'c1'), ('розмовн', 'b1'), ('разговорн', 'b1'),
]
# шкала LinkedIn -> вилка CEFR. Честно вилка: «Professional working» — это B2 или C1
LINKEDIN = [('native or bilingual', ('c2', 'c2')), ('full professional', ('c1', 'c2')),
            ('professional working', ('b2', 'c1')), ('limited working', ('b1', 'b1')),
            ('elementary', ('a2', 'a2'))]

COUNTRIES = {
    'Ukraine': ['ukraine', 'україн', 'украин'], 'Poland': ['poland', 'polska', 'польщ', 'польш'],
    'Germany': ['germany', 'deutschland', 'німеччин', 'германи'],
    'Netherlands': ['netherlands', 'holland', 'amsterdam', 'нідерланд', 'нидерланд'],
    'United Kingdom': ['united kingdom', 'great britain', 'britain', r'\buk\b', 'london', 'великобритан'],
    'United States': ['united states', r'\busa\b', r'\bus\b', 'сша'], 'Canada': ['canada', 'канад'],
    'Norway': ['norway', 'oslo', 'норвег'], 'Switzerland': ['switzerland', 'zurich', 'швейцар'],
    'France': ['france', 'paris', 'франці', 'франци'], 'Spain': ['spain', 'іспані', 'испани'],
    'Portugal': ['portugal', 'lisbon', 'португал'], 'Cyprus': ['cyprus', 'limassol', 'кіпр', 'кипр'],
    'Czechia': ['czech', 'prague', 'чехі', 'чехи'], 'Lithuania': ['lithuania', 'vilnius', 'литв'],
    'Latvia': ['latvia', 'riga', 'латві', 'латви'], 'Estonia': ['estonia', 'tallinn', 'естоні', 'эстони'],
    'Romania': ['romania', 'румуні', 'румыни'], 'Georgia': ['georgia', 'tbilisi', 'грузі', 'грузи'],
    'Israel': ['israel', 'ізраїл', 'израил'], 'Austria': ['austria', 'vienna', 'австрі', 'австри'],
    'Ireland': ['ireland', 'dublin', 'ірланд', 'ирланд'], 'Sweden': ['sweden', 'stockholm', 'швеці', 'швеци'],
    'Italy': ['italy', 'італі', 'итали'], 'Belgium': ['belgium', 'brussels', 'бельгі', 'бельги'],
}
EU = {'Poland', 'Germany', 'Netherlands', 'France', 'Spain', 'Portugal', 'Cyprus', 'Czechia', 'Lithuania',
      'Latvia', 'Estonia', 'Romania', 'Austria', 'Ireland', 'Sweden', 'Italy', 'Belgium'}
EUROPE = EU | {'Ukraine', 'United Kingdom', 'Norway', 'Switzerland', 'Georgia'}


def level_of(text):
    low = (text or '').lower()
    m = re.search(r'(?<![a-z0-9])([abc][12])(?![0-9])', low)
    if m:
        return m.group(1)
    # «English proficiency sufficient for communication» — рабочий английский, не требование C1
    if (re.search(r'\bproficien', low) and re.search(r'sufficient|confident|communicat|good command|enough', low)
            and not re.search(r'\b(fluent|native|bilingual)\b', low)):
        return 'b2'
    for word, lvl in LEVEL_WORDS:
        if word in low:
            return lvl
    return ''


def my_english(profile, apply, ui='ru'):
    """(нижняя, верхняя граница CEFR, откуда взято)."""
    explicit = level_of(apply.get('english_level', ''))
    if explicit:
        return explicit, explicit, t('lang.src_apply', ui)
    for line in profile.get('languages', []):
        low = line.lower()
        if 'english' not in low and 'англ' not in low:
            continue
        for phrase, rng in LINKEDIN:
            if phrase in low:
                return rng[0], rng[1], t('lang.src_cv', ui, text=line.split('-')[-1].strip())
        lvl = level_of(low)
        if lvl:
            return lvl, lvl, t('lang.src_cv', ui, text=line)
    return '', '', ''


def countries_in(text):
    low = (text or '').lower()
    found = {name for name, pats in COUNTRIES.items() if any(re.search(p, low) for p in pats)}
    if re.search(r'\b(europe|european|eu)\b|європ|европ', low):
        found.add('__europe__')
    if re.search(r'worldwide|anywhere|any country|будь-як\w* країн|любой стран', low):
        found.add('__any__')
    return found


def my_place(profile, apply):
    country = (apply.get('country') or '').strip()
    city = (apply.get('city') or '').strip()
    if not country:
        parts = [x.strip() for x in (profile.get('location') or '').split(',') if x.strip()]
        country = parts[-1] if parts else ''
        city = city or (parts[0] if len(parts) > 1 else '')
    key = next(iter(countries_in(country) - {'__europe__', '__any__'}), '')
    return key, city


def money(text):
    """(числа, валюта, период) из строки вакансии."""
    low = (text or '').lower().replace(' ', ' ')
    cur = ''
    for code, pat in [('USD', r'\$|usd|dollar|долар|доллар'), ('EUR', r'€|\beur|euro|євро|евро'),
                      ('PLN', r'pln|zł|zloty|злот'), ('GBP', r'£|gbp'), ('UAH', r'грн|uah|₴'),
                      ('CHF', r'chf'), ('NOK', r'nok')]:
        if re.search(pat, low):
            cur = code
            break
    nums = []
    for raw, k in re.findall(r'(\d[\d\s.,]*\d|\d)\s*(k\b|к\b)?', low):
        digits = re.sub(r'[^\d]', '', raw)
        if digits:
            value = int(digits) * (1000 if k else 1)
            if value >= 100:
                nums.append(value)
    yearly = re.search(r'per year|annual|yearly|/ ?year|на рік|в год', low) or (nums and max(nums) >= 20000)
    return nums, cur, 'year' if yearly else 'month'


def _claim_verdict(claim, ui='ru'):
    status = (claim or {}).get('status')
    if status == 'ok':
        return {'verdict': 'ok', 'why': t('claim.ok', ui)}
    if status == 'no':
        return {'verdict': 'fail', 'why': t('claim.no', ui)}
    if status == 'partial':
        return {'verdict': 'check', 'why': t('claim.partial', ui)}
    return None


def _rng(low, high):
    return low.upper() if low == high else '%s–%s' % (low.upper(), high.upper())



# Семейства ролей: порядок важен — «QA Automation Engineer» это QA, хотя в нём есть «engineer»
ROLE_FAMILIES = [
    ('qa', r'\b(qa|quality|test|tester|testing|sdet)\b|тестувальник|тестировщик|тестуванн|тестирован'),
    ('devops', r'\b(devops|sre|site reliability|platform engineer|infrastructure engineer|cloud engineer)\b'),
    ('data', r'\b(data (scientist|engineer|analyst)|ml engineer|machine learning|analytics engineer|bi (developer|analyst))\b'),
    ('design', r'\b(designer|ux|ui/ux)\b|дизайнер'),
    ('product', r'\b(product manager|project manager|product owner|scrum master|delivery manager)\b|продакт|проджект'),
    ('support', r'\b(support|helpdesk|customer success)\b|підтримк|поддержк'),
    ('sales', r'\b(sales|account executive|business development|marketing|seo|smm)\b|маркетолог|продаж'),
    # голое «Engineer» не считаем чужой ролью: слишком неоднозначно
    ('dev', r'\b(developer|programmer|software engineer|backend|back-end|frontend|front-end|full[- ]?stack)\b'
            r'|\b(java|python|golang|ios|android|\.net|php|ruby|node(\.js)?|react|c\+\+|c#|rust|scala) (engineer|developer)\b'
            r'|розробник|разработчик|програміст|программист'),
]


def role_family(title):
    low = (title or '').lower()
    return next((fam for fam, pat in ROLE_FAMILIES if re.search(pat, low)), '')


def role_check(title, profile, ui='ru'):
    """Роль вакансии не из твоего семейства — это не «низкое совпадение», а другая работа."""
    mine = role_family(' '.join([profile.get('title', '')] + list(profile.get('title_variants', []) or [])))
    theirs = role_family(title)
    if not mine or not theirs or mine == theirs:
        return None
    return {'code': 'role', 'id': 'role-auto', 'label': t('lbl.role', ui), 'value': title, 'line': title,
            'expected': '', 'skills': [],
            'fit': {'verdict': 'fail', 'why': t('role.fail', ui, family=t('fam.' + theirs, ui), mine=t('fam.' + mine, ui))}}


def _years(ko, cv, ui):
    digits = re.findall(r'\d+', ko.get('expected') or ko.get('value') or '')
    if not digits:
        return {'verdict': 'check', 'why': t('years.unknown', ui)}
    need = int(digits[0])
    skills = ko.get('skills') or []
    jobs = cv.get('experience', [])
    if not skills:
        ok = dates.total_months(jobs) >= need * 12
        return {'verdict': 'ok' if ok else 'fail', 'why': t('years.total', ui, need=need, have=dates.total_years(jobs))}
    # Навыки в одной строке — обычно одна область («iOS, macOS, mobile — 2+ yrs»), а не
    # список, где каждый пункт обязателен. Поэтому: большинство навыков закрыто — ok;
    # что-то закрыто — check (стоит поправить CV); всё отмечено и везде меньше — fail.
    parts, met, short, unmarked = [], 0, 0, 0
    for label in skills:
        months, _ = dates.skill_months(jobs, label.split(' (')[0])
        if not months:
            unmarked += 1
            parts.append(t('years.unmarked', ui, label=label))
            continue
        if months >= need * 12:
            met += 1
        else:
            short += 1
        parts.append('%s — %s' % (label, dates.fmt(months)))
    if met and met * 2 >= len(skills):
        verdict = 'ok'
    elif met or unmarked:
        verdict = 'check'
    else:
        verdict = 'fail'
    return {'verdict': verdict, 'why': t('years.skill', ui, need=need, parts='; '.join(parts))}


def _salary(line, apply, ui):
    nums, cur, period = money(line)
    if not nums:
        return {'verdict': 'check', 'why': t('salary.unknown', ui)}
    top = max(nums)
    mine = re.sub(r'[^\d]', '', str(apply.get('salary_amount') or ''))
    if not mine:
        return {'verdict': 'check', 'why': t('salary.need_mine', ui)}
    mine = int(mine)
    my_cur = (apply.get('salary_currency') or 'EUR').upper()
    if (apply.get('salary_period') or 'month') != period:
        mine = mine * 12 if period == 'year' else round(mine / 12)
    if cur and cur != my_cur:
        return {'verdict': 'check', 'why': t('salary.currency', ui, cur=cur, mine=my_cur)}
    per = t('per.month' if period == 'month' else 'per.year', ui)
    fits = mine <= top
    return {'verdict': 'ok' if fits else 'fail',
            'why': t('salary.ok' if fits else 'salary.fail', ui, amount=mine, cur=my_cur, per=per, top=top)}


def _office(line, vacancy_text, profile, apply, ui):
    office = [l for l in (vacancy_text or '').split('\n') if re.search(r'office|офіс|офис', l, re.I)]
    where = countries_in(' '.join(office + [line]))
    mine, _ = my_place(profile, apply)
    hybrid = bool(re.search(r'hybrid|гібрид|гибрид', line, re.I))
    fmt = t('fmt.hybrid' if hybrid else 'fmt.office', ui)
    if not where - {'__europe__', '__any__'}:
        return {'verdict': 'check', 'why': t('office.unknown', ui, fmt=fmt)}
    if mine and mine in where:
        return {'verdict': 'ok', 'why': t('office.ok', ui, fmt=fmt)}
    shown = ', '.join(sorted(w for w in where if not w.startswith('__')))
    return {'verdict': 'check' if hybrid else 'fail', 'why': t('office.away', ui, fmt=fmt, where=shown, mine=mine or '?')}


_NAME_Q = re.compile(r'^(first|given|last|family|surname)( name)?$', re.I)
_AVAIL_Q = re.compile(
    r'^(available from|availability|start date|earliest start( date)?|when can you start)$', re.I)
_PLACE_Q = re.compile(r'^(location|current location|локация|город)$', re.I)


def plain_question(label):
    text = re.sub(r'\s*\(required\)\s*', ' ', label or '', flags=re.I)
    text = re.sub(r'\*+', '', text)
    return re.sub(r'\s+', ' ', text).strip(' -:')


def name_field(label):
    return bool(_NAME_Q.fullmatch(plain_question(label)))


def standing_answer(label, apply):
    """Ответ, который один на все анкеты: имя, город и available from.

    Зарплата сюда не входит — её сумма своя у каждой вакансии.
    """
    plain = plain_question(label)
    apply = apply or {}
    if _NAME_Q.fullmatch(plain):
        key = 'first_name' if re.match(r'^(first|given)\b', plain, re.I) else 'last_name'
        return (apply.get(key) or '').strip()
    if _AVAIL_Q.fullmatch(plain):
        return (apply.get('available_from') or '').strip()
    if _PLACE_Q.fullmatch(plain):
        city = (apply.get('city') or '').strip()
        country = (apply.get('country') or '').strip()
        if city and country:
            return '%s, %s' % (city, country)
        return city or country
    return ''


def _form_question(ko, claim, profile, apply, letter, ui):
    label = ko.get('line') or ''
    yesno = bool(re.search(r'\b(yes|no)\b', ko.get('value', ''), re.I))
    claim = claim or {}
    if re.search(r'cover letter', label, re.I):
        return {'verdict': 'ok', 'why': t('form.letter_ok', ui)} if (letter or '').strip() else \
            {'verdict': 'todo', 'why': t('form.letter_todo', ui)}
    if yesno and claim.get('status') in ('ok', 'no'):
        return {'verdict': 'ok', 'why': t('form.answer_yesno', ui, value='YES' if claim['status'] == 'ok' else 'NO')}
    if not yesno and (claim.get('english') or claim.get('answer')):
        return {'verdict': 'ok', 'why': t('form.answer_text', ui)}
    stood = standing_answer(label, apply)
    if stood and not yesno:
        return {'verdict': 'ok', 'why': t('form.answer_text', ui), 'suggest': stood}
    # «Are you based in the Netherlands?» — ответ прямо следует из твоей страны
    m = re.search(r'\b(based|located|living|reside)\b.*?\bin\b(.+)', label, re.I)
    if yesno and m:
        want = countries_in(m.group(2)) - {'__europe__', '__any__'}
        mine, _ = my_place(profile, apply)
        if want and mine:
            yes = mine in want
            return {'verdict': 'todo', 'why': t('form.suggest', ui, value='YES' if yes else 'NO', mine=mine),
                    'suggest': 'yes' if yes else 'no'}
    return {'verdict': 'todo', 'why': t('form.need', ui)}


def evaluate(ko, cv, profile, apply, claims=None, vacancy_text='', letter='', ui='ru'):
    claim = ((claims or {}).get('knockouts') or {}).get(ko['id'])
    code = 'years' if ko['code'].startswith('years') else ko['code'].rstrip('0123456789')
    line = ko.get('line') or ''
    if code == 'form_q':
        return _form_question(ko, claim, profile, apply, letter, ui)
    explicit = _claim_verdict(claim, ui)
    if explicit:
        return explicit
    if code == 'language':
        need = level_of(line)
        low, high, source = my_english(profile, apply, ui)
        if not need:
            return {'verdict': 'check', 'why': t('lang.no_level', ui)}
        if not low:
            return {'verdict': 'check', 'why': t('lang.no_mine', ui)}
        have = _rng(low, high)
        if CEFR.index(low) >= CEFR.index(need):
            return {'verdict': 'ok', 'why': t('lang.ok', ui, need=need.upper(), have=have, source=source)}
        if CEFR.index(high) >= CEFR.index(need):
            return {'verdict': 'check', 'why': t('lang.check', ui, need=need.upper(), have=have)}
        return {'verdict': 'fail', 'why': t('lang.fail', ui, need=need.upper(), have=have)}
    if code == 'years':
        return _years(ko, cv, ui)
    if code == 'salary':
        return _salary(line, apply, ui)
    if code == 'location_fixed':
        want = countries_in(line.split(':', 1)[-1] if ':' in line else line)
        mine, _ = my_place(profile, apply)
        if not want:
            return {'verdict': 'check', 'why': t('loc.unknown', ui)}
        if not mine:
            return {'verdict': 'check', 'why': t('loc.need_mine', ui)}
        if mine in want or '__any__' in want or ('__europe__' in want and mine in EUROPE):
            return {'verdict': 'ok', 'why': t('loc.ok', ui, mine=mine)}
        shown = ', '.join(sorted(w for w in want if not w.startswith('__'))) or t('loc.other', ui)
        return {'verdict': 'fail', 'why': t('loc.fail', ui, want=shown, mine=mine)}
    if code == 'onsite':
        return _office(line, vacancy_text, profile, apply, ui)
    if code == 'remote_ok':
        return {'verdict': 'ok', 'why': t('remote.ok', ui)}
    if code == 'degree':
        if re.search(r'equivalent|practical experience|або еквівалент|или эквивалент', (vacancy_text or line).lower()):
            return {'verdict': 'ok', 'why': t('degree.equiv', ui, years=dates.total_years(cv.get('experience', [])))}
        degrees = '; '.join(e.get('degree', '') for e in profile.get('education', []) if e.get('degree'))
        return {'verdict': 'check', 'why': t('degree.have', ui, degrees=degrees) if degrees else t('degree.none', ui)}
    key = 'why.' + code if code in ('permit', 'relocation', 'timezone', 'travel', 'military', 'photo') else 'why.generic'
    return {'verdict': 'check', 'why': t(key, ui)}


def evaluate_all(knockouts, cv, profile, apply, claims=None, vacancy_text='', letter='', ui='ru'):
    """Все условия с вердиктом; сначала то, что отсекает, потом вопросы без ответа."""
    order = {'fail': 0, 'todo': 1, 'check': 2, 'ok': 3}
    out = []
    for ko in knockouts:
        item = dict(ko)
        item['fit'] = evaluate(ko, cv, profile, apply, claims, vacancy_text, letter, ui)
        out.append(item)
    out.sort(key=lambda k: order.get(k['fit']['verdict'], 9))
    return out


# Ключевые условия: без твоего ответа или решения откликаться нельзя.
KEY_CODES = {'onsite', 'travel', 'relocation', 'permit', 'location_fixed', 'form_q', 'salary',
             'military', 'role', 'language', 'remote_ok'}
# Условия не обрезают оценку до одной цифры, а умножают её: так разница между CV видна
# всегда (базовое 68% и подогнанное 79% дают 46% и 54%, а не одинаковые 54%).
#   ✕ хоть одно условие       -> ×0.35 и не выше 34  (красная зона)
#   открыт ключевой пункт     -> ×0.68, каждый следующий ещё ×0.9  (оранжевая / жёлтая)
#   открыта только мелочь     -> ×0.88  (не выше салатовой)
F_FAIL, F_KEY, F_KEY_NEXT, F_MINOR, MAX_FAIL = 0.35, 0.68, 0.9, 0.88, 34


def _code(k):
    code = k.get('code') or ''
    return 'years' if code.startswith('years') else code.rstrip('0123456789')


def final_score(skills, conditions):
    """(score, capped, fails, open_items). capped = 'fail' | 'open' | 'minor' | ''.
    Потенциал — это сами навыки: столько будет, когда откроешь все пункты."""
    fails = sum(1 for k in conditions if k['fit']['verdict'] == 'fail')
    opened = [k for k in conditions if k['fit']['verdict'] in ('todo', 'check')]
    key = [k for k in opened if k['fit']['verdict'] == 'todo' or _code(k) in KEY_CODES]
    if fails:
        return min(round(skills * F_FAIL), MAX_FAIL), 'fail', fails, len(opened)
    if key:
        return round(skills * F_KEY * F_KEY_NEXT ** (len(key) - 1)), 'open', 0, len(key)
    if opened:
        return round(skills * F_MINOR), 'minor', 0, len(opened)
    return skills, '', 0, 0
