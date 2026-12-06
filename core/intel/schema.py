"""Проверка JSON, который вернула модель. Пустое остаётся null или unknown."""

WORK = {'full_remote', 'remote_restricted', 'hybrid', 'onsite', 'field', 'unknown'}
POLAND = {'yes', 'probable', 'unconfirmed', 'unlikely', 'no'}
LEVELS = {'pure_manual', 'advantage', 'support', 'mixed', 'automation', 'sdet', 'unknown'}
MATCH = {'very_high', 'high', 'medium', 'low', 'very_low'}
VERDICT = {'green', 'yellow', 'red'}

AUTOMATION_KEYS = (
    'level', 'required', 'writing_tests', 'maintaining_tests', 'code_review',
    'required_languages', 'preferred_languages', 'required_frameworks', 'preferred_frameworks',
    'programming_required',
)


def _str_or_none(value):
    if value is None:
        return None
    text = str(value).strip()
    return text or None


def _bool_or_none(value):
    if value is None or value == '':
        return None
    if isinstance(value, bool):
        return value
    return None


def _str_list(value):
    if not isinstance(value, list):
        return []
    out = []
    for item in value:
        text = _str_or_none(item)
        if text and text not in out:
            out.append(text)
    return out


def _automation(raw):
    raw = raw if isinstance(raw, dict) else {}
    level = raw.get('level') or 'unknown'
    if level not in LEVELS:
        level = 'unknown'
    return {
        'level': level,
        'required': _bool_or_none(raw.get('required')),
        'writing_tests': _bool_or_none(raw.get('writing_tests')),
        'maintaining_tests': _bool_or_none(raw.get('maintaining_tests')),
        'code_review': _bool_or_none(raw.get('code_review')),
        'required_languages': _str_list(raw.get('required_languages')),
        'preferred_languages': _str_list(raw.get('preferred_languages')),
        'required_frameworks': _str_list(raw.get('required_frameworks')),
        'preferred_frameworks': _str_list(raw.get('preferred_frameworks')),
        'programming_required': _bool_or_none(raw.get('programming_required')),
    }


def validate(raw):
    """Возвращает (analysis, error). error пустой, если форма годится."""
    if not isinstance(raw, dict):
        return None, 'not_object'
    work = raw.get('work_format') or 'unknown'
    poland = raw.get('poland_eligibility') or 'unconfirmed'
    verdict = raw.get('verdict') or 'yellow'
    match = raw.get('professional_match')
    if work not in WORK or poland not in POLAND or verdict not in VERDICT:
        return None, 'bad_enum'
    if match is not None and match not in MATCH:
        return None, 'bad_match'
    try:
        office = int(raw.get('office_probability') if raw.get('office_probability') is not None else 50)
    except (TypeError, ValueError):
        return None, 'bad_office'
    if office < 0 or office > 100:
        return None, 'bad_office'
    years = raw.get('minimum_experience_years')
    if years is not None:
        try:
            years = int(years)
        except (TypeError, ValueError):
            return None, 'bad_years'
    analysis = {
        'company': _str_or_none(raw.get('company')),
        'job_title': _str_or_none(raw.get('job_title')),
        'location': _str_or_none(raw.get('location')),
        'work_format': work,
        'office_probability': office,
        'office_attendance': _str_or_none(raw.get('office_attendance')),
        'office_frequency': _str_or_none(raw.get('office_frequency')),
        'poland_eligibility': poland,
        'geographical_restrictions': _str_list(raw.get('geographical_restrictions')),
        'travel_required': _bool_or_none(raw.get('travel_required')),
        'qa_specialization': _str_or_none(raw.get('qa_specialization')),
        'automation': _automation(raw.get('automation')),
        'ai_requirements': _str_list(raw.get('ai_requirements')),
        'language_requirements': _str_list(raw.get('language_requirements')),
        'minimum_experience_years': years,
        'contract_type': _str_or_none(raw.get('contract_type')),
        'employment_type': _str_or_none(raw.get('employment_type')),
        'compensation': _str_or_none(raw.get('compensation')),
        'professional_match': match,
        'critical_blockers': _str_list(raw.get('critical_blockers')),
        'evidence_quotes': _str_list(raw.get('evidence_quotes')),
        'verdict': verdict,
        'verdict_reason': _str_or_none(raw.get('verdict_reason')),
    }
    return analysis, ''
