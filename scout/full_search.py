"""Full Delivery/Program search, with a resumable role-specific DB and live exports."""
from __future__ import annotations

import json
import os
import re
import sqlite3
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

from scout import run_control
from scout.role_filter import is_role_title
from scout.v2_page import load_v2_payload, write_v2

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "out" / "scout"
HOME = ROOT / "ats_search"
DB = HOME / "state" / "delivery_program.sqlite"
SEEDS = OUT / "full-delivery-seeds.json"


def write_json(path, data):
    tmp = path.with_suffix(f".{os.getpid()}.tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    tmp.replace(path)


def cv_priority(title, text):
    """Order by evidence of CV overlap; this is not a hiring probability."""
    terms = [(r"\bsap\b|signavio", 10, "SAP / Signavio"),
             (r"\bai\b|artificial intelligence|agentic|generative|\bmcp\b", 7, "AI transformation"),
             (r"engineering|software|technical", 5, "Engineering delivery"),
             (r"portfolio|budget|forecast|commercial", 3, "Portfolio / budgets"),
             (r"stakeholder|client|customer engagement", 3, "Client leadership"),
             (r"java|spring|kubernetes|\bgcp\b|ci/cd", 3, "Technical stack"),
             (r"agile|scrum|safe\b|raid\b", 2, "Delivery practices")]
    hits = [(weight, label) for pattern, weight, label in terms if re.search(pattern, title + "\n" + text, re.I)]
    return sum(weight for weight, _ in hits), [label for _, label in hits]


def export_results():
    if not DB.exists():
        return {"boards": 0, "accepted": 0, "review": 0, "jobs": [], "posts": 0}
    with sqlite3.connect(f"file:{DB}?mode=ro", uri=True, timeout=30) as conn:
        conn.row_factory = sqlite3.Row
        if not conn.execute("SELECT 1 FROM sqlite_master WHERE name='document'").fetchone():
            return {"boards": 0, "accepted": 0, "review": 0, "jobs": [], "posts": 0}
        boards = conn.execute('SELECT COUNT(*) FROM ats_board').fetchone()[0]
        raw_count = conn.execute('SELECT COUNT(*) FROM raw_candidate').fetchone()[0]
        statuses = dict(conn.execute('SELECT status,COUNT(*) FROM ats_board GROUP BY status').fetchall())
        rows = conn.execute("""
          SELECT d.*,x.decision,x.reason_codes,x.workplace,x.country FROM document d
          JOIN decision x ON x.document_id=d.id
          WHERE x.id=(SELECT MAX(id) FROM decision WHERE document_id=d.id)
            AND d.id=(SELECT MAX(id) FROM document WHERE url=d.url)
        """).fetchall()
    jobs, review = [], []
    for row in rows:
        if not is_role_title(row['title']):
            continue
        score, evidence = cv_priority(row['title'] or '', row['text'] or '')
        source = row['source'] or ''
        item = {'title': row['title'], 'url': row['url'], 'company': row['company'],
                'location': row['location'], 'workplace': row['workplace'] or 'unknown',
                'geo': row['country'] or '', 'ats': source.split(':')[0], 'kind': 'pm',
                'channel': 'ats' if ':' in source else 'boards', 'sources': [source],
                'foundAt': row['fetched_at'], 'cv_priority': score, 'cv_overlap': evidence,
                'decision': row['decision'], 'reason_codes': json.loads(row['reason_codes'])}
        if row['decision'] == 'accepted':
            jobs.append(item)
        elif row['decision'] == 'uncertain' or any('language' in code for code in item['reason_codes']):
            # A language/eligibility question is not a confirmed match to the CV.
            review.append(item)
    jobs.sort(key=lambda j: (-j['cv_priority'], j['title'] or '', j['company'] or ''))
    review.sort(key=lambda j: -j['cv_priority'])
    atsjobs = [j for j in jobs if j['channel'] == 'ats']
    payload = load_v2_payload(OUT)
    payload['jobs'] = [j for j in jobs if j['channel'] != 'ats']
    payload['role_id'] = 'delivery_program'
    payload['generated'] = datetime.now(timezone.utc).isoformat()
    write_v2(OUT / 'v2.html', payload)
    write_json(OUT / 'v3-jobs.json', {'jobs': atsjobs, 'role_id': 'delivery_program'})
    write_json(OUT / 'delivery-program-review.json', {'jobs': review, 'note': 'Нужна проверка языка, географии или полного текста; это не подтверждённые совпадения.'})
    summary = {'boards': boards, 'accepted': len(jobs), 'review': len(review), 'raw_postings': raw_count,
               'board_statuses': statuses, 'updated_at': datetime.now(timezone.utc).isoformat()}
    write_json(OUT / 'full-search-summary.json', summary)
    return summary


def run():
    OUT.mkdir(parents=True, exist_ok=True)
    DB.parent.mkdir(parents=True, exist_ok=True)
    if not SEEDS.exists():
        SEEDS.write_text((HOME / 'seeds' / 'ats_boards.json').read_text())
    total = len(json.loads(SEEDS.read_text())['boards'])
    env = {**os.environ, 'SCOUT_ROLE': 'delivery_program'}
    commands = {
        'ats': [sys.executable, '-u', '-m', 'claude_scout.runner.run_ats', '--seeds', str(SEEDS),
                '--db', str(DB), '--skip-hours', '12', '--max-boards', '100000', '--workers', '16', '--pause', '1'],
        'aggregators': [sys.executable, '-u', '-m', 'claude_scout.runner.run_boards', '--db', str(DB), '--pause', '1'],
    }
    if os.environ.get('SCOUT_SKIP_AGGREGATORS') == '1':
        commands.pop('aggregators')
    processes, logs = {}, []
    try:
        for channel, command in commands.items():
            log = (OUT / f'full-{channel}.log').open('a')
            logs.append(log)
            processes[channel] = subprocess.Popen(command, cwd=HOME, env=env, stdout=log, stderr=subprocess.STDOUT)
        write_json(OUT / 'full-search-processes.json', {'supervisor': os.getpid(), 'workers': {k: p.pid for k,p in processes.items()}, 'boards': total})
        last_export = 0
        summary = {'boards': 0, 'accepted': 0, 'review': 0}
        while any(p.poll() is None for p in processes.values()):
            if time.monotonic() - last_export >= 15:
                summary = export_results()
                last_export = time.monotonic()
                print(json.dumps(summary, ensure_ascii=False), flush=True)
            active = ', '.join(k for k,p in processes.items() if p.poll() is None)
            failures = [name for name,proc in processes.items() if proc.poll() not in (None, 0)]
            warning = f" · ошибка источника: {', '.join(failures)}" if failures else ''
            with run_control._thread_lock:
                state = run_control.load_state()
                if 'aggregators' not in processes:
                    state['channels']['aggregators']['state'] = 'done'
                for channel, proc in processes.items():
                    code = proc.poll()
                    state['channels'][channel]['state'] = 'running' if code is None else 'done' if code == 0 else 'error'
                run_control.save_state(state)
            run_control.publish_progress(channel='ats', done=summary['boards'], total=total,
                label=f"Delivery / Program · найдено {summary['accepted']} · уточнить {summary['review']} · {active}{warning}")
            time.sleep(5)
        summary = export_results()
        failures = {name: p.returncode for name,p in processes.items() if p.returncode}
        if failures:
            raise RuntimeError(f'Часть источников завершилась с ошибкой: {failures}; результаты сохранены, см. full-*.log')
        return {'added_jobs': summary['accepted'], 'added_posts': 0, 'report': summary}
    finally:
        for proc in processes.values():
            if proc.poll() is None:
                proc.terminate()
        for log in logs:
            log.close()


if __name__ == '__main__':
    run_control.set_runner(run)
    run_control._worker('full-delivery-program')
