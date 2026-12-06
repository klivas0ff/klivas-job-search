"""Словарь ключевых слов и поиск их в тексте."""
import json
import os
import re

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
KEYWORDS_PATH = os.path.join(ROOT, 'data', 'keywords.json')
_CACHE = {}


def load_terms():
    if 'terms' not in _CACHE:
        with open(KEYWORDS_PATH, encoding='utf-8') as fh:
            data = json.load(fh)
        for term in data['terms']:
            term['_patterns'] = [
                (alias, re.compile(r'(?<![a-z0-9])' + re.escape(alias.strip().lower()) + r'(?![a-z0-9])'))
                for alias in term['aliases']
            ]
        _CACHE['terms'] = data['terms']
    return _CACHE['terms']


def find_in(flat_text):
    """Что из словаря встречается в тексте. Возвращает id -> детали совпадения.

    Кроме английских вариантов из keywords.json ищутся переводы из языковых пакетов
    (data/lang/*.json). В 'langs' — на каких языках термин нашёлся: так видно, что
    «мануальне тестування» в вакансии и «Manual testing» в CV — одно и то же.
    """
    from . import lang
    extra = lang.term_aliases()
    found = {}
    for term in load_terms():
        hits, total, langs = [], 0, set()
        for alias, pattern in term['_patterns']:
            n = len(pattern.findall(flat_text))
            if n:
                hits.append(alias)
                total += n
                langs.add('en')
        for alias, pattern, code in extra.get(term['id'], []):
            n = len(pattern.findall(flat_text))
            if n:
                hits.append(alias)
                total += n
                langs.add(code)
        if hits:
            found[term['id']] = {
                'id': term['id'], 'label': term['label'], 'cat': term['cat'],
                'matched_aliases': hits, 'count': total, 'langs': sorted(langs),
            }
    return found


# Категории именованных продуктов: их легко принять за область опыта
PRODUCT_CATS = {'tool', 'automation', 'lang', 'devops'}
PLATFORM_CATS = {'platform'}


def kind_of(cat):
    """product — конкретный продукт (Jira, QA Sphere, Charles);
    platform — платформа; skill — навык, тип тестирования, процесс, домен."""
    if cat in PRODUCT_CATS:
        return 'product'
    if cat in PLATFORM_CATS:
        return 'platform'
    return 'skill'


def term_by_id(term_id):
    for term in load_terms():
        if term['id'] == term_id:
            return term
    return None
