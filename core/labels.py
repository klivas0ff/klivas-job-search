"""Одинаковые навыки в одном списке — один раз."""

import re

_STOP = {'and', 'or', 'the', 'of', 'with', 'for', 'a', 'an', 'to'}


def tokens(label):
    text = re.sub(r'[/()|,._-]+', ' ', str(label or '').lower())
    return [w for w in text.split() if w and w not in _STOP]


def flat(label):
    return ' '.join(tokens(label))


def family(label):
    """Группа смысла: одинаковая семья = один навык в списке."""
    t = tokens(label)
    if not t:
        return ''
    joined = ' '.join(t)
    if 'release' in t and any(x in joined for x in ('test', 'sign', 'cross', 'check', 'ready')):
        return 'release_testing'
    if any(x in t for x in ('stripe', 'paypal')) or (
            any(x in t for x in ('payment', 'payments', 'purchase', 'purchases'))
            and 'subscription' not in t and 'subscriptions' not in t):
        return 'payments'
    if 'iap' in t or 'in-app' in joined or 'in app' in joined:
        return 'subscriptions'
    if joined in ('mobile testing', 'mobile', 'ios android') or (
            'mobile' in t and any(x in t for x in ('ios', 'android', 'native', 'applications', 'apps'))):
        return 'mobile_platform'
    if joined in ('backend', 'backend testing') or (
            'backend' in t and any(x in t for x in ('server', 'side', 'testing'))):
        return 'backend'
    if 'sql' in t:
        return 'sql'
    if 'agile' in t or joined == 'scrum':
        return 'agile'
    if any(x.startswith('mentor') for x in t):
        return 'mentoring'
    if ('ui' in t and 'testing' in t) or joined == 'ui ux testing':
        return 'ui_testing'
    if 'improvement' in t and any(x.startswith('process') for x in t):
        return 'qa_process_improvement'
    if 'test' in t and 'cases' in t:
        return 'test_cases'
    if 'test' in t and 'plans' in t:
        return 'test_plans'
    if 'defect' in t or ('bug' in t and 'track' in joined):
        return 'defect_tracking'
    return 'exact:' + flat(label)


def _paren_score(label):
    if '(' not in label or ')' not in label:
        return 0
    inner = label[label.find('(') + 1:label.rfind(')')].lower()
    if any(x in inner for x in ('stripe', 'paypal', 'ios', 'android', 'native', 'ai-assisted')):
        return 2
    return -1


def prefer(a, b):
    """Оставляем более полный ярлык, без пустых хвостов из текста вакансии."""
    fa, fb = flat(a), flat(b)
    ta, tb = tokens(a), tokens(b)
    key = family(a)
    if key == 'agile':
        for cand in (a, b):
            if 'agile' in tokens(cand) and '/' in cand:
                return cand
        for cand in (a, b):
            if 'agile' in tokens(cand):
                return cand
    if key == 'mobile_platform':
        for cand in (a, b):
            if flat(cand) == 'ios android' or ('ios' in tokens(cand) and 'android' in tokens(cand) and '/' in cand):
                return cand
        for cand in (a, b):
            if 'applications' in tokens(cand) or 'native' in tokens(cand):
                return cand
        for cand in (a, b):
            if 'ios' in tokens(cand) and 'android' in tokens(cand):
                return cand
    if key == 'mentoring':
        for cand in (a, b):
            if 'training' in tokens(cand):
                return cand
    if 'basics' in ta and 'basics' not in tb:
        return b
    if 'basics' in tb and 'basics' not in ta:
        return a
    sa, sb = _paren_score(a), _paren_score(b)
    if sa != sb:
        return a if sa > sb else b
    if '/' in a and '/' not in b:
        return a
    if '/' in b and '/' not in a:
        return b
    if len(b) > len(a) and (fa in fb or set(ta) <= set(tb)):
        return b
    if len(a) > len(b) and (fb in fa or set(tb) <= set(ta)):
        return a
    return a if len(a) >= len(b) else b


def same(a, b):
    if not a or not b:
        return False
    if flat(a) == flat(b):
        return True
    fa, fb = family(a), family(b)
    if fa.startswith('exact:') or fb.startswith('exact:'):
        ja, jb = flat(a), flat(b)
        if min(len(tokens(a)), len(tokens(b))) >= 2 and (ja in jb or jb in ja):
            return True
        return False
    return fa == fb


def covers(existing, incoming):
    return same(existing, incoming)


def unique(items):
    """Один смысл — один пункт. Возвращает (список, [(оставлен, убран), ...])."""
    kept = []
    removed = []
    for raw in items or []:
        item = str(raw).strip()
        if not item:
            continue
        hit = None
        for i, prev in enumerate(kept):
            if same(prev, item):
                hit = i
                break
        if hit is None:
            kept.append(item)
            continue
        winner = prefer(kept[hit], item)
        loser = kept[hit] if winner == item else item
        if winner != kept[hit]:
            kept[hit] = winner
        removed.append((winner, loser))
    return kept, removed


def unique_stack(items):
    """Стек роли: плюс убираем Mobile (iOS/Android), если уже есть и iOS, и Android."""
    kept, removed = unique(items)
    flats = {flat(x) for x in kept}
    if 'ios' in flats and 'android' in flats:
        slim = []
        for item in kept:
            if family(item) == 'mobile_platform':
                removed.append(('iOS + Android', item))
                continue
            slim.append(item)
        kept = slim
    return kept, removed


def unique_skill_groups(groups):
    """В секции Skills один смысл — один раз на все группы."""
    cleaned = []
    removed = []
    seen = []

    def rewrite(old, new):
        for g in cleaned:
            g['items'] = [new if (x == old or same(x, new)) else x for x in g.get('items') or []]
        for i, x in enumerate(seen):
            if x == old or same(x, new):
                seen[i] = new

    for group in groups or []:
        name = group.get('group') or ''
        items = []
        for raw in group.get('items') or []:
            item = str(raw).strip()
            if not item:
                continue
            hit = None
            for i, prev in enumerate(seen):
                if same(prev, item):
                    hit = i
                    break
            if hit is None:
                seen.append(item)
                items.append(item)
                continue
            winner = prefer(seen[hit], item)
            loser = seen[hit] if winner == item else item
            if winner != seen[hit]:
                rewrite(seen[hit], winner)
                items = [winner if (x == loser or same(x, winner)) else x for x in items]
            removed.append((name, winner, loser))
        cleaned.append({'group': name, 'items': items})
    return cleaned, removed


def in_list(items, label):
    return any(same(x, label) for x in (items or []))
