"""Проверка CV глазами парсера: что машина реально вытащит из файла.

Каждая находка — это то, что МЫ здесь чиним, а ATS работодателя, скорее всего, нет.
"""
import re

from . import normalize as nz
from . import terms as tm

SECTIONS = {
    'contact': ['contact', 'contact information', 'contacts'],
    'summary': ['summary', 'profile', 'about me', 'professional summary', 'objective'],
    'experience': ['experience', 'work experience', 'professional experience', 'employment history', 'employment'],
    'skills': ['skills', 'technical skills', 'top skills', 'core skills', 'key skills', 'tools'],
    'education': ['education'],
    'certifications': ['certifications', 'certificates', 'licenses & certifications'],
    'languages': ['languages'],
}
EMAIL_RE = re.compile(r'[\w.+-]+@[\w-]+\.[a-z]{2,}', re.I)
PHONE_RE = re.compile(r'(\+\d[\d\s()-]{7,}\d)')
LINKEDIN_RE = re.compile(r'(linkedin\.com/in/[\w-]+)', re.I)
SEVERITY_COST = {'critical': 15, 'warn': 7, 'info': 2}


def _issue(issues, severity, code, message, evidence='', fix=''):
    issues.append({'severity': severity, 'code': code, 'message': message,
                   'evidence': evidence, 'fix': fix})


def check(raw_text, pages=None):
    issues = []
    lines = [ln.rstrip() for ln in raw_text.split('\n')]
    text_norm = nz.normalize(raw_text)
    flat = nz.flat(raw_text)

    # --- 1. Целостность извлечения: разорванные email/URL --------------------
    for kind, tail, nxt in nz.find_broken_wraps(raw_text):
        _issue(issues, 'critical', 'broken_' + kind,
               'Разорван переносом строки: ' + kind + '. Парсер видит обрезанное значение.',
               '...' + tail + ' ⏎ ' + nxt,
               'Держать контакты одной строкой в одной колонке.')

    # --- 2. Кириллица внутри латинских слов ---------------------------------
    homoglyphs = nz.find_homoglyph_words(raw_text)
    if homoglyphs:
        _issue(issues, 'critical', 'homoglyphs',
               'Кириллические буквы внутри английских слов — для поиска этих слов не существует.',
               ', '.join(homoglyphs[:6]),
               'Перенабрать эти слова латиницей.')

    # --- 3. Символы, ломающие точное совпадение -----------------------------
    odd = nz.find_odd_chars(raw_text)
    if odd:
        shown = ', '.join('%s (%dx)' % (repr(c), n) for c, n in sorted(odd.items(), key=lambda kv: -kv[1])[:5])
        _issue(issues, 'warn', 'odd_chars',
               'Нестандартные символы: длинные тире, неразрывные дефисы, вертикальные линии.',
               shown, 'Заменить на обычные "-", "|", пробелы.')

    # --- 4. Контакты ---------------------------------------------------------
    emails_raw = EMAIL_RE.findall(raw_text)
    emails_fixed = EMAIL_RE.findall(text_norm)
    if not emails_raw and emails_fixed:
        _issue(issues, 'critical', 'email_unreadable',
               'Email не вычитывается из файла как есть — читается только после починки переносов.',
               'после починки: ' + emails_fixed[0],
               'Email одной строкой, без переноса.')
    elif not emails_fixed:
        _issue(issues, 'critical', 'email_missing', 'Email не найден в тексте вообще.', '', 'Добавить email отдельной строкой.')
    if not PHONE_RE.search(text_norm):
        _issue(issues, 'warn', 'phone_missing', 'Телефон не распознан.', '', 'Формат +48 XXX XXX XXX.')
    if not LINKEDIN_RE.search(nz.flat(text_norm)):
        _issue(issues, 'warn', 'linkedin_missing',
               'Ссылка на LinkedIn не собирается в валидный вид.', '', 'Писать полный URL одной строкой.')

    # --- 5. Секции -----------------------------------------------------------
    found_sections = {}
    for key, variants in SECTIONS.items():
        state = 'missing'
        evidence = ''
        for ln in lines:
            low = ln.strip().lower().rstrip(':')
            if low in variants:
                state, evidence = 'standalone', ln.strip()
                break
        if state == 'missing':
            for ln in lines:
                low = ln.strip().lower()
                for v in variants:
                    if re.search(r'(?<![a-z])' + re.escape(v) + r'(?![a-z])', low) and len(low.split()) > len(v.split()) + 2:
                        state, evidence = 'glued', ln.strip()
                        break
                if state == 'glued':
                    break
        found_sections[key] = {'state': state, 'evidence': evidence}
        if state == 'missing' and key in ('summary', 'experience', 'education', 'skills'):
            _issue(issues, 'critical', 'section_missing_' + key,
                   'Секция "%s" не найдена как заголовок.' % key, '',
                   'Добавить отдельной строкой стандартный заголовок.')
        elif state == 'glued':
            _issue(issues, 'critical', 'section_glued_' + key,
                   'Заголовок "%s" слипся с чужим текстом — парсер не видит начало секции.' % key,
                   evidence[:90], 'Заголовок должен стоять на отдельной строке в одну колонку.')

    # --- 6. Признак многоколоночной вёрстки ---------------------------------
    glued = sum(1 for s in found_sections.values() if s['state'] == 'glued')
    broken = sum(1 for i in issues if i['code'].startswith('broken_'))
    if glued + broken >= 2:
        _issue(issues, 'critical', 'multicolumn',
               'Похоже на вёрстку в две колонки: текст из боковой панели перемешан с основным.',
               '%d слипшихся заголовка, %d разорванных контакта' % (glued, broken),
               'Пересобрать CV в одну колонку.')

    # --- 7. Сокращения, которые не матчатся ---------------------------------
    if re.search(r'(?<![a-z])sr\.?(?![a-z])', flat) and not re.search(r'(?<![a-z])senior(?![a-z])', flat):
        _issue(issues, 'critical', 'abbrev_sr',
               'В CV есть "Sr.", но нет слова "Senior" — поиск по "Senior" не находит ничего.',
               'Sr. QA Engineer', 'Писать "Senior QA Engineer" полностью.')
    for short, full in (('qc', 'quality control'), ('ba', 'business analyst'), ('pm', 'project manager')):
        if re.search(r'(?<![a-z])' + short + r'(?![a-z])', flat) and full not in flat:
            _issue(issues, 'info', 'abbrev_' + short,
                   'Сокращение "%s" без расшифровки "%s".' % (short.upper(), full), '',
                   'Дать оба варианта хотя бы один раз.')

    # --- 8. Объём -------------------------------------------------------------
    words = len(flat.split())
    if pages and pages > 2:
        _issue(issues, 'warn', 'too_long', 'CV на %d страницы — рекрутеры и скрининг рассчитаны на 1–2.' % pages,
               '', 'Сжать до 2 страниц, старый опыт — одной строкой.')
    if words < 250:
        _issue(issues, 'warn', 'too_short', 'Слишком мало текста (%d слов) — мало шансов попасть по ключевым словам.' % words, '', '')

    # --- 9. Плотность ключевых слов -------------------------------------------
    found_terms = tm.find_in(flat)
    tools = [t for t in found_terms.values() if t['cat'] in ('tool', 'automation', 'lang', 'devops', 'tech')]
    if len(tools) < 12:
        _issue(issues, 'warn', 'few_tools',
               'В CV распознано мало инструментов и технологий (%d).' % len(tools),
               ', '.join(sorted(t['label'] for t in tools)) or '—',
               'Добавить блок Skills с реальными инструментами.')

    # --- 10. Нелатинские вкрапления ------------------------------------------
    cyr_words = [w for w in re.findall(r'\S+', text_norm) if re.search(r'[Ѐ-ӿ]', w)]
    if cyr_words:
        _issue(issues, 'warn', 'cyrillic_words',
               'В англоязычном CV остались слова кириллицей.', ', '.join(sorted(set(cyr_words))[:5]),
               'Перевести на английский.')

    score = 100
    for i in issues:
        score -= SEVERITY_COST.get(i['severity'], 3)
    score = max(0, min(100, score))

    return {
        'parse_score': score,
        'pages': pages,
        'words': words,
        'issues': sorted(issues, key=lambda i: {'critical': 0, 'warn': 1, 'info': 2}[i['severity']]),
        'sections': found_sections,
        'terms_found': found_terms,
        'emails': emails_fixed,
    }
