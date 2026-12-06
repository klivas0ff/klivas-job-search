"""Необязательный мостик к внешнему AI — только для перевода заметок на английский.

Ключа нет — всё работает, просто заметка уходит в очередь на перевод
(threads/<тред>/translate-queue.md), и её переводит любой AI-инструмент вручную.
Ключ есть (ANTHROPIC_API_KEY или OPENAI_API_KEY) — перевод делается сразу.
"""
import json
import os
import urllib.error
import urllib.request

TIMEOUT = 30
PROMPT = ("Rewrite the following note as one short, professional English phrase for a CV. "
          "Keep the facts exactly as given, invent nothing, no first person, no quotes. "
          "Answer with the phrase only.\n\nNote: ")


def available():
    return bool(os.environ.get('ANTHROPIC_API_KEY') or os.environ.get('OPENAI_API_KEY'))


def to_english(text):
    """Возвращает английскую формулировку или None, если ключа нет / вызов не удался."""
    text = (text or '').strip()
    if not text:
        return None
    key = os.environ.get('ANTHROPIC_API_KEY')
    if key:
        return _anthropic(key, PROMPT + text)
    key = os.environ.get('OPENAI_API_KEY')
    if key:
        return _openai(key, PROMPT + text)
    return None


def _post(url, payload, headers):
    req = urllib.request.Request(url, json.dumps(payload).encode('utf-8'), headers)
    try:
        with urllib.request.urlopen(req, timeout=TIMEOUT) as resp:
            return json.loads(resp.read().decode('utf-8'))
    except (urllib.error.URLError, urllib.error.HTTPError, TimeoutError, ValueError):
        return None


def _anthropic(key, prompt):
    data = _post('https://api.anthropic.com/v1/messages', {
        'model': os.environ.get('AI_MODEL', 'claude-sonnet-4-5'),
        'max_tokens': 300,
        'messages': [{'role': 'user', 'content': prompt}],
    }, {'Content-Type': 'application/json', 'x-api-key': key, 'anthropic-version': '2023-06-01'})
    try:
        return data['content'][0]['text'].strip()
    except (TypeError, KeyError, IndexError):
        return None


def _openai(key, prompt):
    data = _post('https://api.openai.com/v1/chat/completions', {
        'model': os.environ.get('AI_MODEL', 'gpt-4o-mini'),
        'max_tokens': 300,
        'messages': [{'role': 'user', 'content': prompt}],
    }, {'Content-Type': 'application/json', 'Authorization': 'Bearer ' + key})
    try:
        return data['choices'][0]['message']['content'].strip()
    except (TypeError, KeyError, IndexError):
        return None
