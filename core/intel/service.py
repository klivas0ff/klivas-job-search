"""Кэш разбора: один и тот же текст и та же версия профиля не ходят в модель повторно."""

import hashlib
import json
import os
import threading
from pathlib import Path

from core.intel import model, prompt, rules, schema, view

ROOT = Path(__file__).resolve().parents[2]
PROFILE_PATH = ROOT / 'profile' / 'candidate.json'
CACHE = ROOT / 'data' / 'intel'
_LOCKS = {}
_GUARD = threading.Lock()


def load_profile():
    try:
        data = json.loads(PROFILE_PATH.read_text(encoding='utf-8'))
    except (OSError, ValueError):
        data = {'version': 0}
    data.pop('_note', None)
    return data


def _public_profile(profile):
    """В модель уходит только профессиональный профиль, без контактов."""
    hidden = {'email', 'phone', 'linkedin', 'name'}
    return {key: value for key, value in profile.items() if key not in hidden}


def cache_key(profile, text, company, role):
    body = json.dumps(_public_profile(profile), ensure_ascii=False, sort_keys=True)
    digest = hashlib.sha256()
    digest.update(rules.RULES_VERSION.encode())
    digest.update(b'\n')
    digest.update(str(profile.get('version') or 0).encode())
    digest.update(b'\n')
    digest.update(body.encode())
    digest.update(b'\n')
    digest.update((text or '').strip().encode())
    digest.update(b'\n')
    digest.update((company or '').strip().encode())
    digest.update(b'\n')
    digest.update((role or '').strip().encode())
    return digest.hexdigest()[:32]


def _lock_for(key):
    with _GUARD:
        lock = _LOCKS.get(key)
        if lock is None:
            lock = threading.Lock()
            _LOCKS[key] = lock
        return lock


def _read_cache(key):
    path = CACHE / (key + '.json')
    if not path.is_file():
        return None
    try:
        return json.loads(path.read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return None


def _write_cache(key, payload):
    CACHE.mkdir(parents=True, exist_ok=True)
    path = CACHE / (key + '.json')
    tmp = CACHE / (key + '.tmp')
    tmp.write_text(json.dumps(payload, ensure_ascii=False), encoding='utf-8')
    os.replace(tmp, path)


def _pack(analysis, source, cached, error=''):
    return {
        'ok': True,
        'source': source,
        'cached': cached,
        'error': error,
        'analysis': analysis,
        'view': view.lines(analysis),
        'profile_version': load_profile().get('version') or 0,
    }


def analyze_vacancy(data, profile=None, ask=None):
    data = data or {}
    text = (data.get('text') or '')[:24000]
    company = (data.get('company') or '')[:200]
    role = (data.get('role') or '')[:200]
    if len(text.strip()) < 40 and not (company or role):
        return {'ok': False, 'error': 'empty_text', 'analysis': None, 'view': []}
    profile = profile if profile is not None else load_profile()
    key = cache_key(profile, text, company, role)
    force = bool(data.get('force'))
    with _lock_for(key):
        if not force:
            hit = _read_cache(key)
            if hit and hit.get('analysis'):
                return _pack(hit['analysis'], hit.get('source') or 'cache', True)
        fallback = rules.read(text, company, role, profile)
        source = 'rules'
        error = ''
        analysis = fallback
        caller = ask if ask is not None else model.ask
        if caller is not False:
            system, user = prompt.messages(json.dumps(_public_profile(profile), ensure_ascii=False), text, company, role)
            raw = caller(system, user)
            if raw:
                parsed = model.parse_json(raw)
                checked, err = schema.validate(parsed)
                if checked:
                    if not checked.get('company'):
                        checked['company'] = company or None
                    if not checked.get('job_title'):
                        checked['job_title'] = role or None
                    analysis = checked
                    source = 'model'
                else:
                    error = err or 'invalid_json'
            elif os.environ.get('ANTHROPIC_API_KEY') or os.environ.get('OPENAI_API_KEY'):
                error = 'model_failed'
        _write_cache(key, {'source': source, 'analysis': analysis, 'error': error})
        return _pack(analysis, source, False, error)
