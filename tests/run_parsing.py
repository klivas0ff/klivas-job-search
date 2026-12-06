"""Прогон разбора вакансий на сохранённых примерах: сколько требований найдено и какое
совпадение с базовым CV. Запуск: python3 tests/run_parsing.py  (или с --json)."""
import glob
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from core import match, render, store, vacancy as vac  # noqa: E402


def cases():
    for path in sorted(glob.glob(os.path.join(ROOT, 'tests', 'postings', '*.txt'))):
        yield os.path.basename(path)[:-4], open(path, encoding='utf-8').read()
    for path in sorted(glob.glob(os.path.join(ROOT, 'threads', '*', 'vacancy.txt'))):
        if '/_deleted/' in path:
            continue
        yield 'thread:' + os.path.basename(os.path.dirname(path))[:28], open(path, encoding='utf-8').read()


def main():
    cv_text = render.plain_text(store.load_profile())
    out = {}
    for name, text in cases():
        a = vac.analyze(text)
        m = match.match(cv_text, a)
        out[name] = {'must': sorted(r['label'] for r in m['rows'] if r['bucket'] == 'must'),
                     'nice': sorted(r['label'] for r in m['rows'] if r['bucket'] == 'nice'),
                     'context': len(a['context']), 'coverage': m['coverage'], 'must_cov': m['must_coverage'],
                     'inferred': a.get('inferred', False)}
    if '--json' in sys.argv:
        print(json.dumps(out, ensure_ascii=False, indent=1))
        return
    for name, r in out.items():
        print('%-45s must %2d nice %2d ctx %2d  cov %3d%%  must %3d%%%s' % (
            name, len(r['must']), len(r['nice']), r['context'], r['coverage'], r['must_cov'],
            '  (inferred)' if r['inferred'] else ''))
        print('    must:', ', '.join(r['must'])[:200])


if __name__ == '__main__':
    main()
