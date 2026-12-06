"""Чтение вакансии по правилам из ТЗ.

Это запасной разбор, когда модели нет или её JSON не проходит проверку.
Слабые фразы вроде «work closely» и «flexible hours» формат работы не доказывают.
Postman, SQL, API и Git сами по себе не означают обязательную автоматизацию.
"""

import re

from core.intel.schema import validate

RULES_VERSION = 'intel-rules-5'
_PLACES = (
    ('poland', re.compile(r'\b(poland|polska|warsaw|warszawa|krak[oó]w|cracow|wroc[lł]aw)\b', re.I)),
    ('eu', re.compile(r'\b(eu|eea|european union)\b', re.I)),
    ('emea', re.compile(r'\bemea\b', re.I)),
    ('europe', re.compile(r'\beurope\b', re.I)),
    ('uk', re.compile(r'\b(uk|u\.k\.|united kingdom|great britain|england|london)\b', re.I)),
    ('germany', re.compile(r'\b(germany|berlin|munich|münchen)\b', re.I)),
    ('netherlands', re.compile(r'\b(netherlands|holland|amsterdam)\b', re.I)),
    ('israel', re.compile(r'\b(israel|tel aviv)\b', re.I)),
    ('singapore', re.compile(r'\bsingapore\b', re.I)),
    ('usa', re.compile(r'\b(usa|u\.s\.a\.?|u\.s\.|united states|new york|san francisco|seattle|austin|boston)\b', re.I)),
    ('canada', re.compile(r'\b(canada|toronto|vancouver|montr[eé]al|ottawa|calgary)\b', re.I)),
    ('australia', re.compile(r'\b(australia|sydney|melbourne|brisbane)\b', re.I)),
    ('new_zealand', re.compile(r'\b(new zealand|auckland|wellington)\b', re.I)),
    ('india', re.compile(r'\b(india|bangalore|bengaluru|hyderabad|pune|mumbai)\b', re.I)),
    ('mexico', re.compile(r'\b(mexico|mexico city)\b', re.I)),
    ('brazil', re.compile(r'\b(brazil|brasil|são paulo|sao paulo)\b', re.I)),
    ('japan', re.compile(r'\b(japan|tokyo)\b', re.I)),
    ('korea', re.compile(r'\b(south korea|seoul)\b', re.I)),
    ('china', re.compile(r'\b(china|shanghai|beijing)\b', re.I)),
    ('philippines', re.compile(r'\b(philippines|manila)\b', re.I)),
    ('south_africa', re.compile(r'\b(south africa|cape town|johannesburg)\b', re.I)),
    ('uae', re.compile(r'\b(uae|u\.a\.e\.|united arab emirates|dubai|abu dhabi)\b', re.I)),
    ('switzerland', re.compile(r'\b(switzerland|zurich|zürich|geneva)\b', re.I)),
)
_IN_POLAND = {'poland', 'eu', 'emea', 'europe'}
_CUE = re.compile(
    r'\b(only|must|required|resident|reside|residency|based|located|within|'
    r'authorization|authorisation|authorized|authorised|citizens?|citizenship|'
    r'eligible|eligibility|permit|visa|sponsorship|sponsor|permanent residents?|'
    r'right to work|legally authorized|legally authorised|work permit|for all openings|'
    r'no sponsorship|cannot sponsor|unable to sponsor|not sponsor)\b',
    re.I)
_REMOTE = re.compile(r'\b(fully remote|full[- ]remote|100\s*%\s*remote|remote[- ]first|work from anywhere)\b', re.I)
_REMOTE_WORD = re.compile(r'\bremote\b', re.I)
_HYBRID = re.compile(r'\b(hybrid|hybryd\w*)\b', re.I)
_ONSITE = re.compile(
    r'\b(on-?site|office-based|non-hybrid|mandatory office|work from the office|in the office)\b', re.I)
_FIELD = re.compile(
    r'\b(field testing|laboratory testing|hands-on laboratory|customer sites|hardware testing)\b', re.I)
_FREQ = re.compile(
    r'\b(once every [^.]{0,40}|once a week|raz w tygodniu|'
    r'(\d+|one|two|three|four|five) days? (per|a) week[^.]{0,40}|'
    r'\d+\s*days?/\s*week[^.]{0,20})\b',
    re.I)
_POLAND_TEXT = re.compile(
    r'\b(poland|polska|warsaw|warszawa|krak[oó]w|cracow|wroc[lł]aw|gda[nń]sk|'
    r'pozna[nń]|katowice|lublin|[lł][oó]d[zź])\b|(?<![A-Za-z])PL(?![A-Za-z])',
    re.I)
_WEEKLY_RHYTHM = re.compile(
    r'\bonce a week\b|\braz w tygodniu\b|\bonce every (?:week|two weeks)\b|'
    r'\b(\d+|one|two|three|four|five) days? (per|a) week\b',
    re.I)
_WEEKLY_OFFICE = re.compile(r'from the office|in the office|on-?site', re.I)
_WEAK = re.compile(r'work closely|collaborate with the team|flexible working hours', re.I)
_BENEFIT = re.compile(r'\b(we offer|benefits|perks|what we offer)\b', re.I)
_RELOCATE_MUST = re.compile(r'\b(relocation (is )?required|must relocate|relocation to)\b', re.I)
_TRAVEL = re.compile(r'\b(business trips|must travel|travel required|готовность к командировкам)\b', re.I)
_OFF_PROFILE = re.compile(
    r'\b(quality assurance rater|qa rater|ai rater|content moderation|data annotation|search quality rater|'
    r'usability research)\b',
    re.I)
_SOFTWARE = re.compile(
    r'\b(manual test\w*|functional test\w*|regression|test cases|api test\w*|web test\w*|mobile test\w*|qa engineer)\b',
    re.I)
_NICE_HEAD = re.compile(
    r'\b(nice to have|good to have|preferred|advantage|would be a plus|plus|желательно|будет плюсом)\b', re.I)
_MUST_HEAD = re.compile(r'\b(requirements|qualifications|must have|what you.?ll need|требования)\b', re.I)
_DUTY_HEAD = re.compile(r'\b(responsibilities|what you will do|the role|обязанности|you will)\b', re.I)
_MUST_WORD = re.compile(r'\b(mandatory|required|must|advanced)\b', re.I)
_NICE_WORD = re.compile(r'\b(nice to have|a plus|advantage|preferred|optional|not required)\b', re.I)
_WRITE = re.compile(
    r'\b(write|develop|build|create|implement|design(?:ing)?|execut(?:e|ing))\b.{0,80}\b(automated tests?|automated testing|automation|test framework|contract testing)\b|'
    r'\b(automated tests?|automated testing|automation)\b.{0,30}\b(from scratch)\b|'
    r'\bresponsible for\b.{0,120}\b(automated tests?|automated testing|contract testing)\b|'
    r'\bimplement(?:ing)?\b.{0,40}\bcontract testing\b',
    re.I)
_HANDS_ON_AUTO = re.compile(
    r'\b(design(?:ing)?|execut(?:e|ing)|writ(?:e|ing)|develop(?:ing)?|build(?:ing)?|creat(?:e|ing)|implement(?:ing)?)\b.{0,80}\b(automated tests?|automated testing|test automation|contract testing)\b|'
    r'\bcontract testing\b|\bautomated testing\b',
    re.I)
_CODE_REQUIRED = re.compile(
    r'\b(good|strong|solid|excellent)\b.{0,40}\b(coding|programming)\b|'
    r'\b(coding|programming)\b.{0,40}\b(ability|skills|experience)\b|'
    r'\b(oop|solid|dry)\b.{0,30}\bprinciples\b',
    re.I)
_SUPPORT = re.compile(
    r'\b(support|maintain|update|run|execute)\b.{0,40}\b(existing )?(automated tests|automation)\b|'
    r'\b(existing automated tests|existing automation)\b',
    re.I)
_AUTO_WORD = re.compile(
    r'\b(automation|automated tests?|automated testing|test automation|contract testing|sdet)\b', re.I)
_SDET = re.compile(r'\bsdet\b|test framework|framework development', re.I)
_NOT_AUTO = re.compile(r'\b(postman|sql|api testing|git)\b', re.I)
_LANG = (
    ('Java', re.compile(r'\bjava\b', re.I)),
    ('JavaScript', re.compile(r'\bjavascript\b|\bjs\b', re.I)),
    ('TypeScript', re.compile(r'\btypescript\b', re.I)),
    ('Python', re.compile(r'\bpython\b', re.I)),
    ('C#', re.compile(r'\bc#\b', re.I)),
)
_FRAME = (
    ('REST Assured', re.compile(r'\brest assured\b', re.I)),
    ('JUnit', re.compile(r'\bjunit\b', re.I)),
    ('TestNG', re.compile(r'\btestng\b', re.I)),
    ('Selenium', re.compile(r'\bselenium\b', re.I)),
    ('Cypress', re.compile(r'\bcypress\b', re.I)),
    ('Playwright', re.compile(r'\bplaywright\b', re.I)),
    ('Appium', re.compile(r'\bappium\b', re.I)),
)
_AI = (
    ('ai_assisted_qa', re.compile(r'\b(ai-assisted qa|ai tools|chatgpt|copilot|ai-assisted)\b', re.I)),
    ('ai_generated_tests', re.compile(r'\bai-generated test', re.I)),
    ('llm_testing', re.compile(r'\bllm testing\b', re.I)),
    ('ai_ml_testing', re.compile(r'\bai/ml testing\b|\bml testing\b', re.I)),
)
_HUMAN_LANG = (
    ('Polish', re.compile(r'\b(polish|polski|польск\w*)\b|польскоязыч', re.I)),
    ('Russian', re.compile(r'\b(russian|русск\w*)\b|русскоязыч', re.I)),
    ('Ukrainian', re.compile(r'\b(ukrainian|українськ\w*|украинск\w*)\b|україномовн|украиноязыч', re.I)),
    ('German', re.compile(r'\b(german|deutsch|немецк\w*)\b', re.I)),
    ('French', re.compile(r'\b(french|français|французск\w*)\b', re.I)),
    ('Spanish', re.compile(r'\b(spanish|español|испанск\w*)\b', re.I)),
    ('Italian', re.compile(r'\b(italian|italiano|итальянск\w*)\b', re.I)),
    ('Hebrew', re.compile(r'\b(hebrew|иврит\w*)\b', re.I)),
    ('Japanese', re.compile(r'\b(japanese|японск\w*)\b', re.I)),
    ('Dutch', re.compile(r'\b(dutch|nederlands|нидерландск\w*)\b', re.I)),
    ('Czech', re.compile(r'\b(czech|čeština|чешск\w*)\b', re.I)),
    ('Norwegian', re.compile(r'\b(norwegian|norsk|норвежск\w*)\b', re.I)),
    ('Swedish', re.compile(r'\b(swedish|svenska|шведск\w*)\b', re.I)),
    ('Lithuanian', re.compile(r'\b(lithuanian|lietuvių|литовск\w*)\b', re.I)),
)
_LANG_HOLD = re.compile(
    r'\b(language|fluent|native|speaker|speaking|bilingual|proficiency|command of)\b',
    re.I)
_LEVEL = re.compile(r'\b([abc][12]\+?)\b', re.I)
_YEARS = re.compile(r'\b(\d{1,2})\s*\+\s*years\b', re.I)
_CONTRACT = re.compile(r'\b(b2b|employment contract|contract of employment|umowa)\b', re.I)
_PART = re.compile(r'\b(part-time|temporary|fixed-term|freelance)\b', re.I)
_PAY = re.compile(
    r'\b(up to\s+)?\d[\d\s.,]{0,12}\s*(pln|eur|usd|gbp|€|\$)\s*(/\s*h|per hour|/hour|hourly|net|gross)?\b',
    re.I)


def _sentences(text):
    parts = re.split(r'[\n.]+', text or '')
    return [p.strip() for p in parts if p.strip()]


def _places(sentence):
    found = []
    for name, pattern in _PLACES:
        if pattern.search(sentence):
            found.append(name)
    return found


def _includes_poland(name):
    return name in _IN_POLAND


def _section(line, current):
    if _NICE_HEAD.search(line) and len(line) < 80:
        return 'nice'
    if _MUST_HEAD.search(line) and len(line) < 80:
        return 'must'
    if _DUTY_HEAD.search(line) and len(line) < 90:
        return 'duty'
    if _BENEFIT.search(line) and len(line) < 40:
        return 'benefit'
    return current


def _tagged(text):
    current = 'body'
    rows = []
    for line in (text or '').splitlines():
        stripped = line.strip()
        if not stripped:
            continue
        current = _section(stripped, current)
        rows.append((current, stripped))
    return rows


def _quote(sentence, limit=180):
    return re.sub(r'\s+', ' ', sentence).strip()[:limit]


def _office(text):
    frequency = None
    attendance = None
    direct = False
    for sentence in _sentences(text):
        if _WEAK.search(sentence) and not (_ONSITE.search(sentence) or _FIELD.search(sentence) or _HYBRID.search(sentence)):
            continue
        freq = _FREQ.search(sentence)
        if freq and _WEEKLY_OFFICE.search(sentence):
            frequency = _quote(freq.group(0))
            attendance = _quote(sentence)
            direct = True
        elif _ONSITE.search(sentence) or _FIELD.search(sentence):
            attendance = _quote(sentence)
            direct = True
    field = bool(_FIELD.search(text or ''))
    hybrid = bool(_HYBRID.search(text or ''))
    onsite = bool(_ONSITE.search(text or ''))
    full = bool(_REMOTE.search(text or ''))
    remote = full or bool(_REMOTE_WORD.search(text or ''))
    if field:
        return {'work_format': 'field', 'office_probability': 100,
                'office_attendance': attendance, 'office_frequency': frequency}
    partial = bool(_WEEKLY_RHYTHM.search(text or '')) and not re.search(
        r'\b(four|five|4|5) days? (per|a) week\b', text or '', re.I)
    if direct or (hybrid and frequency):
        fmt = 'hybrid' if hybrid or partial else ('onsite' if onsite or frequency else 'onsite')
        return {'work_format': fmt, 'office_probability': 100,
                'office_attendance': attendance, 'office_frequency': frequency}
    if hybrid:
        return {'work_format': 'hybrid', 'office_probability': 85,
                'office_attendance': attendance, 'office_frequency': frequency}
    if onsite:
        return {'work_format': 'onsite', 'office_probability': 100,
                'office_attendance': attendance, 'office_frequency': frequency}
    if remote:
        return {'work_format': 'full_remote' if full or not _geo_ban(text) else 'remote_restricted',
                'office_probability': 0, 'office_attendance': None, 'office_frequency': None}
    return {'work_format': 'unknown', 'office_probability': 50,
            'office_attendance': None, 'office_frequency': None}


def _geo_ban(text):
    return _poland(text)['poland_eligibility'] == 'no'


def _poland(text):
    allows = []
    bans = []
    quotes = []
    for sentence in _sentences(text):
        if _BENEFIT.search(sentence) and not _RELOCATE_MUST.search(sentence):
            continue
        places = _places(sentence)
        cued = bool(_CUE.search(sentence)) or bool(_RELOCATE_MUST.search(sentence))
        if not places or not cued:
            if _RELOCATE_MUST.search(sentence) and not _places_include(places, True):
                bans.append(sentence)
                quotes.append(_quote(sentence))
            continue
        if any(_includes_poland(name) for name in places) and not re.search(r'\b(except|outside|not)\b.+\bpoland\b', sentence, re.I):
            allows.append(sentence)
        elif places:
            bans.append(sentence)
            quotes.append(_quote(sentence))
    if bans and not allows:
        return {'poland_eligibility': 'no', 'geographical_restrictions': quotes}
    if allows or (not bans and _POLAND_TEXT.search(text or '')):
        return {'poland_eligibility': 'yes', 'geographical_restrictions': quotes}
    if _REMOTE.search(text or '') or _REMOTE_WORD.search(text or ''):
        return {'poland_eligibility': 'probable', 'geographical_restrictions': []}
    return {'poland_eligibility': 'unconfirmed', 'geographical_restrictions': []}


def _places_include(places, flag):
    return flag and any(_includes_poland(name) for name in places)


def _hit_names(pattern_rows, text):
    return [name for name, pattern in pattern_rows if pattern.search(text or '')]


def _automation(rows):
    must_bits = []
    nice_bits = []
    duty_bits = []
    for kind, line in rows:
        if kind == 'nice' or _NICE_WORD.search(line):
            nice_bits.append(line)
        elif kind == 'duty':
            duty_bits.append(line)
        elif kind == 'must' or _MUST_WORD.search(line):
            must_bits.append(line)
        else:
            must_bits.append(line) if _MUST_WORD.search(line) else duty_bits.append(line)
    must = '\n'.join(must_bits)
    nice = '\n'.join(nice_bits)
    duty = '\n'.join(duty_bits)
    whole = '\n'.join(line for _, line in rows)
    writing = bool(_WRITE.search(duty) or _WRITE.search(must))
    hands = bool(_HANDS_ON_AUTO.search(must) or _HANDS_ON_AUTO.search(duty))
    manual_primary = bool(re.search(r'\bprimarily a manual\b', whole, re.I))
    programming_required = bool(_CODE_REQUIRED.search(must) or _CODE_REQUIRED.search(duty))
    supporting = bool(_SUPPORT.search(whole))
    required_languages = _hit_names(_LANG, must)
    preferred_languages = [n for n in _hit_names(_LANG, nice) if n not in required_languages]
    required_frameworks = _hit_names(_FRAME, must)
    preferred_frameworks = [n for n in _hit_names(_FRAME, nice) if n not in required_frameworks]
    stack = bool(required_languages or required_frameworks)
    sdet = bool(_SDET.search(must) or _SDET.search(duty))
    auto_must = bool(_AUTO_WORD.search(must)) or stack or writing
    auto_nice = bool(_AUTO_WORD.search(nice)) and not auto_must
    if sdet and (writing or stack or hands):
        level, required = 'sdet', True
    elif hands and not manual_primary:
        level, required = 'automation', True
    elif writing and _SOFTWARE.search(whole):
        level, required = 'mixed', True
    elif stack or (auto_must and _MUST_WORD.search(must)):
        level, required = 'automation', True
    elif supporting and not writing:
        level, required = 'support', False
    elif auto_nice:
        level, required = 'advantage', False
    elif _AUTO_WORD.search(whole):
        level, required = 'advantage', False
    elif _SOFTWARE.search(whole) or re.search(r'\bmanual\b', whole, re.I):
        level, required = 'pure_manual', None
    else:
        level, required = 'unknown', None
    if _NOT_AUTO.search(whole) and not (_AUTO_WORD.search(whole) or stack or writing or supporting):
        if level == 'unknown':
            level, required = 'unknown', None
    return {
        'level': level,
        'required': required,
        'writing_tests': True if writing else (False if level in ('pure_manual', 'advantage', 'support') else None),
        'maintaining_tests': True if supporting else None,
        'code_review': True if re.search(r'\bcode review\b', whole, re.I) else None,
        'required_languages': required_languages,
        'preferred_languages': preferred_languages,
        'required_frameworks': required_frameworks,
        'preferred_frameworks': preferred_frameworks,
        'programming_required': programming_required,
    }


def _languages(rows):
    found = []
    for kind, line in rows:
        if kind in ('benefit', 'nice'):
            continue
        for name, pattern in _HUMAN_LANG:
            if not pattern.search(line):
                continue
            holds = kind == 'must' or bool(_MUST_WORD.search(line)) or bool(_LANG_HOLD.search(line))
            if not holds:
                continue
            level = _LEVEL.search(line)
            label = 'Mandatory ' + name + (' ' + level.group(1).upper() if level else '')
            if label not in found:
                found.append(label)
    return found


def _specialization(text, automation):
    if _OFF_PROFILE.search(text or '') and not re.search(r'\b(test cases|regression testing|manual testing)\b', text or '', re.I):
        if re.search(r'\brater\b', text or '', re.I):
            return 'ai_rater'
        if re.search(r'\bcontent moderation\b', text or '', re.I):
            return 'content_moderation'
        if re.search(r'\bdata annotation\b', text or '', re.I):
            return 'data_annotation'
        if re.search(r'\busability research\b', text or '', re.I):
            return 'usability_research'
    if re.search(r'\bfield testing\b|\blaboratory\b', text or '', re.I):
        return 'field_testing'
    if automation['level'] == 'sdet':
        return 'sdet'
    if automation['level'] == 'automation':
        return 'automation_qa'
    if re.search(r'\bmobile\b|\bios\b|\bandroid\b', text or '', re.I):
        return 'mobile_qa'
    if re.search(r'\bweb\b', text or '', re.I):
        return 'web_qa'
    if re.search(r'\bapi\b|\bbackend\b', text or '', re.I):
        return 'api_qa'
    if re.search(r'\b(manual|functional|qa|tester)\b', text or '', re.I):
        return 'manual_software_qa'
    return 'other'


def _profile_languages(profile):
    names = {x.lower() for x in (profile.get('languages') or [])}
    if profile.get('english'):
        names.add('english')
    return names


def _language_blockers(requirements, profile):
    known = _profile_languages(profile)
    blockers = []
    for item in requirements:
        if not item.lower().startswith('mandatory'):
            continue
        name = item.split()[1].lower() if len(item.split()) > 1 else ''
        if name and name not in known:
            blockers.append(item)
    return blockers


def _owns(profile, language):
    extra = {x.lower() for x in (profile.get('extra_skills') or [])}
    tools = {x.lower() for x in (profile.get('tools') or [])}
    return language.lower() in extra or language.lower() in tools


def _match(specialization, automation, blockers, profile):
    if specialization in ('ai_rater', 'content_moderation', 'data_annotation', 'usability_research', 'other'):
        return 'very_low'
    if specialization == 'field_testing':
        return 'low'
    missing_lang = [n for n in automation['required_languages'] if not _owns(profile, n)]
    if automation['level'] in ('automation', 'sdet') and missing_lang:
        return 'low'
    if blockers:
        return 'medium'
    if automation['level'] in ('pure_manual', 'advantage', 'support', 'unknown'):
        return 'very_high'
    if automation['level'] == 'mixed':
        return 'medium'
    return 'high'


def _missing_stack(automation, profile):
    names = automation['required_languages'] + automation['required_frameworks']
    return [name for name in names if not _owns(profile, name)]


def _verdict(office, poland, specialization, automation, blockers, profile, text=''):
    reasons = []
    if poland['poland_eligibility'] == 'no':
        reasons.append('Работа из Польши прямо ограничена.')
        return 'red', reasons
    if office['work_format'] == 'onsite' and poland['poland_eligibility'] == 'no':
        reasons.append('Офис вне Польши.')
        return 'red', reasons
    if office['work_format'] == 'onsite' and poland['poland_eligibility'] != 'yes':
        reasons.append('Страна офиса не подтверждена.')
        return 'yellow', reasons
    if specialization in ('ai_rater', 'content_moderation', 'data_annotation', 'usability_research'):
        reasons.append('Это не Software QA.')
        return 'red', reasons
    if blockers:
        reasons.append('Обязательное требование вне профиля: ' + blockers[0] + '.')
        return 'red', reasons
    if automation['level'] in ('automation', 'sdet') and _missing_stack(automation, profile):
        reasons.append('Автоматизация — основная работа, нужный стек вне профиля.')
        return 'red', reasons
    if office['work_format'] == 'field':
        reasons.append('Нужно физическое присутствие.')
        return 'red', reasons
    if automation['level'] in ('automation', 'sdet', 'mixed'):
        reasons.append('Обязательная автоматизация, это стоит уточнить.')
        return 'yellow', reasons
    if office['work_format'] == 'hybrid' and poland['poland_eligibility'] == 'yes':
        reasons.append('Офис в Польше, гибрид допустим.')
        return 'green', reasons
    if office['work_format'] == 'hybrid' and poland['poland_eligibility'] == 'no' and _WEEKLY_RHYTHM.search(text or ''):
        reasons.append('Офис вне Польши.')
        return 'red', reasons
    if office['work_format'] == 'hybrid':
        reasons.append('Hybrid: нужно подтвердить страну офиса.')
        return 'yellow', reasons
    if office['work_format'] == 'unknown' and poland['poland_eligibility'] in ('unconfirmed', 'unlikely'):
        reasons.append('Формат или работа из Польши не подтверждены.')
        return 'yellow', reasons
    if office['work_format'] == 'unknown':
        reasons.append('Формат работы не указан.')
        return 'yellow', reasons
    if poland['poland_eligibility'] in ('unconfirmed', 'unlikely'):
        reasons.append('Работа из Польши не подтверждена.')
        return 'yellow', reasons
    if poland['poland_eligibility'] == 'probable':
        reasons.append('Нужно уточнить постоянную работу из Польши.')
        return 'green', reasons
    return 'green', reasons or ['Подходит по специализации и формату.']


def _ai(rows):
    found = []
    for kind, line in rows:
        if kind == 'nice' or not _MUST_WORD.search(line):
            continue
        for name, pattern in _AI:
            if pattern.search(line) and name not in found:
                found.append(name)
    return found


def read(text, company='', role='', profile=None):
    profile = profile or {}
    blob = '\n'.join(part for part in (role, company, text) if part)
    rows = _tagged(blob)
    office = _office(blob)
    poland = _poland(blob)
    if poland['poland_eligibility'] == 'no' and office['work_format'] == 'full_remote':
        office = dict(office, work_format='remote_restricted')
    auto = _automation(rows)
    languages = _languages(rows)
    blockers = _language_blockers(languages, profile)
    specialization = _specialization(blob, auto)
    lang_blockers = _language_blockers(languages, profile)
    blockers = lang_blockers + [n for n in _missing_stack(auto, profile) if auto['level'] in ('automation', 'sdet')]
    match = _match(specialization, auto, lang_blockers, profile)
    verdict, reasons = _verdict(office, poland, specialization, auto, blockers, profile, blob)
    ai = _ai(rows)
    years = _YEARS.search(blob)
    pay = _PAY.search(blob)
    contract = _CONTRACT.search(blob)
    quotes = list(poland['geographical_restrictions'])
    if office.get('office_attendance'):
        quotes.append(office['office_attendance'])
    for item in blockers:
        if item not in quotes:
            quotes.append(item)
    location = None
    for sentence in _sentences(text or blob):
        if _places(sentence) and not _CUE.search(sentence):
            location = _quote(sentence)
            break
        if _places(sentence):
            location = location or _quote(sentence)
    analysis = {
        'company': company or None,
        'job_title': role or None,
        'location': location,
        'work_format': office['work_format'],
        'office_probability': office['office_probability'],
        'office_attendance': office['office_attendance'],
        'office_frequency': office['office_frequency'],
        'poland_eligibility': poland['poland_eligibility'],
        'geographical_restrictions': poland['geographical_restrictions'],
        'travel_required': True if _TRAVEL.search(blob) else None,
        'qa_specialization': specialization,
        'automation': auto,
        'ai_requirements': ai,
        'language_requirements': languages,
        'minimum_experience_years': int(years.group(1)) if years else None,
        'contract_type': contract.group(1).upper() if contract else None,
        'employment_type': _PART.search(blob).group(1) if _PART.search(blob) else None,
        'compensation': _quote(pay.group(0)) if pay else None,
        'professional_match': match,
        'critical_blockers': blockers,
        'evidence_quotes': quotes[:6],
        'verdict': verdict,
        'verdict_reason': ' '.join(reasons) if reasons else None,
    }
    checked, err = validate(analysis)
    if err:
        raise RuntimeError(err)
    return checked
