"""Короткие русские строки для попапа. Пустые поля не показываем."""

_FORMAT = {
    'full_remote': 'Full Remote',
    'remote_restricted': 'Remote с территориальным ограничением',
    'hybrid': 'Hybrid',
    'onsite': 'On-site',
    'field': 'Field / Lab',
    'unknown': 'не указан',
}
_POLAND = {
    'yes': 'да',
    'probable': 'вероятно возможна',
    'unconfirmed': 'не подтверждена',
    'unlikely': 'маловероятна',
    'no': 'нет',
}
_MATCH = {
    'very_high': 'очень высокий',
    'high': 'высокий',
    'medium': 'средний',
    'low': 'низкий',
    'very_low': 'очень низкий',
}
_AUTO = {
    'pure_manual': 'не подтверждена',
    'advantage': 'преимущество',
    'support': 'поддержка существующих тестов, не с нуля',
    'mixed': 'обязательна вместе с ручным тестированием',
    'automation': 'обязательна',
    'sdet': 'SDET, это основная работа',
    'unknown': 'не указана',
}
_VERDICT = {
    'green': 'Стоит откликнуться',
    'yellow': 'Нужно уточнить',
    'red': 'Пропускаем',
}


def _tone_office(value, analysis):
    if analysis.get('poland_eligibility') == 'yes' and analysis.get('work_format') in ('hybrid', 'onsite'):
        return 'ok'
    if value <= 20:
        return 'ok'
    if value <= 60:
        return 'warn'
    return 'bad'


def _tone_poland(value):
    if value == 'yes':
        return 'ok'
    if value == 'probable':
        return 'warn'
    if value in ('no',):
        return 'bad'
    return 'muted'


def lines(analysis):
    rows = []
    title = ' — '.join(part for part in (analysis.get('company'), analysis.get('job_title')) if part)
    if title:
        rows.append({'text': title, 'tone': 'ink'})
    office = analysis.get('office_probability')
    if office is not None:
        rows.append({'text': 'Вероятность обязательного офиса: %s%%.' % office, 'tone': _tone_office(office, analysis)})
    if analysis.get('location'):
        rows.append({'text': 'Локация: %s.' % analysis['location'], 'tone': 'ink'})
    fmt = analysis.get('work_format') or 'unknown'
    rows.append({'text': 'Формат: %s.' % _FORMAT.get(fmt, fmt), 'tone': 'muted' if fmt == 'unknown' else 'ink'})
    if analysis.get('office_frequency'):
        frequency_tone = 'ok' if analysis.get('poland_eligibility') == 'yes' else 'bad'
        rows.append({'text': 'Частота офиса: %s.' % analysis['office_frequency'], 'tone': frequency_tone})
    poland = analysis.get('poland_eligibility') or 'unconfirmed'
    rows.append({'text': 'Работа из Польши: %s.' % _POLAND.get(poland, poland), 'tone': _tone_poland(poland)})
    auto = analysis.get('automation') or {}
    level = auto.get('level') or 'unknown'
    if level != 'unknown' or auto.get('required') is not None:
        rows.append({'text': 'Автоматизация: %s.' % _AUTO.get(level, level), 'tone': 'bad' if level in ('automation', 'sdet', 'mixed') else 'ink'})
    langs = auto.get('required_languages') or []
    if langs:
        rows.append({'text': 'Программирование: %s, обязательно.' % ', '.join(langs), 'tone': 'bad'})
    elif auto.get('programming_required') or (auto.get('required') and level in ('automation', 'sdet', 'mixed')):
        rows.append({'text': 'Программирование: обязательно.', 'tone': 'bad'})
    elif auto.get('required') is False and level in ('pure_manual', 'advantage', 'support'):
        rows.append({'text': 'Программирование: необязательно.', 'tone': 'ok'})
    if analysis.get('ai_requirements'):
        rows.append({'text': 'AI-assisted QA: обязательно.', 'tone': 'warn'})
    human = [item for item in (analysis.get('language_requirements') or []) if item.lower().startswith('mandatory')]
    if human:
        rows.append({'text': 'Язык: %s.' % '; '.join(human), 'tone': 'bad'})
    if analysis.get('minimum_experience_years') is not None:
        rows.append({'text': 'Опыт: %s+ лет.' % analysis['minimum_experience_years'], 'tone': 'ink'})
    if analysis.get('contract_type'):
        rows.append({'text': 'Контракт: %s.' % analysis['contract_type'], 'tone': 'ink'})
    if analysis.get('compensation'):
        rows.append({'text': 'Оплата: %s.' % analysis['compensation'], 'tone': 'ink'})
    match = analysis.get('professional_match')
    if match:
        rows.append({'text': 'Профессиональный мэтч: %s.' % _MATCH.get(match, match), 'tone': 'bad' if match in ('low', 'very_low') else 'ink'})
    quote = None
    for item in (analysis.get('geographical_restrictions') or []) + (analysis.get('evidence_quotes') or []):
        if item and not item.lower().startswith('mandatory '):
            quote = item
            break
    if quote:
        rows.append({'text': 'Ключевая цитата: “%s”' % quote, 'tone': 'bad' if analysis.get('verdict') == 'red' else 'ink'})
    verdict = analysis.get('verdict') or 'yellow'
    reason = analysis.get('verdict_reason') or ''
    text = 'Вердикт: %s.' % _VERDICT.get(verdict, verdict)
    if reason:
        text = text[:-1] + '. ' + reason
    rows.append({'text': text, 'tone': {'green': 'ok', 'yellow': 'warn', 'red': 'bad'}.get(verdict, 'warn'), 'verdict': verdict})
    return rows
