# KLIVAS — Job Search

Локальный инструмент поиска работы: собирает вакансии (агрегаторы и ATS-борды компаний), фильтрует их по вашим правилам,
показывает на одной странице и готовит отклики (CV и сопроводительные) прямо из браузера через расширение Chrome.
Всё работает на вашем компьютере. Данные лежат в папках `data/` и `out/`, в Git они не попадают.

## Что нужно
- Python 3.11+ (только стандартная библиотека, ничего ставить через pip не нужно)
- Chrome (или Firefox) для расширения
- macOS или Linux

## Быстрый старт
```bash
git clone <адрес репозитория> klivas && cd klivas
./setup.sh     # один раз, необязательно: ставит парсер PDF
./run.sh       # запуск -> http://localhost:8765
```
Другой порт: `PORT=8790 ./run.sh`. Настройки можно держать в `.env` (образец: `.env.example`).
Проверить версию Python: `python3 --version` (в macOS из коробки 3.9 — поставьте новее: `brew install python`).

## Первый запуск (пусто — это нормально)
Страницы открываются пустыми с подсказкой «Пока ничего нет». Базы и найденных вакансий в репозитории нет.
1. Откройте http://localhost:8765/app/ — загрузите базовое CV и заполните анкету (роль, уровни, страны).
2. Откройте http://localhost:8765/vacancies/ и нажмите **«Поиск вакансий»**. Автопоиск по расписанию выключен;
   чтобы включить, запустите `SCOUT_CATCHUP=1 ./run.sh`
   (или отдельным процессом: `scout/run-schedule.sh`).
3. Вкладки «Агрегаторы» и «ATS boards» заполнятся по мере поиска.

## Поиск по ATS-бордам (пакет `ats_search`)
Читает публичные списки вакансий 16 ATS-платформ (Greenhouse, Ashby, Lever, Workable, Recruitee, SmartRecruiters,
Personio, Pinpoint, Breezy, BambooHR, JazzHR, Manatal, Comeet, Workday, Zoho, Teamtailor). Реестр бордов: `ats_search/seeds/ats_boards.json`.
```bash
cd ats_search
python3 -m claude_scout.runner.run_ats --seeds seeds/ats_smoke.json --db state/scout.sqlite --max-boards 100   # быстрая проверка, ~20 с
python3 -m claude_scout.runner.run_ats --seeds seeds/ats_boards.json --db state/scout.sqlite --skip-hours 12 --max-boards 100000 --workers 6 --pause 1   # полный обход, часы
SCOUT_DB=state/scout.sqlite SCOUT_PORT=8780 python3 -m claude_scout.web.server   # отдельный просмотр: http://127.0.0.1:8780/vacancies/
```
Подробности: `ats_search/README.md`.

## Поиск v2 (пакет `search_v2`)
Второй поисковик с собственным интерфейсом: Greenhouse, Ashby и все платформы `ats_search` через мост, решения по правилам, витрина результатов.
```bash
cd search_v2 && python3 server.py      # http://127.0.0.1:8776/ (другой порт: V2_PORT=8790)
cd search_v2 && python3 -m unittest    # тесты
```
Его данные лежат в `search_v2/data/` (в Git не попадают).

## Скаут: посты и вакансии с LinkedIn без автоматического сбора
Программа сама ничего с LinkedIn не читает: она разбирает только то, что вы скопировали и вставили.
1. Включите в расширении галочку **«Скаут»**.
2. На странице поиска LinkedIn нажмите ⌘A, ⌘C, затем вставьте (⌘V) в поле расширения.
3. Посты делятся на «Брать», «Глянуть» и «Отсеяно» с причиной. Чтобы отправить пост на вкладку постов, вставьте его ссылку
   («Copy link to post») и нажмите «На доску».
4. Со страницы вакансий (Jobs) подходящие удалённые QA-роли добавляются в список вакансий сразу.

Все разобранное с причинами: http://localhost:8765/scout . Хранится в `data/scout/clip/`.
Правила отбора те же, что у поиска по ATS (`ats_search/claude_scout/policy/screen.py`).

## Расширение для браузера
Нужно, чтобы оценивать вакансию с любой страницы и заполнять анкеты откликов.
1. Запустите сервер (`./run.sh`).
2. Chrome → `chrome://extensions` → включите «Режим разработчика» → «Загрузить распакованное расширение» → выберите папку `extension`.
   Firefox: `about:debugging` → «Загрузить временное дополнение» → `extension/manifest.firefox.json`.
3. Закрепите значок. `1` на значке — на странице есть вакансия, `✓` — она уже сохранена.
4. После обновления кода нажмите на карточке расширения круговую стрелку «Обновить».
Расширение обращается к вашему серверу `http://localhost:8765`. Если запускаете на другом порту, задайте адрес
в хранилище расширения (`klivas_base`); без этого расширение другой порт не найдёт.

## Тесты
```bash
PYTHONPATH=. python3 -m unittest discover -s tests             # продукт
cd ats_search && python3 -I -c "import sys;sys.path.insert(0,'.');import unittest;r=unittest.TextTestRunner(verbosity=0).run(unittest.defaultTestLoader.discover('tests',top_level_dir='.'));sys.exit(not r.wasSuccessful())"   # ats_search
```

## Смена роли (не QA)
Для **Delivery Manager / Program Manager** есть отдельный профиль и полный обход с промежуточными результатами:
[`docs/DELIVERY-PROGRAM-GUIDE.md`](docs/DELIVERY-PROGRAM-GUIDE.md).

По умолчанию фильтры и запросы заточены под QA. Чтобы искать **Product / Project Manager**:
- инструкция: [`docs/PM-ROLE-FORK-GUIDE.md`](docs/PM-ROLE-FORK-GUIDE.md) ← начать отсюда;
- в `ats_search` роль переключается одной переменной: `SCOUT_ROLE=pm` (пакеты в `ats_search/roles/`, шаблон своей роли `_template.json`);
- готовые словари ролей: `data/roles/pm.json` (Product+Project), `pm_product.json`, `pm_project.json`;
- для Automation QA: `docs/AUTOMATION-QA-FORK-GUIDE.md`.

## Конфиденциальность
В репозитории нет личных данных, баз, CV, токенов и сессий. Не добавляйте в Git runtime-`data/` (кроме `data/roles/*.json`), `out/`, `profile/profile.json`, `threads/`.
Образец анкеты: `profile/profile.example.json`.
