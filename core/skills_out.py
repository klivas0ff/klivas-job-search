"""Skills section with years in two columns; job stacks stay out of Experience.

Years prefer profile.skill_companies (skill → companies). Fallback: stack / related.
"""

import re

from . import dates, labels

_SKIP_EXTRAS = {
    'slack', 'confluence', 'test planning', 'test plans', 'test runs and executions',
    'defect tracking and triage', 'qa reports',
    'http', 'sdlc', 'stlc', 'internet', 'devops', 'developers', 'frontend',
    'unity unreal', 'unity', 'unreal',
    'xcuitest espresso detox maestro', 'xcuitest', 'espresso', 'detox', 'maestro',
    'k6', 'locust', 'jmeter k6 locust',
    'cross platform testing', 'cross browser testing',
    'mobile ios android', 'mobile applications native',
    'backend testing',
    'kpi', 'pdp personal development plans', 'pdp',
    'team management', 'qa process setup',
    'aso', 'monetization', 'ua user acquisition',
    'subscription and purchase flows', 'in app purchases subscriptions',
    'high load b2c products', 'interactive learning funnels',
    'sql basics', 'fintech e commerce',
    'payment flows', 'payments stripe paypal', 'purchase payment flows',
    'hiring and onboarding',
    'attention to detail', 'product analytics', 'devtools',
    'cypress', 'selenium',
}

_GROUP_ORDER = (
    'Testing types',
    'Platforms',
    'Tools and technologies',
    'Test management',
    'Process and leadership',
    'Domains',
)

_RELATED = {
    'manual testing': (
        'manual testing', 'functional testing', 'regression testing', 'integration testing',
        'mobile testing', 'release testing', 'exploratory', 'ui/ux testing', 'visual testing',
    ),
    'functional testing': ('functional testing', 'manual testing', 'regression testing'),
    'regression testing': ('regression testing', 'manual testing', 'functional testing', 'release testing'),
    'integration testing': ('integration testing', 'api testing', 'backend'),
    'api testing': ('api testing', 'postman', 'backend'),
    'mobile testing': ('mobile testing', 'ios', 'android', 'mobile games', 'mobile applications'),
    'mobile applications (native)': ('mobile testing', 'ios', 'android', 'mobile games', 'mobile applications', 'native'),
    'release testing and sign-off': ('release testing', 'release', 'sign-off'),
    'release testing': ('release testing', 'release'),
    'a/b test validation': ('a/b', 'ab testing', 'a/b testing'),
    'ai-assisted testing': ('ai-assisted', 'cursor'),
    'web': ('web', 'web applications'),
    'backend / server-side': ('backend', 'server-side', 'api testing'),
    'cross-browser and cross-platform testing': (
        'cross-platform', 'cross-browser', 'ios', 'android', 'mobile testing', 'web',
    ),
    'ios': ('ios', 'mobile testing', 'mobile games', 'mobile applications'),
    'android': ('android', 'mobile testing', 'mobile games', 'mobile applications', 'adb'),
    'adb (android debug bridge)': ('adb', 'android'),
    'python': ('python', 'playwright', 'appium'),
    'charles / proxyman / fiddler': ('charles', 'proxyman', 'fiddler'),
    'test cases': ('test cases', 'test case'),
    'test suites': ('test suites', 'test suite'),
    'checklists': ('checklist',),
}


def years_text(months):
    """Стаж навыка: до года — месяцы словами; от года — шаги по 0.5 (1.5, 2, 10.5)."""
    if months <= 0:
        return ''
    if months < 12:
        return '%d %s' % (months, 'month' if months == 1 else 'months')
    halves = int(round(months / 6.0))
    if halves < 2:
        halves = 2
    if halves % 2 == 0:
        years = halves // 2
        return '%d %s' % (years, 'year' if years == 1 else 'years')
    return '%g years' % (halves / 2.0)


def _job_by_company(jobs):
    return {(job.get('company') or ''): job for job in jobs}


def _months_from_companies(jobs, companies):
    by = _job_by_company(jobs)
    spans, seen = [], []
    for name in companies or []:
        job = by.get(name)
        if not job:
            continue
        spans.append(dates._span(job))
        seen.append(name)
    return dates.total_months_from_spans(spans), seen


def _skill_companies_key(profile, skill):
    box = profile.get('skill_companies') or {}
    if not box:
        return None
    key = labels.flat(skill)
    if skill in box:
        return skill
    for label in box:
        if labels.flat(label) == key:
            return label
    return None


def companies_for(profile, skill):
    box_key = _skill_companies_key(profile, skill)
    if box_key is not None:
        box = profile.get('skill_companies') or {}
        return list(box.get(box_key) or [])
    key = labels.flat(skill)
    for fact in (profile.get('skill_assignments') or {}).values():
        if labels.flat(fact.get('label') or '') == key:
            return list(fact.get('companies') or [])
    return []


def with_base_skill_companies(profile, master=None):
    if master is None:
        from . import store
        master = store.load_profile()
    box = master.get('skill_companies') or {}
    if not box:
        return profile
    cur = profile.get('skill_companies') or {}
    if cur == box and profile.get('experience') is master.get('experience'):
        return profile
    out = dict(profile)
    out['skill_companies'] = dict(box)
    return out


def _months_for(profile, jobs, skill):
    if _skill_companies_key(profile, skill) is not None:
        return _months_from_companies(jobs, companies_for(profile, skill))
    marked = companies_for(profile, skill)
    if marked:
        return _months_from_companies(jobs, marked)

    spans, seen = [], []
    months, where = dates.skill_months(jobs, skill)
    if months > 0:
        for job in jobs:
            if job.get('company') in where:
                spans.append(dates._span(job))
        seen.extend(where)
    key = labels.flat(skill)
    related = _RELATED.get(key) or ()
    for job in jobs:
        company = job.get('company') or ''
        if company in seen:
            continue
        pool = ' '.join(list(job.get('stack') or []) + list(job.get('_skill_evidence') or [])).lower()
        if related and any(term in pool for term in related):
            spans.append(dates._span(job))
            seen.append(company)
    return dates.total_months_from_spans(spans), seen


def _group_for(label, known_groups):
    low = (label or '').lower()
    if 'adb' in low and 'Tools and technologies' in known_groups:
        return 'Tools and technologies'
    rules = (
        ('Testing types', r'testing|regression|functional|integration|exploratory|smoke|sanity|ui/?ux|accessibility|localization|release|sign-off|a/?b test|performance|visual|manual|automation'),
        ('Tools and technologies', r'postman|python|git|docker|cursor|bigquery|firebase|facebook|sql|analytics|sdk|appsflyer|chargebee|charles|proxyman|fiddler|devtools|adb|figma|amplitude|jmeter|playwright|appium|selenium|cypress'),
        ('Platforms', r'\bios\b|\bandroid\b|mobile|web\b|backend|server-side|native'),
        ('Test management', r'testrail|xray|jira|test case|test suite|checklist|test documentation|test management migration|requirements review|root cause|risk analysis|test estimation|zephyr'),
        ('Process and leadership', r'process|agile|scrum|qa ops|mentor|hiring|onboard|kpi|pdp|matrix|team management|lead'),
        ('Domains', r'gamedev|edtech|matching|dating|igaming|iot|logistics|esim|telecom|a/?b testing|multivariate|game|playable|monetiz|aso|ua |payment|dating'),
    )
    for name, pattern in rules:
        if re.search(pattern, low) and name in known_groups:
            return name
    if 'Tools and technologies' in known_groups:
        return 'Tools and technologies'
    return known_groups[0] if known_groups else 'Skills'


def _covered(label, items):
    fam = labels.family(label)
    for item in items:
        if labels.family(item) == fam or labels.flat(item) == labels.flat(label):
            return True
    return False


def _sort_groups(groups):
    rank = {name: i for i, name in enumerate(_GROUP_ORDER)}
    return sorted(groups, key=lambda g: (rank.get(g['group'], 99), g['group']))


def build_groups(profile):
    jobs = profile.get('experience') or []
    groups = []
    known = []
    for raw in profile.get('skills') or []:
        name = (raw.get('group') or '').strip() or 'Skills'
        known.append(name)
        rows = []
        for item in raw.get('items') or []:
            months, where = _months_for(profile, jobs, item)
            rows.append({
                'label': item,
                'months': months,
                'years': years_text(months),
                'companies': where or companies_for(profile, item),
            })
        groups.append({'group': name, 'items': rows})

    known_set = list(dict.fromkeys(known)) or ['Tools and technologies']
    existing = [row['label'] for group in groups for row in group['items']]
    extras = []
    for job in jobs:
        for item in job.get('stack') or []:
            text = (item or '').strip()
            if not text or labels.flat(text) in _SKIP_EXTRAS or _covered(text, existing + extras):
                continue
            extras.append(text)

    for fact in (profile.get('skill_assignments') or {}).values():
        text = (fact.get('label') or '').strip()
        if not text or labels.flat(text) in _SKIP_EXTRAS or _covered(text, existing + extras):
            continue
        extras.append(text)

    by_name = {group['group']: group for group in groups}
    for item in extras:
        target = _group_for(item, known_set)
        months, where = _months_for(profile, jobs, item)
        if months <= 0:
            continue
        row = {
            'label': item,
            'months': months,
            'years': years_text(months),
            'companies': where or companies_for(profile, item),
        }
        if target in by_name:
            by_name[target]['items'].append(row)
        else:
            group = {'group': target, 'items': [row]}
            groups.append(group)
            by_name[target] = group
            if target not in known_set:
                known_set.append(target)
    cleaned = []
    for group in groups:
        items = [row for row in group['items'] if row.get('months', 0) > 0]
        if items:
            cleaned.append({'group': group['group'], 'items': items})
    return _sort_groups(cleaned)


def seed_companies(profile):
    """Fill missing skill_companies from stack / assignments without overwriting."""
    box = dict(profile.get('skill_companies') or {})
    jobs = profile.get('experience') or []
    changed = False
    for group in build_groups(profile):
        for item in group['items']:
            label = item['label']
            if _skill_companies_key(profile, label) is not None:
                continue
            months, where = dates.skill_months(jobs, label)
            if not where:
                key = labels.flat(label)
                related = _RELATED.get(key) or ()
                where = []
                for job in jobs:
                    pool = ' '.join(list(job.get('stack') or []) + list(job.get('_skill_evidence') or [])).lower()
                    if related and any(term in pool for term in related):
                        where.append(job.get('company') or '')
            where = [c for c in where if c]
            if where:
                box[label] = where
                changed = True
    if changed:
        profile['skill_companies'] = box
    return changed


def line(item):
    label = item.get('label') or ''
    years = item.get('years') or ''
    return '%s (%s)' % (label, years) if years else label
