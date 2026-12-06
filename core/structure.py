"""Разбор вакансии без опоры на знакомые заголовки.

Почему так. Заголовки у каждого сайта и каждой компании свои («Essential Skills»,
«What you'll need to succeed», «Here's the deal», иногда их нет вовсе — сплошной
абзац). Словарь заголовков всегда будет отставать. Поэтому смысл каждой строки
определяется по ней самой, а заголовок — только подсказка:

1. Текст режется на блоки по СТРУКТУРЕ: короткая строка без точки, за которой идут
   строки, — заголовок блока, каким бы ни был его текст. Абзацы режутся на фразы.
2. Каждая строка (фраза) получает сигналы по словам внутри неё:
   must    — «must», «required», «5+ years», «experience with», «hands-on», «proven»…
   nice    — «nice to have», «is a plus», «preferred», «ideally», «familiarity with»…
   duty    — начинается с действия («Design…», «Writing…», «You will…»)
   benefit — зарплата, отпуск, страховка, спортзал, ноутбук…
   company — «we are», «our mission», «founded», «equal opportunity»…
3. Блок получает тип по знакомому заголовку (если узнали) или голосованием своих строк.
   Чтение сверху вниз: заголовок держит свои строки до следующего заголовка.
   «What you'll do» и «What we're looking for» — ключевое. «Nice to have» — только плюс.
   «Technical environment» и «Tech stack» — как устроена команда, не навыки кандидата.
   Строка с явным собственным сигналом («X is a plus») перевешивает тип блока,
   кроме стека, бенефитов и рассказа о компании.
4. Если явных требований не нашлось совсем, навыки из описания и обязанностей всё
   равно считаются требованиями — с пометкой inferred, а не «мало данных».

Языки: английский, украинский, русский, польский. Сигналы другого языка можно
добавить в языковой пакет data/lang/<код>.json, ключ "signals".
"""
import re

from . import lang as lg

BULLET = re.compile(r'^\s*([-*•·●▪◦‣■□✓✔➤►>]|\d{1,2}[.)])\s+')

SIGNALS = {
    'nice': [
        r"nice[- ]to[- ]have", r"(is|are|as|would be|will be) a (big |huge |strong )?(plus|bonus|advantage)",
        r"\bplus\s*:", r"\(plus\)", r"bonus points?", r"\bbonus if\b", r"\bpreferred\b", r"\bpreferably\b",
        r"\bideally\b", r"\badvantage(ous)?\b", r"\bdesirable\b", r"\bdesired\b", r"\bbeneficial\b",
        r"would be (great|nice|good|helpful)", r"good to have", r"familiarity with", r"exposure to",
        r"\boptional\b", r"\bnot required\b", r"\bany of the following\b",
        # uk / ru / pl
        r"буде плюсом", r"буде перевагою", r"перевагою буде", r"\bбажано\b", r"будет плюсом",
        r"будет преимуществом", r"\bжелательно\b", r"mile widzian", r"\batut(em)?\b", r"dodatkowym atutem",
    ],
    # «ideally / preferably» уточняют часть пункта («2+ years, ideally with mobile apps»),
    # но не делают обязательный пункт желательным
    'nice_weak': [
        r"\bideally\b", r"\bpreferably\b", r"familiarity with", r"exposure to", r"\bбажано\b", r"\bжелательно\b",
    ],
    'must': [
        r"\bmust\b", r"\brequired\b", r"\brequirements?\b", r"\bmandatory\b", r"\bessential\b",
        r"\bneed(ed)? to\b", r"you (have|bring|possess|are)\b", r"\bat least\b", r"\bminimum\b",
        r"\d+\s*\+?\s*(-\s*\d+\s*)?(years?|yrs)\b", r"experience (with|in|of|using|building|testing|working)",
        r"\bexperienced\b", r"\bstrong\b", r"\bsolid\b", r"\bproven\b", r"deep (knowledge|understanding)",
        r"hands[- ]on", r"\bproficien(t|cy)\b", r"\bexpert(ise)?\b", r"\bfluent\b", r"knowledge of",
        r"understanding of", r"ability to", r"background in", r"track record", r"\bdegree\b",
        r"\bskilled\b", r"familiar with", r"comfortable (with|writing|working)", r"\bknow your way\b",
        # uk / ru / pl
        r"досвід", r"знання", r"вміння", r"обов.язков", r"необхідн", r"\bопыт\w*", r"\bзнани\w+", r"умени\w+",
        r"обязательн", r"необходим", r"doświadczeni", r"znajomoś", r"umiejętnoś", r"wymagan",
    ],
    'duty': [
        r"^(you('ll| will)|responsible for|your (tasks|role|responsibilities|day)|in this role)",
        r"^(design|build|develop|lead|drive|own|write|writ|creat|maintain|collaborat|work|ensur|participat|"
        r"defin|test|execut|support|review|mentor|communicat|shap|elevat|uplift|improv|perform|analy[sz]|"
        r"plan|coordinat|implement|automat|investigat|report|monitor|manag|partner|contribut|establish|help|"
        r"run|deliver|identif|document|prepar|conduct|set up|track|triag|verif|validat|pair|take part|join)\w*\b",
        r"^(будеш|будете|ти будеш|розробля|тестува|писати|писать|тестировать|разрабатыва|будешь|"
        r"projektowani|testowani|tworzeni|będziesz)",
    ],
    'benefit': [
        r"\bsalary\b", r"\bcompensation\b", r"\bpay\s*:", r"\bvacation\b", r"\bholidays?\b", r"paid (time|leave)",
        r"\bpto\b", r"\binsurance\b", r"\bmedical\b", r"health ?care", r"\bdental\b", r"\bpension\b", r"\bgym\b",
        r"\bsport", r"\bsnacks?\b", r"\bbreakfast\b", r"\blunch\b", r"\bparking\b", r"\bequipment\b",
        r"\blaptop\b", r"\bmacbook\b", r"training budget", r"\ballowance\b", r"stock options", r"\bequity\b",
        r"\bwellbeing\b", r"well-being", r"parental leave", r"\bworkation\b", r"\bcafeteria\b", r"multisport",
        r"benefits?( package)?", r"relocation package", r"team (events|building)", r"we offer", r"\bperks\b",
        r"\bdiscounts?\b", r"\bpln\b|\beur\b|\busd\b|€|\$", r"days? off", r"flexible (hours|schedule|working)",
        r"зарплат", r"відпустк", r"медичн", r"страхуванн", r"отпуск", r"медицинск", r"страховк",
        r"wynagrodzeni", r"urlop", r"opieka medyczna", r"karta multisport", r"benefity",
    ],
    'company': [
        r"\bwe are\b", r"\bwe're\b", r"\bour (mission|culture|team|company|story|values|clients|customers)\b",
        r"\bfounded\b", r"offices? (worldwide|around|in \d+)", r"equal opportunit", r"\bdiversity\b",
        r"\binclusion\b", r"\bjoin us\b", r"\babout us\b", r"\bwho we are\b", r"\bmillion (users|people|customers)\b",
        r"ми —", r"наша компанія", r"мы —", r"наша компания", r"jesteśmy", r"nasza firma",
    ],
}

_COMPILED = {}


def _signals():
    if 'sig' not in _COMPILED:
        extra = {}
        for pack in lg.packs().values():
            for kind, words in (pack.get('signals') or {}).items():
                extra.setdefault(kind, []).extend(words)
        _COMPILED['sig'] = {k: re.compile('|'.join('(?:%s)' % p for p in v + extra.get(k, [])), re.I)
                            for k, v in SIGNALS.items()}
    return _COMPILED['sig']


def line_signals(line):
    s = line.strip()
    s = BULLET.sub('', s)
    low = s.lower()
    sig = _signals()
    found = {k for k, rx in sig.items() if rx.search(low)}
    if 'nice_weak' in found:
        found.add('nice')
        strong = re.sub(sig['nice_weak'].pattern, ' ', low, flags=re.I)
        if not sig['nice'].search(strong):
            found.add('_weak_only')
    elif 'nice' in found:
        # «…(experience with QA Sphere is a plus)» — плюс только в скобках, сам пункт обязательный
        outside = re.sub(r'\([^)]*\)', ' ', low)
        if not sig['nice'].search(outside):
            found.add('_weak_only')
    return found


def _is_heading(line, nxt, after_blank):
    """Заголовок по форме, а не по словам: короткая строка без точки в конце, не пункт
    списка, перед ней пустая строка, за ней есть текст. «Essential Skills», «Here's the
    deal», «Perks & stuff». Без пустой строки перед ней короткая строка — пункт списка
    (LinkedIn и Indeed отдают списки без маркеров, по строке на пункт)."""
    s = line.strip()
    if not s or not nxt or BULLET.match(line):
        return False
    # знакомый заголовок держит секцию и без пустой строки перед ним:
    # расширение отдаёт текст плотным блоком, «What you'll do» идёт сразу после абзаца
    # предложение с точкой в конце — пункт списка, даже если внутри есть «preferred» или «about»
    if _known_kind(s) and len(s) < 80 and len(s.split()) <= 8 and s[-1] not in '.!?':
        return True
    if s.endswith(':') and len(s) < 90:
        return True
    if not after_blank:
        return False
    words = s.split()
    if len(words) > 8 or len(s) > 70:
        return False
    if s[-1] in '.!?;,' or re.search(r'\d{2,}', s) and not s.isupper():
        return False
    return True


def _known_kind(title):
    """Знакомый заголовок (словарь и языковые пакеты) — сильная подсказка, но не условие."""
    from .vacancy import HEADINGS
    low = title.lower().rstrip(':').strip()
    # бенефиты первыми: «What you will get» иначе ловится как «you will» (обязанности)
    for kind, pattern in sorted(HEADINGS, key=lambda h: h[0] != 'benefits'):
        if re.search(pattern, low, re.I):
            return kind
    for kind, pattern in lg.headings():
        if pattern.search(low):
            return kind
    return None


KIND_OF_HEADING_SIGNAL = {'must': 'requirements', 'nice': 'nice', 'duty': 'responsibilities',
                          'benefit': 'benefits', 'company': 'company'}


def _sentences(paragraph):
    # длинный абзац — это несколько разных утверждений; режем на фразы
    if len(paragraph) < 160:
        return [paragraph]
    parts = re.split(r'(?<=[.!?;])\s+(?=[A-ZА-ЯІЇЄҐ0-9])', paragraph)
    return [p for p in parts if p.strip()]


_GLUED_HEAD = re.compile(
    r"(?m)^((?:[A-Z][A-Z0-9'&/]* ){1,8}[A-Z][A-Z0-9'&/]*)(?=\s+[A-Za-z])")
_WORD_GLUE = re.compile(r'\b(our|the|and|for|with|your|their)([A-Z][a-z]{2,})\b')


def peel_glued(text):
    """Заголовок капсом, прилипший к предложению, и слово, прилипшее к имени.

    «MAIN RESPONSIBILITIES At Bedrock» — это заголовок и текст, не одна строка.
    «ourAndroid» — пропущенный пробел, не название инструмента.
    """
    text = _WORD_GLUE.sub(r'\1 \2', text or '')
    return _GLUED_HEAD.sub(lambda m: m.group(1).rstrip() + '\n', text)


def blocks(text):
    lines = peel_glued(text).split('\n')
    out = []
    cur = {'title': '', 'lines': []}
    for i, line in enumerate(lines):
        nxt = next((l for l in lines[i + 1:] if l.strip()), '')
        after_blank = i == 0 or not lines[i - 1].strip()
        # сразу после заголовка без текста идёт его содержимое, а не новый заголовок
        # («Nice To Have» + пустая строка + «ISTQB certification»); исключение — подзаголовок
        # с двоеточием («Essential Skills» → «OUR SUCCESSFUL CANDIDATE WILL HAVE:»)
        if cur['title'] and not cur['lines'] and not line.strip().endswith(':'):
            after_blank = False
        if _is_heading(line, nxt, after_blank):
            if cur['lines'] or cur['title']:
                out.append(cur)
            cur = {'title': line.strip(), 'lines': []}
        elif line.strip():
            cur['lines'].extend(_sentences(line.strip()))
    if cur['lines'] or cur['title']:
        out.append(cur)
    return out


def _block_kind(block, sigs):
    known = _known_kind(block['title']) if block['title'] else None
    if known:
        return known, 'heading'
    # заголовок незнакомый: сначала его собственные слова («Essential Skills» -> must)
    if block['title']:
        own = line_signals(block['title'])
        for k in ('benefit', 'nice', 'must', 'company', 'duty'):
            if k in own:
                return KIND_OF_HEADING_SIGNAL[k], 'title-words'
    # потом голосование строк блока
    votes = {}
    for s in sigs:
        for k in s:
            if k in KIND_OF_HEADING_SIGNAL:
                votes[k] = votes.get(k, 0) + 1
    if not votes:
        return 'other', 'none'
    n = max(1, len(sigs))
    for k in ('benefit', 'nice', 'must', 'duty', 'company'):
        if votes.get(k, 0) / n >= 0.5:
            return KIND_OF_HEADING_SIGNAL[k], 'vote'
    best = max(votes, key=lambda k: votes[k])
    return KIND_OF_HEADING_SIGNAL[best], 'vote'


def classify(text):
    """-> {'requirements': [...строки], 'nice': [...], 'responsibilities': [...],
           'benefits': [...], 'company': [...], 'other': [...]}, plus 'blocks' для отладки."""
    out = {k: [] for k in ('requirements', 'nice', 'responsibilities', 'benefits', 'company', 'stack', 'other')}
    debug = []
    for b in blocks(text):
        sigs = [line_signals(l) for l in b['lines']]
        kind, why = _block_kind(b, sigs)
        debug.append({'title': b['title'], 'kind': kind, 'why': why, 'lines': len(b['lines'])})
        for line, s in zip(b['lines'], sigs):
            out[_line_bucket(kind, s)].append(line)
    out['blocks'] = debug
    return out


def _line_bucket(kind, s):
    # собственный сигнал строки сильнее блока: «X would be a plus» в списке требований — nice.
    # Но «…, ideally with Y» в списке требований остаётся требованием
    strong_nice = 'nice' in s and '_weak_only' not in s
    if kind == 'requirements' and 'nice' in s and not strong_nice:
        return 'requirements'
    if 'nice' in s:
        return 'nice'
    if kind in ('benefits', 'company', 'stack'):
        # рассказ о компании, бенефиты и стек команды — не навыки кандидата
        return kind
    if kind in ('requirements', 'nice'):
        # рассказ о компании или бенефит внутри блока требований — не требование
        if 'must' not in s and ('benefit' in s or 'company' in s):
            return 'benefits' if 'benefit' in s else 'company'
        return kind
    if kind == 'responsibilities':
        return 'requirements' if ('must' in s and 'duty' not in s) else 'responsibilities'
    # блок без явного типа (вступление, сплошной абзац): решает сама строка
    if 'benefit' in s and 'must' not in s:
        return 'benefits'
    if 'company' in s and 'must' not in s:
        return 'company'
    if 'must' in s and 'duty' not in s:
        return 'requirements'
    if 'duty' in s:
        return 'responsibilities'
    return 'other'


# ---------- термины вне словаря ----------
# Словарь не знает всех инструментов мира (WebdriverIO, Detox, k6…). Название продукта
# узнаётся по форме: CamelCase, точка или цифра внутри, «using/with Имя», «(or similar)».
# Одни заглавные буквы (PR, PO, DEV, SVOD, RTL) навыком не являются: это роль в созвоне,
# формат продукта или кусок заголовка.
_UNKNOWN_PATTERNS = [
    re.compile(r"\b[A-Z][a-z]+(?:[A-Z][a-z0-9]*|[A-Z]{2,})+\b"),          # WebdriverIO, BigQuery, GitLab
    re.compile(r"\b[A-Za-z][A-Za-z0-9]*(?:\.(?:js|io|net|ts|py))\b", re.I),  # Node.js, Socket.io
    re.compile(r"(?<![A-Za-z])\.NET\b|\b[A-Za-z]\+\+|\b[A-Z]#"),             # .NET, C++, C#
    re.compile(r"\b[a-z]+\d+[a-z]*\b|\b[A-Z][a-z]*\d+\b"),                   # k6, S3, Vue3
    re.compile(r"\b(?:using|with|via)\s+([A-Z][a-z]{3,20})\b"),              # with Squash, using Appium
    re.compile(r"\b([A-Z][\w.+#-]{1,30})\s*\((?:or|и|або|или)\s+(?:similar|аналог)", re.I),
]
_STOP = set('''a an and or the of for to in on with by at as is are be our we you your it its this that these those
it qa ui ux hr cv nl uk us eu en pl ua ru cet cest utc gmt am pm hq ceo cto cfo coo vp kpi okr okrs asap tbd faq
b2b b2c uop pln eur usd gbp chf nok sek dkk etc eg ie iii ii id ok a1 a2 b1 b2 c1 c2
new our yes no role team job company remote hybrid onsite full time part'''.split())

# Шаг найма, не требование к кандидату: «звонок с Natalia, our recruiter», тестовое, встреча с будущим руководителем.
_HIRING = re.compile(
    r'\b(our recruiter|recruitment process|hiring process|phone call with|short phone call|'
    r'test task at home|future leader|we arrange a|analy[sz]ing your application|'
    r'welcome to the \w+ team)\b',
    re.I)
_PERSON_TAIL = re.compile(
    r'\b([A-Z][a-z]{2,20})\b\s*,\s*(?:our|the)\s+(?:recruiter|manager|colleague|founder|partner)\b')


def hiring_step(line):
    """Строка про процесс отбора, а не про работу. Навыком и ожиданием роли не становится."""
    return bool(_HIRING.search(line or ''))


def reject_unknown(word, line):
    """Второе сито после шаблона. Имя человека в шаге найма — не инструмент."""
    if hiring_step(line):
        return bool(re.fullmatch(r'[A-Z][a-z]{2,20}', word or ''))
    return bool(_PERSON_TAIL.search(line or '') and _PERSON_TAIL.search(line).group(1) == word)


def unknown_terms(lines, known_aliases):
    """Названия инструментов/технологий из строк, которых нет в словаре."""
    found = {}
    for line in lines:
        s = BULLET.sub('', line.strip())
        if not s or (s.isupper() and len(s) > 12):   # строка капсом — это заголовок-крик, не список
            continue
        if hiring_step(s):
            continue
        for rx in _UNKNOWN_PATTERNS:
            for m in rx.finditer(s):
                word = (m.group(1) if m.groups() else m.group(0)).strip(' .,;:()')
                low = word.lower()
                if len(low) < 2 or low in _STOP or low.isdigit():
                    continue
                if re.fullmatch(r'[a-z]{2,8}', low) and word.isupper():
                    continue
                # «CD» из «CI/CD», «Studio» из «Android Studio» — часть уже известного термина
                inside = re.compile(r'(?<![a-z0-9])' + re.escape(low) + r'(?![a-z0-9])')
                if any(inside.search(a) for a in known_aliases):
                    continue
                if re.fullmatch(r'\d+\+?\s*(years?|yrs)?', low):
                    continue
                if reject_unknown(word, s):
                    continue
                found.setdefault(low, {'label': word, 'count': 0})
                found[low]['count'] += 1
    return found
