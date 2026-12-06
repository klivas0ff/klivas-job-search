# ats_search — поиск QA-вакансий по ATS-бордам и открытым агрегаторам

Самостоятельный пакет (Python 3.11+, только стандартная библиотека). Читает публичные списки вакансий 16 ATS-платформ и
открытые ленты агрегаторов, режет их правилами QA-фильтра и складывает в SQLite.

## Состав
| Папка | Что внутри |
|---|---|
| `claude_scout/channels/ats.py` | адаптеры 16 платформ: greenhouse, ashby, lever, workable, recruitee, smartrecruiters, personio, pinpoint, breezy, bamboohr, jazzhr, manatal, comeet, workday, zoho, teamtailor; отпечатки адресов для поиска новых бордов |
| `claude_scout/channels/boards.py` | открытые агрегаторы (`SOURCES`) |
| `claude_scout/discovery/` | поиск новых бордов: индекс Common Crawl, sitemap, адреса из текстов вакансий, сайты работодателей |
| `claude_scout/policy/` | решение по вакансии: `decide` (первый этап) и `screen` (второй: GREEN/YELLOW/LIKELY/RED) |
| `claude_scout/runner/` | `run_ats` (обход бордов), `run_boards` (агрегаторы), `redecide` (пересчёт решений), `check_links` |
| `claude_scout/bridge.py` | переходник к плоским строкам Cursor v2: `fetch_board`, `fetchers()` |
| `claude_scout/web/` | просмотр: вкладки «Агрегаторы» и «ATS boards» (`python -m claude_scout.web.server`) |
| `seeds/ats_boards.json` | реестр: 43 420 борда, найденных к 2026-12-06 |
| `seeds/ats_smoke.json` | 32 живых борда (по 2 на платформу) для быстрой проверки |
| `tests/` | офлайн-тесты, сеть не нужна |

## Команды (из папки `ats_search`)
```bash
# офлайн-тесты
python3 -I -c "import sys;sys.path.insert(0,'.');import unittest;r=unittest.TextTestRunner(verbosity=0).run(unittest.defaultTestLoader.discover('tests',top_level_dir='.'));sys.exit(not r.wasSuccessful())"
# обход бордов (результат в SQLite, отчёт в runs/<id>/report.json)
python3 -m claude_scout.runner.run_ats --seeds seeds/ats_boards.json --db state/scout.sqlite --skip-hours 12 --max-boards 100000 --workers 6 --pause 1
# просмотр
SCOUT_DB=state/scout.sqlite SCOUT_PORT=8780 python3 -m claude_scout.web.server
```
Данные (`state/`, `runs/`, `*.sqlite`) в Git не попадают.

## Особенности платформ
- Personio: используется `search.json`; XML-лента не используется.
- Ashby: ответ GraphQL кодируется дважды.
- Workday: локаль в адресе не является названием сайта.
- Greenhouse: поле даты в ответе — дата обновления, не публикации.
- PeopleForce не поддерживается; HTTP-клиент не отправляет запросы на `peopleforce.io` (`FORBIDDEN_DOMAINS` в `fetch/http.py`).
- Платформы отвечают 429 при частых запросах: клиент ждёт `Retry-After`, а `run_ats` пропускает платформу после 8 подряд.

## Статусы бордов (`ats_board.status`)
`active` — есть вакансии, `empty` — борд жив, но пуст, `error` — не прочитан (причина в `error`).
