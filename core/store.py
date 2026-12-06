"""Хранилище тредов: одна папка на вакансию, всё обычными файлами."""
import json
import os
import re
import time

from core.home import data_root

ROOT = str(data_root())
THREADS = os.path.join(ROOT, 'threads')
PROFILE = os.path.join(ROOT, 'profile', 'profile.json')
ORDER = os.path.join(THREADS, 'order.json')
DELETED = os.path.join(THREADS, '_deleted')


def slugify(text):
    s = re.sub(r'[^a-z0-9]+', '-', (text or '').lower()).strip('-')
    return (s[:60] or 'thread')


def load_profile():
    with open(PROFILE, encoding='utf-8') as fh:
        return json.load(fh)


def save_profile(profile):
    write_json(PROFILE, profile)


def read_json(path, default=None):
    if not os.path.exists(path):
        return default
    with open(path, encoding='utf-8') as fh:
        return json.load(fh)


def write_json(path, data):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, 'w', encoding='utf-8') as fh:
        json.dump(data, fh, ensure_ascii=False, indent=2)


def thread_dir(slug):
    return os.path.join(THREADS, slug)


def list_threads():
    if not os.path.isdir(THREADS):
        return []
    out = []
    for name in sorted(os.listdir(THREADS)):
        d = os.path.join(THREADS, name)
        meta_path = os.path.join(d, 'meta.json')
        if os.path.isdir(d) and os.path.exists(meta_path):
            meta = read_json(meta_path, {})
            versions = read_json(os.path.join(d, 'versions.json'), [])
            meta['slug'] = name
            meta['versions'] = len(versions)
            meta['last_coverage'] = versions[-1]['coverage'] if versions else None
            out.append(meta)
    out.sort(key=lambda m: m.get('created', ''), reverse=True)
    order = read_json(ORDER, [])
    if order:
        rank = {slug: i for i, slug in enumerate(order)}
        # новые треды, которых ещё нет в сохранённом порядке, — наверх
        out.sort(key=lambda m: rank.get(m['slug'], -1))
    return out


def save_order(slugs):
    existing = {m['slug'] for m in list_threads()}
    write_json(ORDER, [s for s in slugs if s in existing])


def delete_thread(slug):
    """Мягкое удаление: папка уезжает в threads/_deleted, её можно вернуть руками."""
    src = thread_dir(slug)
    if not slug or '/' in slug or slug.startswith('_') or not os.path.isdir(src):
        raise ValueError('Нет такой вакансии: %s' % slug)
    os.makedirs(DELETED, exist_ok=True)
    target = os.path.join(DELETED, '%s-%s' % (slug, time.strftime('%Y%m%d-%H%M%S')))
    os.rename(src, target)
    order = read_json(ORDER, [])
    if slug in order:
        write_json(ORDER, [s for s in order if s != slug])
    return target


def create_thread(company, role, vacancy_text):
    slug = slugify('%s-%s' % (company, role))
    base = thread_dir(slug)
    n = 2
    while os.path.exists(base):
        base = thread_dir('%s-%d' % (slug, n))
        n += 1
    slug = os.path.basename(base)
    os.makedirs(os.path.join(base, 'out'), exist_ok=True)
    with open(os.path.join(base, 'vacancy.txt'), 'w', encoding='utf-8') as fh:
        fh.write(vacancy_text)
    write_json(os.path.join(base, 'meta.json'), {
        'company': company, 'role': role, 'slug': slug,
        'created': time.strftime('%Y-%m-%d %H:%M'), 'theme': 'editorial',
        'out_skills': True, 'summary_key': '',
    })
    write_json(os.path.join(base, 'cv.json'), load_profile())
    write_json(os.path.join(base, 'versions.json'), [])
    with open(os.path.join(base, 'cover-letter.md'), 'w', encoding='utf-8') as fh:
        fh.write('')
    return slug


def add_version(slug, entry):
    path = os.path.join(thread_dir(slug), 'versions.json')
    versions = read_json(path, [])
    entry['version'] = len(versions) + 1
    entry['date'] = time.strftime('%Y-%m-%d %H:%M')
    versions.append(entry)
    write_json(path, versions)
    # снимок CV этой версии: без него старую версию нельзя пересчитать под вакансию
    snap_dir = os.path.join(thread_dir(slug), 'cv-versions')
    os.makedirs(snap_dir, exist_ok=True)
    cv = read_json(os.path.join(thread_dir(slug), 'cv.json'), None)
    if cv is not None:
        write_json(os.path.join(snap_dir, 'v%d.json' % entry['version']), cv)
    return entry
