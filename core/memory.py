"""Запомненные компании по навыку.

Отметка «есть у меня» и список компаний в одной вакансии становятся фактом профиля.
Следующая вакансия, где тот же навык есть в требованиях, получает те же компании,
пока человек не сохранит другой список.
"""
import os

from . import store
from . import terms as tm

_SKIP = {'seniority', 'edu', 'cert'}


def _keep(tid):
    term = tm.term_by_id(tid)
    if term and term.get('cat') in _SKIP:
        return False
    return True


def _label(tid, claim):
    term = tm.term_by_id(tid)
    if term:
        return term['label']
    return (claim or {}).get('label') or tid.split(':', 1)[-1]


def remember(profile, claims):
    """Пишет в профиль навыки, у которых в этом сохранении выбраны компании."""
    box = profile.setdefault('skill_assignments', {})
    changed = False
    for tid, claim in (claims.get('keywords') or {}).items():
        if not _keep(tid):
            continue
        status = claim.get('status')
        jobs = [c for c in (claim.get('jobs') or []) if c]
        if status == 'exclude' and tid in box:
            box.pop(tid, None)
            changed = True
        elif status == 'have' and jobs:
            fact = {'label': _label(tid, claim), 'companies': jobs, 'note': claim.get('note') or ''}
            if box.get(tid) != fact:
                box[tid] = fact
                changed = True
    return changed


def recall(claims, analysis, profile):
    """Подставляет запомненные компании в навыки этой вакансии, где человек ещё не выбирал."""
    memory = profile.get('skill_assignments') or {}
    keywords = claims.setdefault('keywords', {})
    changed = False
    for bucket in ('must', 'nice'):
        for tid in (analysis.get(bucket) or {}):
            fact = memory.get(tid)
            if not fact or not fact.get('companies') or not _keep(tid):
                continue
            current = keywords.get(tid) or {}
            if current.get('status') in ('have', 'exclude'):
                continue
            keywords[tid] = {
                'status': 'have',
                'jobs': list(fact['companies']),
                'note': fact.get('note') or '',
            }
            changed = True
    return changed


def harvest(profile):
    """Берёт самое позднее сохранение каждого навыка из уже открытых вакансий."""
    facts = {}
    threads = store.THREADS
    if not os.path.isdir(threads):
        return False
    files = []
    for name in os.listdir(threads):
        path = os.path.join(threads, name, 'claims.json')
        if os.path.isfile(path):
            files.append((os.path.getmtime(path), path))
    files.sort()
    for _, path in files:
        claims = store.read_json(path, {})
        for tid, claim in (claims.get('keywords') or {}).items():
            if not _keep(tid):
                continue
            jobs = [c for c in (claim.get('jobs') or []) if c]
            if claim.get('status') == 'have' and jobs:
                facts[tid] = {'label': _label(tid, claim), 'companies': jobs, 'note': claim.get('note') or ''}
            elif claim.get('status') == 'exclude':
                facts.pop(tid, None)
    if profile.get('skill_assignments') == facts:
        return False
    profile['skill_assignments'] = facts
    return True
