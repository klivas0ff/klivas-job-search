"""Вызов уже настроенной модели. Ключ остаётся на машине, в плагин не попадает."""

import json
import os
import re

from core import ai


def _anthropic(key, system, user):
    data = ai._post('https://api.anthropic.com/v1/messages', {
        'model': os.environ.get('AI_MODEL', 'claude-sonnet-4-5'),
        'max_tokens': 1400,
        'system': system,
        'messages': [{'role': 'user', 'content': user}],
    }, {'Content-Type': 'application/json', 'x-api-key': key, 'anthropic-version': '2023-06-01'})
    try:
        return data['content'][0]['text'].strip()
    except (TypeError, KeyError, IndexError):
        return None


def _openai(key, system, user):
    data = ai._post('https://api.openai.com/v1/chat/completions', {
        'model': os.environ.get('AI_MODEL', 'gpt-4o-mini'),
        'max_tokens': 1400,
        'response_format': {'type': 'json_object'},
        'messages': [
            {'role': 'system', 'content': system},
            {'role': 'user', 'content': user},
        ],
    }, {'Content-Type': 'application/json', 'Authorization': 'Bearer ' + key})
    try:
        return data['choices'][0]['message']['content'].strip()
    except (TypeError, KeyError, IndexError):
        return None


def ask(system, user):
    """Текст ответа модели или None, если ключа нет либо вызов не удался."""
    if not system or not user:
        return None
    key = os.environ.get('ANTHROPIC_API_KEY')
    if key:
        return _anthropic(key, system, user)
    key = os.environ.get('OPENAI_API_KEY')
    if key:
        return _openai(key, system, user)
    return None


def parse_json(raw):
    if not raw:
        return None
    text = raw.strip()
    fenced = re.search(r'```(?:json)?\s*(\{.*\})\s*```', text, re.S)
    if fenced:
        text = fenced.group(1)
    start, end = text.find('{'), text.rfind('}')
    if start < 0 or end <= start:
        return None
    try:
        return json.loads(text[start:end + 1])
    except ValueError:
        return None
