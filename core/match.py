"""Сравнение CV с вакансией.

Три исхода по каждому требованию:
  present            — есть в CV теми же словами;
  named_differently  — опыт в CV есть, но назван иначе → машина не сопоставит;
  missing            — в CV нет.
"""
import re

from . import normalize as nz
from . import terms as tm

WEIGHTS = {'must': 3.0, 'nice': 1.0, 'context': 1.5}


def _pack_skill_hints():
    try:
        from scout.role_pack import load_pack

        return [str(x).strip() for x in (load_pack().get("skill_hints") or []) if str(x).strip()]
    except Exception:
        return []


def match(cv_text, vacancy_analysis):
    cv_flat = nz.flat(cv_text)
    cv_terms = tm.find_in(cv_flat)

    rows = []
    for bucket in ('must', 'nice', 'context'):
        for tid, vterm in vacancy_analysis[bucket].items():
            cterm = cv_terms.get(tid)
            if vterm.get('unknown'):
                # инструмента нет в словаре: ищем его имя в CV как есть
                alias = vterm['matched_aliases'][0]
                n = len(re.findall(r'(?<![a-z0-9])' + re.escape(alias) + r'(?![a-z0-9])', cv_flat))
                cterm = {'matched_aliases': [alias], 'count': n} if n else None
            if not cterm:
                status = 'missing'
                note = ''
            else:
                overlap = set(a.strip() for a in vterm['matched_aliases']) & set(a.strip() for a in cterm['matched_aliases'])
                # вакансия на украинском или русском, CV на английском: это тот же навык,
                # а не «названо иначе» — CV и должно быть по-английски
                cross_lang = 'en' not in vterm.get('langs', ['en'])
                if overlap or cross_lang:
                    status = 'present'
                    note = ('в вакансии: "%s"' % vterm['matched_aliases'][0]) if cross_lang and not overlap else ''
                else:
                    status = 'named_differently'
                    note = 'вакансия: "%s" · у тебя: "%s"' % (
                        ', '.join(vterm['matched_aliases'][:2]), ', '.join(cterm['matched_aliases'][:2]))
            rows.append({
                'id': tid, 'label': vterm['label'], 'cat': vterm['cat'],
                'kind': tm.kind_of(vterm['cat']), 'bucket': bucket,
                'status': status, 'note': note,
                'langs': vterm.get('langs', ['en']),
                'vacancy_aliases': vterm['matched_aliases'],
                'cv_aliases': cterm['matched_aliases'] if cterm else [],
                'cv_count': cterm['count'] if cterm else 0,
                # инструмент вне словаря узнан по форме слова — весит меньше словарного
                'weight': WEIGHTS[bucket] * (0.6 if vterm.get('unknown') else 1),
                'unknown': bool(vterm.get('unknown')),
                'phrase': vterm.get('phrase') or '',
            })

    # role-pack skill hints: soft context rows so non-QA packs influence coverage
    for hint in _pack_skill_hints():
        key = 'pack:' + hint.lower()
        n = len(re.findall(r'(?<![a-z0-9])' + re.escape(hint.lower()) + r'(?![a-z0-9])', cv_flat))
        rows.append({
            'id': key, 'label': hint, 'cat': 'pack_hint',
            'kind': 'skill', 'bucket': 'nice',
            'status': 'present' if n else 'missing', 'note': 'role pack hint',
            'langs': ['en'],
            'vacancy_aliases': [hint],
            'cv_aliases': [hint] if n else [],
            'cv_count': n,
            'weight': WEIGHTS['nice'] * 0.5,
            'unknown': True,
            'phrase': hint,
        })

    def ratio(group):
        total = sum(r['weight'] for r in group) or 1.0
        got = sum(r['weight'] for r in group if r['status'] == 'present')
        half = sum(r['weight'] * 0.5 for r in group if r['status'] == 'named_differently')
        return (got + half) / total

    # доп. навыки не тянут оценку вниз: есть — небольшой плюс, нет — оценка та же
    core = [r for r in rows if r['bucket'] != 'nice']
    coverage = round(ratio(core) * 100)
    nice_rows = [r for r in rows if r['bucket'] == 'nice']
    nice_hit = [r for r in nice_rows if r['status'] == 'present']
    if nice_rows and nice_hit:
        coverage = min(100, coverage + round(4 * len(nice_hit) / len(nice_rows)))

    must_rows = [r for r in rows if r['bucket'] == 'must']
    must_total = sum(r['weight'] for r in must_rows) or 1.0
    must_got = sum(r['weight'] for r in must_rows if r['status'] == 'present')
    must_half = sum(r['weight'] * 0.5 for r in must_rows if r['status'] == 'named_differently')

    order = {'missing': 0, 'named_differently': 1, 'present': 2}
    bucket_order = {'must': 0, 'nice': 1, 'context': 2}
    rows.sort(key=lambda r: (bucket_order[r['bucket']], order[r['status']], r['label']))

    return {
        'coverage': coverage,
        'must_coverage': round((must_got + must_half) / must_total * 100),
        'rows': rows,
        'missing_must': [r for r in rows if r['bucket'] == 'must' and r['status'] == 'missing'],
        'renamed': [r for r in rows if r['status'] == 'named_differently'],
    }
