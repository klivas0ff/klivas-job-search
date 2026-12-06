"""Разбор вакансии: что требуется, что желательно и какие условия отсекают сразу."""
import re

from . import lang as lg
from . import normalize as nz
from . import structure as st
from . import terms as tm

HEADINGS = [
    # «nice» первым: «Preferred qualifications» иначе уходило в обязательные из-за «qualifications»
    ('nice', r"(would be a plus|nice[- ]to[- ]have|good to have|great to have|bonus points?|"
             r"plus(es)?:|\bpreferred\b|it would be great|additional (skills|experience|qualifications)|"
             r"mile widziane)"),
    # стек продукта и инфраструктуры, не навыки кандидата: «Our technical environment», «Tech stack»
    ('stack', r"(technical environment|tech(nical|nology)? stack|\bour stack\b|\bthe stack\b|"
              r"our technolog|technologies we use|technology we use|engineering environment|"
              r"our (backend|infrastructure|architecture)\b)"),
    ('requirements', r"(about you|requirements|qualifications|"
                     r"what we(?:'re| are)? look(?:ing)? for|what we expect|who you are|"
                     r"to perform well|we imagine that you|your profile|must have|"
                     r"skills and experience|what you(?:'ll| will) bring|"
                     r"essential (skills|requirements|experience)|key (skills|requirements|qualifications)|"
                     r"(ideal|successful) candidate|what you(?:'ll)? need|what we need|"
                     r"(minimum|basic|required) (qualifications|skills|experience)|"
                     r"business skills|personal skills|cross[- ]functional skills|"
                     r"^(you have|you bring|your skills|your experience)\b)"),
    ('responsibilities', r"(what you(?:'ll| will) do|responsibilities|your contribution|"
                         r"\byou will\b|the role|about the (job|role)|day to day|key tasks|"
                         r"your (mission|responsibilities))"),
    ('benefits', r"(what you will get|we offer|benefits|perks|why join|"
                 r"why you(?:'ll| will) (love|enjoy)|our culture|how to apply)"),
    ('company', r"(\babout us\b|\babout the company\b|\bwho we are\b|\blife at\b|"
                r"\bby the numbers\b|"
                r"^about (?!you\b|the role\b|the job\b|the position\b)[a-z0-9][\w .&/-]{0,40}$)"),
]

# Маркер блока с вопросами формы отклика: их дописывает расширение, сняв страницу
# отклика. Именно по ответам в форме, а не по резюме, работает автоотказ у
# Greenhouse, Ashby и Comeet — поэтому каждый такой вопрос идёт в отсекающие условия.
QUESTIONS_MARK = '===== Вопросы формы отклика (application form) ====='

KNOCKOUTS = [
    ('years', r'(\d+)\s*\+?\s*years?\s+of\s+(hands-on\s+)?(experience|professional)', 'Требуемый стаж'),
    ('years2', r'(\d+)\s*\+\s*years?', 'Требуемый стаж'),
    ('onsite', r'\b(on-?site|in[- ]office|hybrid|\d\s*days?\s+(a|per)\s+week\s+in\s+(the\s+)?office)\b', 'Формат работы'),
    ('remote_ok', r'\b(fully remote|remote[- ]first|100% remote|work from anywhere)\b', 'Формат работы (в плюс)'),
    ('relocation', r'\b(relocat\w+|willing to move)\b', 'Релокация'),
    ('permit', r'\b(work permit|work authoriz\w+|right to work|eligible to work|visa sponsorship|'
               r'no sponsorship|citizenship|security clearance|residence permit)\b', 'Разрешение на работу'),
    ('language', r'\b(english|german|french|norwegian|dutch|polish|spanish)\b[^.\n]{0,40}\b(b1|b2|c1|c2|fluent|native|proficien\w+)\b', 'Язык'),
    ('language2', r'\b(fluent|native|proficient)\s+(in\s+)?(english|german|french|norwegian|dutch|polish)\b', 'Язык'),
    ('degree', r"\b(bachelor|master'?s degree|degree in|computer science|university degree)\b", 'Образование'),
    ('salary', r'((\d{2,3}[.,\s]?\d{3})\s*(eur|usd|pln|chf|nok|gbp|€|\$)|salary range|compensation range)', 'Зарплата'),
    ('timezone', r'\b(time ?zone|overlap|cet|est|pst|working hours?.{0,20}(us|united states))\b', 'Часовой пояс'),
    ('travel', r'\b(travel\s+(up to|requirement)|business trips)\b', 'Командировки'),
    ('photo', r'\b(without a photo|no photo|cv without)\b', 'Требование к CV'),
    ('location_fixed', r'\b(must be (located|based) in|candidates? (must|should) (be|reside))\b', 'Локация'),
]


def split_sections(text):
    lines = text.split('\n')
    sections = []
    current = {'kind': 'other', 'title': '', 'lines': []}
    for line in lines:
        stripped = line.strip()
        low = stripped.lower().rstrip(':').strip()
        matched = None
        if stripped and len(stripped) < 90:
            for kind, pattern in HEADINGS:
                if re.search(pattern, low, re.I):
                    matched = kind
                    break
        # заголовки других языков: только в начале строки и в короткой строке, иначе
        # «задачі» или «навички» внутри обычного пункта списка сойдут за заголовок
        if not matched and stripped and len(stripped) < 60:
            for kind, pattern in lg.headings():
                if pattern.search(low):
                    matched = kind
                    break
        if matched:
            if current['lines']:
                sections.append(current)
            current = {'kind': matched, 'title': stripped, 'lines': []}
        else:
            current['lines'].append(line)
    if current['lines']:
        sections.append(current)
    for s in sections:
        s['text'] = '\n'.join(s['lines'])
    return sections


def _office_requirement(line):
    """«Офис» — ограничение, только если в этой строке требуют присутствие.

    «Удалённо или в офисе» и «питание в офисах» офисом не являются:
    первое даёт выбор, второе описывает бенефит.
    """
    low = (line or '').lower()
    if not re.search(r'офис|офіс|\boffice|on-?site|hybrid|гибрид|гібрид', low):
        return False
    if re.search(r'\d\s*(дн\w*|days?)\b', low) and re.search(r'офис|офіс|office', low):
        return True
    choice = re.search(
        r'(удал[её]н\w*|віддален\w*|remote|дистанц\w*).{0,70}(офис|офіс|office|hybrid|гибрид|гібрид)'
        r'|(офис|офіс|office|hybrid|гибрид|гібрид).{0,70}(удал[её]н\w*|віддален\w*|remote|дистанц\w*)'
        r'|на выбор|выбор\w{0,3}\s+формат|depending on (the |your )?(position|role)',
        low)
    if choice and not re.search(r'\b(only|только)\b.{0,24}(офис|офіс|office)', low):
        return False
    if re.search(
            r'питани|обед|кухн|дмс|страхов|психолог|оборудован|дизайн|мерч|тимбилдинг|'
            r'мероприят|компенс|обучен|бонус|реферальн|снек|кофе|парковк|спортзал',
            low) and not re.search(r'hybrid|гибрид|гібрид|on-?site|in[- ]office', low):
        return False
    if re.search(r'hybrid|гибрид\w*|гібрид\w*|on-?site|in[- ]office|office[- ]based', low):
        return True
    if re.search(
            r'(работа\w*|работать|нужно|необходимо|обязательн\w*|only|только).{0,30}(в|из)\s*(офис|офіс)'
            r'|from the office|in the office',
            low):
        return True
    core = re.sub(r'^[\s\-•*·–]+', '', low).strip(' .')
    if len(core) <= 40 and re.search(
            r'^(формат\w*|location|локация|work mode)?\W*(офис\w*|офіс\w*|office|on-?site)\b', core):
        return True
    return False


def find_knockouts(text):
    import hashlib
    out = []
    seen = set()
    for line in text.split('\n'):
        low = line.lower()
        for code, pattern, label in KNOCKOUTS + [k[:3] for k in lg.knockouts()]:
            m = re.search(pattern, low, re.I)
            if m:
                family_now = 'years' if code.startswith('years') else code.rstrip('0123456789')
                if family_now == 'onsite' and not _office_requirement(line):
                    continue
                # одно и то же условие в двух местах вакансии («Hybrid» в шапке и
                # «(Hybrid, full time)» в тексте) — это одно условие, а не два.
                # Стаж склеиваем по числу: «1+ рік», «1 year of experience» и «1+ years»
                # — одно требование на трёх языках разметки
                family = 'years' if code.startswith('years') else code.rstrip('0123456789')
                digits_found = re.findall(r'\d+', m.group(0))
                # стаж бывает общий («1 year of experience») и по навыку («API Testing —
                # 1+ years», «1+ рік у мануальному тестуванні»): это разные условия, и
                # сверять их надо с разным — с общим стажем или со стажем по навыку
                skills = []
                if family == 'years':
                    skills = [t['label'] for t in tm.find_in(nz.flat(line)).values()
                              if t['cat'] not in ('seniority', 'soft', 'edu', 'cert')]
                value_key = (digits_found[0], tuple(sorted(skills))) if family == 'years' and digits_found \
                    else re.sub(r'\s+', ' ', m.group(0).strip().lower())
                key = (family, value_key)
                line_key = (family, line.strip()[:80])
                if key in seen or line_key in seen:
                    continue
                seen.add(key)
                seen.add(line_key)
                digits = re.findall(r'\d+', m.group(0))
                value = m.group(0).strip()
                # у локации и языка сама фраза («candidates must be located in») без
                # страны или уровня ничего не говорит — показываем строку целиком
                if family in ('location_fixed', 'language') and len(line.strip()) <= 80:
                    value = line.strip().lstrip('-•*·– ').strip()
                if family == 'years' and skills and digits_found:
                    value = '%s — %s+ yrs' % (', '.join(skills), digits_found[0])
                out.append({'code': code, 'label': label,
                            'id': code + '-' + hashlib.md5(line.strip()[:60].encode()).hexdigest()[:6],
                            'value': value, 'line': line.strip()[:220],
                            'expected': digits[0] if digits and code.startswith('years') else '',
                            'skills': skills})
    priority = {'permit': 0, 'onsite': 1, 'location_fixed': 2, 'military': 2, 'years': 3, 'years2': 4,
                'language': 5, 'language2': 6, 'degree': 7, 'salary': 8}
    return sorted(out, key=lambda k: priority.get(k['code'], 99))


JUNK_QUESTION = re.compile(r'^(search( by| for| jobs)?\b|describe the job|type to search|'
                          r'what are you looking for|поиск|пошук|szukaj)', re.I)
# подпись варианта («Yes») и чекбоксы интерфейса Djinni — не вопросы рекрутера
FORM_CHROME = re.compile(
    r'^(yes|no|да|нет|так|ні|nie|tak)$'
    r'|^save (this )?(message|cv|resume)\b'
    r'|^save message as a template\b'
    r'|^(зберегти|сохранить) ',
    re.I)


def form_chrome(label):
    return bool(FORM_CHROME.search((label or '').strip()))


def form_questions(text):
    """Вопросы формы отклика как отсекающие условия: каждый вопрос анкеты — условие."""
    import hashlib
    at = text.find(QUESTIONS_MARK)
    if at < 0:
        return []
    out = []
    for line in text[at + len(QUESTIONS_MARK):].split('\n'):
        s = line.strip()
        if not s or s.startswith('Источник:') or s.startswith('Поля формы'):
            continue
        if not (s.startswith('* ') or s.startswith('- ')):
            continue
        required = s.startswith('* ')
        body = s[2:].strip()
        options = ''
        m = re.search(r'\[([^\]]+)\]\s*$', body)
        if m:
            options = m.group(1).strip()
            body = body[:m.start()].strip()
        # поле поиска сайта (LinkedIn «Search by title, skill, or company») — не вопрос
        # анкеты; так оно попадало в уже сохранённые вакансии, отсеиваем и при чтении
        if not body or JUNK_QUESTION.search(body) or form_chrome(body):
            continue
        out.append({'code': 'form_q', 'label': 'Вопрос анкеты' + ('' if required else ' (необязательный)'),
                    'id': 'formq-' + hashlib.md5(body[:60].encode()).hexdigest()[:6],
                    # «необязательный» уже в подписи — в значении не повторяем
                    'value': options,
                    'line': body[:220], 'expected': '', 'required': required})
    return out


def guess_title(text):
    for line in text.split('\n'):
        s = line.strip()
        if s:
            return s[:120]
    return 'Вакансия'


_GREETING = re.compile(
    r'^(привет|здравствуй\w*|добр\w+|hello|hi|hey|вітаю|доброго)\b', re.I)
_LABEL_COMPANY = re.compile(
    r'^(?:company|employer|компани[яію]|компанія)\s*[:\-–—]\s*(.+)$', re.I)
_LABEL_ROLE = re.compile(
    r'^(?:role|position|title|вакансия|роль|позиция|посада)\s*[:\-–—]\s*(.+)$', re.I)
_ROLE_WORD = re.compile(
    r'\b(qa|qe|sdet|quality assurance|tester|engineer|developer|lead|manager|analyst|'
    r'designer|тестиров\w*|тестуваль\w*|інженер|инженер)\b', re.I)
_ROLE_PHRASE = re.compile(
    r'(?:роль|позици[юя]|ваканси[юя]|посаду|position|role)[ \t]+([^.\n]{3,80})', re.I)
_COMPANY_PHRASE = re.compile(
    r'(?:[Вв] компании|[Уу] компанії|[Вв] компанії|[Уу] нас в|\b[Aa]t)[ \t]+'
    r"([A-ZА-ЯЁ][\w.&'+-]*(?:[ \t]+[A-ZА-ЯЁ][\w.&'+-]*){0,3})")
_PLACE_LINE = re.compile(
    r'\b(hybrid|remote|office|work model|location|based|gdynia|gdańsk|gdansk|warszawa|warsaw|'
    r'kraków|krakow|wrocław|wroclaw|poznań|poznan)\b', re.I)
_META_LINE = re.compile(
    r'^(https?://|salary|зарплат|work model|location|why choose|project\b|requirements?\b)', re.I)
_NOT_NAME = re.compile(
    r'^(we|the|and|our|for|with|this|that|нужен|нужно|нужна|requirements|требования|english|remote)$', re.I)
_NOT_COMPANY = re.compile(
    r'^(qa|qe|team|role|the|engineer|tester|senior|junior|manual)$', re.I)
_TITLE_SKIP = re.compile(
    r'\b(открыт\w*|роль|role|position|looking|ищем|нужен|we are|we\'re)\b', re.I)
_NOT_ROLE = re.compile(
    r'^(нужен|нужно|нужна|need|we|ищем|looking|requirements|требования)\b', re.I)
_BOARDS = {
    'notion', 'linkedin', 'greenhouse', 'lever', 'workable', 'ashby', 'ashbyhq',
    'djinni', 'dou', 'indeed', 'glassdoor', 'wellfound', 'otta', 'recruitee', 'comeet',
    'smartrecruiters', 'bamboohr', 'teamtailor', 'app', 'jobs', 'ingame', 'ingamejob',
    'reed', 'xing', 'hitmarker', 'remotive', 'arbeitnow', 'justjoin', 'nofluffjobs',
    'cyprus work', 'jobs ch', 'meteojob', 'jobware', 'pracuj', 'stepstone', 'totaljobs',
    'himalayas', 'jobindex', 'screenloop',
}
_BOARD_WORD = re.compile(r'\b(job|jobs|careers|board)\b', re.I)


def is_board(name):
    raw = (name or '').strip().lower()
    if raw in _BOARDS:
        return True
    bare = _BOARD_WORD.sub(' ', raw)
    bare = re.sub(r'[^a-z0-9]+', ' ', bare)
    bare = re.sub(r'\s+', ' ', bare).strip()
    return bare in _BOARDS
def _bad_employer(name):
    word = (name or '').strip()
    return (not word or is_board(word) or word.lower() == 'company'
            or bool(_NOT_NAME.match(word)) or bool(_NOT_COMPANY.match(word)))


_PAREN_IS = re.compile(
    r'(?m)^([A-Z][A-Za-z0-9.&+-]{1,40})(?:\s*\([^)\n]{1,60}\))?\s+is an?\b')
_HEAD_FIRM = re.compile(
    r'(?m)^([A-Z][\w.&\'+-]{1,40}(?:[ \t]+[A-Z][\w.&\'+-]{1,40}){0,2})\s+[·•]\s+\S')
_ABOUT_NAME = re.compile(
    r'(?m)^(?:#+\s*)?(?:about|life at)\s+([A-Z][\w.&+-]{1,40})\s*$')
_NAME_IS = re.compile(
    r'(?m)^([A-Z][A-Za-z0-9.&+-]{1,30})\s+is an?\b')


def _title_line(lines):
    """Первая короткая строка с названием роли. Предложение «открыта роль …» сюда не берём."""
    for line in lines[:4]:
        if len(line) > 70 or len(line.split()) > 12 or line.endswith(':'):
            continue
        if _GREETING.match(line) or _NOT_ROLE.match(line) or _TITLE_SKIP.search(line):
            continue
        if _ROLE_WORD.search(line):
            return _clip_name(line)
    return ''


def strip_work_mode(value):
    """«Fully Remote», «hybrid», «full-time» — формат работы, не часть названия роли."""
    role = value or ''
    pattern = re.compile(
        r'(?:^|[\s,|/()\-–—]+)(?:fully[\s\-]+remote|remote[\s\-]+first|'
        r'full[\s\-]+time|part[\s\-]+time|fully|remote|hybrid|on[\s\-]?site|onsite)\b',
        re.I)
    for _ in range(4):
        nxt = pattern.sub(' ', role)
        nxt = re.sub(r'\s{2,}', ' ', nxt).strip(' -–—,/|()')
        if nxt == role.strip():
            break
        role = nxt
    return role.strip()


def _clip_name(value, limit=80):
    words = re.sub(r'\s+', ' ', (value or '').strip(' .,-–—:')).split()
    kept = []
    for i, word in enumerate(words):
        if i and _NOT_NAME.match(word):
            break
        kept.append(word)
    return ' '.join(kept)[:limit].strip()


def employer_name(text, hinted=''):
    """Имя работодателя из текста. Notion, LinkedIn, InGame Job и другие доски — не компания."""
    hinted = (hinted or '').strip()
    if hinted and not _bad_employer(hinted):
        return hinted
    body = text or ''
    for line in body.splitlines()[:8]:
        head = _HEAD_FIRM.match(line.strip())
        if head and not _bad_employer(head.group(1)):
            return head.group(1).strip()
    titled = re.search(
        r'\|\s*([A-Z][\w.&+-]{1,40}(?:\s+[A-Z][\w.&+-]{1,40}){0,2})\s+\d{1,2}[-./]\d{1,2}[-./]\d{2,4}',
        body)
    if titled and not _bad_employer(titled.group(1)):
        return titled.group(1).strip()
    for pattern in (_PAREN_IS, _ABOUT_NAME, _NAME_IS):
        for found in pattern.finditer(body):
            if not _bad_employer(found.group(1)):
                return found.group(1).strip()
    dashed = re.search(r'(?m)^([A-Z][A-Za-z0-9.&+-]{1,40})\s+[—–-]\s+\S', body)
    if dashed and not _bad_employer(dashed.group(1)):
        return dashed.group(1).strip()
    return '' if _bad_employer(hinted) else hinted


def guess_header(text):
    """Компания и роль из вставленного текста, когда страницы вакансии нет."""
    lines = [ln.strip() for ln in (text or '').splitlines() if ln.strip()]
    company, role = '', ''
    for line in lines[:15]:
        labeled = _LABEL_COMPANY.match(line)
        if labeled and not company:
            company = _clip_name(labeled.group(1), 60)
        labeled = _LABEL_ROLE.match(line)
        if labeled and not role:
            role = _clip_name(labeled.group(1))
    head = '\n'.join(lines[:12])
    if not company:
        for line in lines[:8]:
            if _META_LINE.match(line) or _PLACE_LINE.search(line) or len(line) > 48:
                continue
            if _ROLE_WORD.search(line) or _GREETING.match(line) or _NOT_ROLE.match(line):
                continue
            if re.match(r'^[\W\d]+$', line):
                continue
            company = _clip_name(line, 60)
            break
    if not company:
        found = _COMPANY_PHRASE.search(head)
        if found and not _NOT_COMPANY.match(found.group(1)) and not _PLACE_LINE.search(found.group(0)):
            company = _clip_name(found.group(1), 60)
    if not role:
        role = _title_line(lines)
    if not role:
        found = _ROLE_PHRASE.search(head)
        if found and _ROLE_WORD.search(found.group(1)):
            role = _clip_name(found.group(1))
    if not role:
        for line in lines[:8]:
            if _GREETING.match(line) or _NOT_ROLE.match(line) or len(line) > 60:
                continue
            if _ROLE_WORD.search(line):
                role = _clip_name(line)
                break
    if role and not company:
        at = re.search(r'\s+(?:at|@)\s+(.+)$', role, re.I)
        if at:
            company = _clip_name(at.group(1), 60)
            role = _clip_name(role[:at.start()])
    if company and role:
        role = _clip_name(re.sub(
            r'\s+(?:в|у|at|@)\s+' + re.escape(company) + r'$', '', role, flags=re.I))
    named = employer_name(text or '', '' if _bad_employer(company) else company)
    if named:
        company = named
    role = strip_work_mode(role)
    return {'company': company or 'Без компании', 'role': role or 'Роль'}


def _unknown_entries(lines, already, header=''):
    """Инструменты вне словаря -> записи в формате tm.find_in (id 'x:<имя>').
    Слова из шапки (название роли и компании: «GN», «PDF Expert») — не инструменты."""
    known = set(w.lower() for w in re.findall(r"[\w.+#-]+", header))
    for term in tm.load_terms():
        known.update(a.strip().lower() for a in term['aliases'])
        known.add(term['label'].lower())
    for t in already.values():
        known.update(a.strip().lower() for a in t['matched_aliases'])
    out = {}
    for low, info in st.unknown_terms(lines, known).items():
        out['x:' + low] = {'id': 'x:' + low, 'label': info['label'], 'cat': 'unknown',
                           'matched_aliases': [low], 'count': info['count'], 'langs': ['en'], 'unknown': True}
    return out


_EXPECT_SKIP = re.compile(
    r'^(at |as a |you.?ll\b|what |about |main |life at |business skills|personal skills|cross-)',
    re.I)


def _bind_phrases(terms, lines):
    """Фраза вакансии, в которой встретился навык. В Skills уходит короткое имя, не фраза."""
    for term in terms.values():
        aliases = [a.strip() for a in (term.get('matched_aliases') or []) if len(a.strip()) >= 3]
        hits = []
        for line in lines:
            low = line.lower()
            if any(re.search(r'(?<![a-z0-9])' + re.escape(a.lower()) + r'(?![a-z0-9])', low)
                   for a in aliases):
                hits.append(re.sub(r'\s+', ' ', line).strip().lstrip('•*-–— ').strip())
        if hits:
            hits.sort(key=len)
            term['phrase'] = hits[0][:240]


def _expectations(lines, terms):
    """Строки роли, в которых нет навыка: созвоны, ревью, «участвуй». В Skills не пишутся."""
    used = set()
    for term in terms.values():
        phrase = (term.get('phrase') or '').strip().lower().rstrip('.')
        if phrase:
            used.add(phrase)
    out = []
    seen = set()
    for line in lines:
        s = re.sub(r'\s+', ' ', line).strip(' -•*')
        if len(s) < 12 or len(s) > 180 or s.endswith(':') or _EXPECT_SKIP.match(s):
            continue
        if st.hiring_step(s):
            continue
        key = s.lower().rstrip('.')
        if key in used or key in seen or tm.find_in(nz.flat(s)):
            continue
        seen.add(key)
        out.append(s.rstrip('.'))
    return out[:14]


def analyze(raw_text):
    text = st.peel_glued(nz.normalize(raw_text))
    sections = split_sections(text)
    # блок вопросов анкеты разбирается отдельно (form_questions), в требования он не идёт
    body = text.split(QUESTIONS_MARK)[0]
    parts = st.classify(body)

    # «что будешь делать» и «что мы ждём» — ключевое. Стек, бенефиты и рассказ о компании
    # навыками не считаются: Kotlin в «technical environment» — архитектура, не требование к QA
    must_lines = parts['requirements'] + parts['responsibilities']
    must = tm.find_in(nz.flat('\n'.join(must_lines)))
    nice = tm.find_in(nz.flat('\n'.join(parts['nice'])))
    context = tm.find_in(nz.flat('\n'.join(parts['other'])))

    # must побеждает nice, nice побеждает context
    for tid in list(nice):
        if tid in must:
            nice.pop(tid)
    for tid in list(context):
        if tid in must or tid in nice:
            context.pop(tid)

    # названия инструментов, которых нет в словаре — тоже требования (WebdriverIO, Detox, k6)
    seen = dict(must, **nice, **context)
    # шапка и рассказ о компании: имена оттуда («GN», «PDF Expert») — не инструменты
    header = '\n'.join([l for l in body.split('\n') if l.strip()][:3]
                       + parts['company'] + parts['benefits'] + parts['stack'])
    for tid, t in _unknown_entries(must_lines, seen, header).items():
        must.setdefault(tid, t)
    seen.update(must)
    for tid, t in _unknown_entries(parts['nice'], seen, header).items():
        nice.setdefault(tid, t)

    _bind_phrases(must, must_lines)
    _bind_phrases(nice, parts['nice'])
    _bind_phrases(context, parts['other'])
    # словарь и шаблон уже отработали. Здесь отсекается то, что по фразе не навык:
    # имя рекрутера, шаг найма. Инструмент в обычной строке требования остаётся.
    for bucket in (must, nice, context):
        for tid, term in list(bucket.items()):
            if term.get('unknown') and st.reject_unknown(term.get('label') or '', term.get('phrase') or ''):
                bucket.pop(tid)
    expectations = _expectations(must_lines, dict(must, **nice))

    # требования нигде явно не выделены (сплошной текст) — навыки из описания всё равно
    # и есть требования. Честно помечаем: «выведено из описания», а не «мало данных»
    inferred = False
    if not must and len(context) >= 3:
        must, context, inferred = context, {}, True

    knockouts = form_questions(text) + find_knockouts(text)

    # Уровень роли, диплом и сертификат — не навык, который отмечают по компаниям.
    # «Senior QA Manager» — это название позиции, а не опыт «Senior» в StellarTech.
    for bucket in (must, nice, context):
        for tid in [k for k, t in bucket.items() if t.get('cat') in ('seniority', 'edu', 'cert')]:
            bucket.pop(tid)

    return {
        'title': guess_title(text),
        'lang': lg.detect(text),
        'knockouts': knockouts,
        'must': must,
        'nice': nice,
        'context': context,
        'inferred': inferred,
        'expectations': expectations,
        'sections': [{'kind': s['kind'], 'title': s['title']} for s in sections],
        'blocks': parts['blocks'],
        'text': text,
    }
