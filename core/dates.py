"""Работа с датами опыта: длительности по компаниям и стаж по каждому навыку.

Зачем: парсеры Textkernel и Daxtra считают стаж по навыку, привязывая навык к
конкретной записи в опыте. Значит, и длительности, и инструменты под компанией
должны быть явными и сходиться друг с другом.
"""
import datetime
import re

MONTHS = {m.lower(): i + 1 for i, m in enumerate(
    ['January', 'February', 'March', 'April', 'May', 'June', 'July',
     'August', 'September', 'October', 'November', 'December'])}
SHORT = {m[:3].lower(): i + 1 for i, m in enumerate(
    ['January', 'February', 'March', 'April', 'May', 'June', 'July',
     'August', 'September', 'October', 'November', 'December'])}


def today():
    return datetime.date.today()


def parse(value):
    """'February 2025' / 'Feb 2025' / '2025' / 'Present' -> (год, месяц)."""
    value = (value or '').strip()
    if not value or value.lower() in ('present', 'now', 'current'):
        t = today()
        return t.year, t.month
    m = re.search(r'([A-Za-z]+)\s+(\d{4})', value)
    if m:
        name = m.group(1).lower()
        month = MONTHS.get(name) or SHORT.get(name[:3]) or 1
        return int(m.group(2)), month
    m = re.search(r'(\d{4})', value)
    if m:
        return int(m.group(1)), 1
    return None


def months_between(start, end):
    """Число месяцев включительно: с 1-го числа начала по конец месяца окончания."""
    a, b = parse(start), parse(end)
    if not a or not b:
        return 0
    total = (b[0] - a[0]) * 12 + (b[1] - a[1]) + 1
    return max(0, total)


def fmt(months):
    if months <= 0:
        return ''
    years, rest = divmod(months, 12)
    parts = []
    if years:
        parts.append('%d %s' % (years, 'year' if years == 1 else 'years'))
    if rest:
        parts.append('%d %s' % (rest, 'month' if rest == 1 else 'months'))
    return ' '.join(parts)


def job_months(job):
    return months_between(job.get('start'), job.get('end'))


def job_duration(job):
    return fmt(job_months(job))


def _merge(spans):
    """Склеивает пересекающиеся периоды, чтобы не считать один месяц дважды."""
    spans = sorted(s for s in spans if s)
    merged = []
    for start, end in spans:
        if merged and start <= merged[-1][1] + 1:
            merged[-1] = (merged[-1][0], max(merged[-1][1], end))
        else:
            merged.append((start, end))
    return merged


def _span(job):
    a, b = parse(job.get('start')), parse(job.get('end'))
    if not a or not b:
        return None
    return (a[0] * 12 + a[1], b[0] * 12 + b[1])


def total_months(jobs):
    return sum(end - start + 1 for start, end in _merge([_span(j) for j in jobs]))


def total_years(jobs):
    """Округление вниз — чтобы цифра в CV никогда не была завышена."""
    return total_months(jobs) // 12


def skill_months(jobs, skill):
    """Сколько месяцев навык встречается в стеке компаний (периоды не дублируются).

    Сравнение по границам слов: 'Android' не должен ловиться внутри
    'ADB (Android Debug Bridge)' как отдельный опыт с Android.

    Источник — не только `stack` (то, что реально печатается строкой "Tech stack &
    skills" под компанией), но и `_skill_evidence`: туда попадают ВСЕ отмеченные
    галочкой навыки для компании, включая soft/язык, которые сознательно не
    печатаются построчно в CV, но должны учитываться в стаже.
    """
    core = re.split(r'\s*[(/]', (skill or '').strip())[0].strip().lower()
    if not core:
        return 0, []
    pattern = re.compile(r'(?<![a-z0-9])' + re.escape(core) + r'(?![a-z0-9])')
    spans, where = [], []
    for job in jobs:
        pool = list(job.get('stack', [])) + list(job.get('_skill_evidence', []))
        if any(pattern.search(item.lower()) for item in pool):
            spans.append(_span(job))
            where.append(job['company'])
    return total_months_from_spans(spans), where


def total_months_from_spans(spans):
    return sum(end - start + 1 for start, end in _merge(spans))
