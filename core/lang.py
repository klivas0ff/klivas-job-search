"""Языки вакансий: определение языка и языковые пакеты.

Пакет — файл data/lang/<код>.json. Новый язык = новый файл, код не трогаем:
  markers   — частые слова и характерные буквы, по ним язык и определяется;
  headings  — как в этом языке называются секции (требования / плюсом / задачи / условия);
  knockouts — отсекающие условия: [код, регулярное выражение, подпись];
  aliases   — переводы ключевых слов словаря: id термина -> варианты.
В aliases «*» значит «дальше идёт окончание слова» (тестуванн* = тестування,
тестуванні, тестуванням...), пробел — любой пробел. Украинский и русский сильно
склоняются, поэтому без основ вместо окончаний перевод почти ничего бы не находил.

Английский — базовый: его заголовки, условия и ключевые слова живут в коде и в
data/keywords.json, а en.json только дополняет их.
"""
import json
import os
import re

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LANG_DIR = os.path.join(ROOT, 'data', 'lang')
WORD = re.compile(r'[^\W\d_]+')
CYRILLIC = re.compile(r'[Ѐ-ӿ]')
_CACHE = {}


def packs():
    if 'packs' not in _CACHE:
        out = {}
        if os.path.isdir(LANG_DIR):
            for name in sorted(os.listdir(LANG_DIR)):
                if name.endswith('.json'):
                    with open(os.path.join(LANG_DIR, name), encoding='utf-8') as fh:
                        pack = json.load(fh)
                    out[pack['code']] = pack
        _CACHE['packs'] = out
    return _CACHE['packs']


def alias_regex(alias):
    """«мануальн* тестуванн*» -> регулярка с границами слов для любого алфавита."""
    body = alias.strip().lower().replace('*', r'\w*').replace(' ', r'\s+')
    return re.compile(r'(?<!\w)' + body + r'(?!\w)')


def detect(text):
    """Язык вакансии с учётом смеси: украинский текст с английскими инструментами — норма.

    Возвращает {'primary': 'uk', 'mix': {'uk': 0.8, 'en': 0.2}, 'name': 'украинский'}.
    Доли — по словам каждого алфавита; внутри алфавита язык выбирается по маркерам.
    """
    low = (text or '').lower()
    words = WORD.findall(low)
    if not words:
        return {'primary': 'en', 'mix': {'en': 1.0}, 'name': 'английский'}
    by_script = {'latin': [w for w in words if not CYRILLIC.search(w)],
                 'cyrillic': [w for w in words if CYRILLIC.search(w)]}
    mix = {}
    for script, ws in by_script.items():
        share = len(ws) / len(words)
        if share < 0.08:
            continue
        candidates = [p for p in packs().values() if p.get('script') == script]
        if not candidates:
            continue
        wset = set(ws)
        joined = ' '.join(ws)

        def score(p):
            m = p.get('markers', {})
            return (3 * sum(1 for w in m.get('words', []) if w in wset)
                    + sum(joined.count(ch) for ch in m.get('letters', '')))
        best = max(candidates, key=score)
        mix[best['code']] = round(mix.get(best['code'], 0) + share, 2)
    if not mix:
        mix = {'en': 1.0}
    primary = max(mix, key=mix.get)
    return {'primary': primary, 'mix': mix, 'name': packs().get(primary, {}).get('name_ru', primary)}


def describe(info, ui='ru'):
    """«украинский + английские термины» — на языке интерфейса (ui: en / uk / ru)."""
    from .i18n import CATALOG, t

    def name(code, mixed=False):
        key = 'vl.%s_mix' % code if mixed and ('vl.%s_mix' % code) in CATALOG else 'vl.' + code
        return t(key, ui) if key in CATALOG else packs().get(code, {}).get('name', code)
    rest = [name(c, True) for c in info.get('mix', {}) if c != info['primary']]
    return name(info['primary']) + (' + ' + ', '.join(rest) if rest else '')


def headings():
    """[(вид секции, регулярка)] из всех пакетов. Заголовок — только в начале строки."""
    if 'headings' not in _CACHE:
        out = []
        for pack in packs().values():
            for kind, variants in (pack.get('headings') or {}).items():
                if variants:
                    alt = '|'.join(v.replace('*', r'\w*').replace(' ', r'\s+') for v in variants)
                    out.append((kind, re.compile(r'^\W*(' + alt + r')', re.I)))
        _CACHE['headings'] = out
    return _CACHE['headings']


def knockouts():
    if 'knockouts' not in _CACHE:
        _CACHE['knockouts'] = [(code, pattern, label, pack['code'])
                               for pack in packs().values()
                               for code, pattern, label in (pack.get('knockouts') or [])]
    return _CACHE['knockouts']


def term_aliases():
    """id термина -> [(вариант, регулярка, язык)] из всех пакетов, кроме английского."""
    if 'aliases' not in _CACHE:
        out = {}
        for pack in packs().values():
            for tid, variants in (pack.get('aliases') or {}).items():
                for v in variants:
                    out.setdefault(tid, []).append((v, alias_regex(v), pack['code']))
        _CACHE['aliases'] = out
    return _CACHE['aliases']
