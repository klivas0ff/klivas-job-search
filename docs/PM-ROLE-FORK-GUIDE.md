# Поиск под роль PM (Product / Project Manager) и под любую другую роль

Для кого: друг или коллега, который клонирует репозиторий и хочет искать не QA, а менеджера продукта или проектов.
Что получится: те же агрегаторы, те же ATS-борды, тот же интерфейс и отклики, но вместо тестировщиков в выдаче Product Manager,
Project Manager, Product Owner, Program/Delivery Manager и соседи. Тем же способом можно переключить поиск на любую другую роль.
Аналог для автоматизаторов: `docs/AUTOMATION-QA-FORK-GUIDE.md`.

Документ читается сверху вниз. Если нужно только запустить: §1. Если нужно понять, что и где менять: §3–§5. Словарь слов на разных языках: §6.

---

## 1. Быстрый старт (10 минут)

```bash
git clone https://github.com/klivas0ff/klivas-job-search.git klivas && cd klivas
./setup.sh && ./run.sh                      # http://localhost:8765, страницы пустые: «Пока ничего нет»
```
1. Анкета. В `http://localhost:8765/app/` загрузите CV и заполните анкету, либо скопируйте `profile/profile.example.json` в `profile/profile.json`
   (в Git он не попадёт) и впишите свою роль: `title` и `title_variants` (шаблон в §8). Без этого проверка «подходит ли вакансия» будет сравнивать вас с QA.
2. Выберите роль. Одно значение, и оно одинаково называется в обоих поисковиках:
   - **ATS-поиск (`ats_search`)**: переменная окружения `SCOUT_ROLE=pm` (или `pm_product`, `pm_project`). Это работает сразу, правок кода не нужно.
   - **Основной поиск (`scout/`) и `search_v2/`**: скопируйте `docs/examples/scout-settings-pm.json` → `data/scout/settings.json` (`role_id: pm`). Переключатель уже в коде (§4).
3. Запустите ATS-поиск (проверка на 32 бордах, ~20 секунд):
   ```bash
   cd ats_search
   SCOUT_ROLE=pm python3 -m claude_scout.runner.run_ats --seeds seeds/ats_smoke.json --db state/scout.sqlite --max-boards 100 --workers 4 --pause 1
   SCOUT_ROLE=pm SCOUT_DB=state/scout.sqlite SCOUT_PORT=8780 python3 -m claude_scout.web.server    # http://127.0.0.1:8780/vacancies/
   ```
   Ожидание: в `ats_board` 32 борда `active`, среди документов есть Product/Project Manager (на моём прогоне: Product Manager в XTB, Project Manager в Client Accelerators, Digital Product Manager в Allstate), нет «QA Engineer».
4. Полный обход (часы): `SCOUT_ROLE=pm python3 -m claude_scout.runner.run_ats --seeds seeds/ats_boards.json --db state/scout.sqlite --skip-hours 12 --max-boards 100000 --workers 6 --pause 1`.
5. В основном продукте на `/vacancies/` нажмите «Поиск вакансий». Автопоиск выключен (`SCOUT_CATCHUP=0`), включить: `SCOUT_CATCHUP=1 ./run.sh`.
6. Расширение Chrome (оценка вакансии с любой страницы): `chrome://extensions` → режим разработчика → «Загрузить распакованное» → папка `extension/`.

Если старая база осталась от QA-поиска, удалите локальные `*.sqlite` (`ats_search/state/`, `data/`): они содержат решения по другой роли.

---

## 2. Как устроен поиск роли

Три слоя, которые зависят от роли, и один, который не зависит.

| Слой | Что решает | Где лежит |
|------|------------|-----------|
| 1. Словарь заголовков | «это вообще наша роль?» (keep) и «похоже, но не наша» (drop) | `ats_search/roles/<id>.json` (`title_keep`, `title_drop`); `data/roles/<id>.json` для `scout/` |
| 2. Правила по тексту | отсев по автоматизации, «не программное QA», уровни | `policy/signals.py`, `policy/decide.py` |
| 3. Источники и запросы | какими словами спрашивать агрегаторы, Workday, sitemap | `roles/<id>.json` → `queries`, `slug_bits` |
| Не зависит от роли | география, remote/hybrid/onsite, язык описания, право на работу, закрытые вакансии, дедупликация, интерфейс, отклики | общий код |

Идея: роль это набор данных (JSON), а не код. Чтобы искать другую роль, меняется только файл.

---

## 3. Что переключается одной переменной (`ats_search`, уже сделано и проверено тестами)

`SCOUT_ROLE=<id>` читает `ats_search/roles/<id>.json`. Без переменной работает исходный QA-режим, ничего не меняется.

| Что | Для не-QA роли |
|-----|----------------|
| Какие заголовки брать | `title_keep` минус `title_drop` (вместо QA/tester) |
| Что считается «старшим уровнем» | `senior_plus` из пакета. В QA-режиме слово `manager` считается признаком senior; у менеджерских ролей это сама должность, поэтому без этого `Junior Project Manager` не отсеивался бы |
| Уровни | `reject_junior`, `reject_middle` (в PM-пакетах junior отсеивается, middle пропускается) |
| Отключены правила, которые имеют смысл только для QA | automation (`automation_primary`), «не программное QA» (`not_software_qa`), `manual`-сигнал |
| Слова для агрегаторов | `queries`: Djinni, Remotive (категория), Jobicy, Jobtech (Швеция), Cypruswork, Workday |
| Слова в адресах sitemap | `slug_bits` |

Готовые пакеты: `pm` (Product и Project вместе, для первого прогона), `pm_product`, `pm_project`, `_template` (шаблон своей роли).

Формат `roles/<id>.json`:
```json
{
 "role_id": "pm",
 "display_name": "Product + Project manager",
 "is_qa": false,
 "title_keep": "product manager|product owner|project manager|...",
 "title_drop":  "product marketing|account manager|construction|...",
 "senior_plus": "senior|lead|principal|head|director|vp|...",
 "reject_junior": true,
 "reject_middle": false,
 "slug_bits": "(?:^|[-/_.,])(?:product-manager|project-manager)(?:[-/_.,]|$)",
 "queries": {"djinni": ["Product+Manager"], "remotive_category": "product", "jobicy": ["product%20manager"],
             "jobtech": ["produktchef"], "cypruswork": "Product%20Manager", "workday": ["product manager"]}
}
```
Регулярные выражения нечувствительны к регистру. Всё внутри `title_keep` это варианты через `|`. Ошибка в имени роли или пустой `title_keep` останавливает запуск с понятным сообщением.

Своя роль (например Business Analyst, UX Designer, Data Analyst): `cp ats_search/roles/_template.json ats_search/roles/ba.json`, заполнить `title_keep`/`title_drop`/`queries`, запустить `SCOUT_ROLE=ba`. Проверка из §9 работает так же.

---

## 4. Основной поиск (`scout/`) и `search_v2` — переключатель роли (сделано)

Один модуль: `scout/role_filter.py`. Читает `role_id` из `data/scout/settings.json` и пакет `data/roles/<id>.json` (те же `title_keep` / `title_drop` / queries, что в `ats_search/roles`).

Как включить:
```bash
mkdir -p data/scout
cp docs/examples/scout-settings-pm.json data/scout/settings.json
# или вручную: {"role_id":"pm","levels":["mid","senior","lead","head"], ...}
```
ID пакетов совпадают с ATS: `pm` | `pm_product` | `pm_project`. Уровни согласованы с Claude: junior отсекаем, middle оставляем (`reject_junior: true`, `reject_middle: false` / `drop_junior: true`).

| Стек | Файл | Статус |
|------|------|--------|
| scout | `scout/role_filter.py` | **новый** — `is_role_title`, `linkedin_words`, `query_catalog`, `post_queries`, `url_role_bits` |
| scout | `scout/v2_match.py` | `is_software_tester` / `dropped` / `job_kind` — ветка PM |
| scout | `scout/search_b.py` | `filter_keep` + LinkedIn words из пакета |
| scout | `scout/pipeline/queries.py` | `QUERY_CATALOG_QA` + `active_catalog()` |
| scout | `scout/post_queries.py` | `QUERIES_QA` + `active_queries()` |
| scout | `scout/post_page.py` | берёт `active_queries()` |
| scout | `scout/qa_hunt.py` | URL bits из роли |
| scout | `scout/qa_match.py` / `role_pack.py` | без ломки API |
| search_v2 | `search_v2/policy.py` | PM: `rejected:not_role`, без automation/not_qa; junior без ложного `associate` |
| тесты | `tests/test_role_filter_pm.py` | 3 теста OK |

Ещё можно добить позже (не блокирует первый PM-поиск): `scout/hiring.py`, `scout/v2_posts.py` (свои QA hiring-фразы), `core/terms.py` / `letter.py` / intel (формулировки CV/писем), подсказки в `app/static` и `extension/*`.

Найти хвосты: 
```bash
grep -rnE "QA_TITLE|is_software_tester|QUERY_CATALOG|QA_BITS|hiring.*QA|Manual QA" scout search_v2 core --include=*.py
```

---

## 5. Правила: что оставить, что выключить, что добавить

Оставить как есть: гео и remote/hybrid, язык описания (польские и немецкие описания отсекаются), право на работу, закрытые вакансии, junior-отсев (в PM-пакетах `reject_junior: true`), дедупликация.

Выключить для PM: automation / SDET / hands-on, «Manual QA bias» в словах запросов LinkedIn, `not_qa` как единственный критерий, `/qa` в Remotive и `QA_SLUG` в sitemap (уже заменены пакетом).

Изменить для PM:
- Уровень: `Senior`, `Lead`, `Head of`, `Director`, `VP`, `Principal`, `Group`, `Chief`. Слово `Manager` не уровень. `Associate Product Manager` это начальный уровень, а `Associate Director` нет; пакет это различает.
- Средний уровень (`Mid-level`) в PM-пакетах пропускается. Нужен только senior: поставьте `"reject_middle": true`.
- Домен. У менеджеров проектов много нетехнических вакансий (стройка, клиника, логистика, ресторан, event). Они вынесены в `title_drop`. Если ищете только ИТ, добавьте в `title_drop` `manufacturing|retail|healthcare` и т.п.
- Соседние роли решайте сознательно: `Scrum Master`, `Agile Coach`, `Release Manager`, `Delivery Manager`, `Implementation Manager`, `PMO`. Они в пакете `pm_project`; уберите из `title_keep`, если не нужны.

Идеи, которые стоит добавить позже (не реализованы):
- ключевые слова текста для оценки (PMP, Scrum, SAFe, SQL, OKR, Jira, roadmap) вместо тестовых (Selenium, Playwright): `skill_hints` в пакете `data/roles/*.json`;
- отдельный фильтр «ИТ-домен» по тексту (software, SaaS, platform) для Project Manager;
- понижение вакансий «PM в агентстве» (клиентские проекты) или, наоборот, их повышение.

---

## 6. Словарь

### 6.1 Английский: названия

**Product:** Product Manager, Senior Product Manager, Lead Product Manager, Principal Product Manager, Group Product Manager, Associate Product Manager (начальный уровень),
Technical Product Manager, Digital Product Manager, Platform Product Manager, Growth Product Manager, Product Owner, Product Lead, Head of Product,
Director of Product, VP Product / Vice President of Product, Chief Product Officer (CPO), Product Operations Manager / Product Ops, Product Management (в названии отдела).

**Project / Program / Delivery:** Project Manager, Senior Project Manager, Technical Project Manager, IT Project Manager, Software Project Manager, Project Lead, Project Director,
Program Manager, Programme Manager, Technical Program Manager, Portfolio Manager, Delivery Manager, Delivery Lead, Head of Delivery, Delivery Director,
Implementation Manager, Engagement Manager, Transformation Manager, Release Manager, PMO Manager.

**Agile (соседнее, брать осознанно):** Scrum Master, Agile Coach, Agile Project Manager, Agile Delivery Lead.

**Сокращения (опасные, одних недостаточно):** PM (Product или Project, а ещё «Prime Minister», «Preventive Maintenance»), PO, TPM (Technical Program/Product Manager),
GPM, CPO, SPM, PMO. Используйте только вместе с полным названием, а не как единственный критерий. В пакете `tpm`, `pmo`, `cpo` ловятся только как отдельные слова.

### 6.2 Регулярное выражение для заголовка (keep)
```text
product manager|product owner|product lead|head of product|director of product|vp(?: of)? product|vice president(?: of)? product|
chief product officer|product management|product operations|product ops|group product|technical product|
project manager|project lead|project director|program(?:me)? manager|portfolio manager|delivery manager|delivery lead|head of delivery|
implementation (?:project )?manager|engagement manager|scrum master|agile (?:coach|project manager|delivery)|release manager|
(?<![a-z])tpm(?![a-z])|(?<![a-z])pmo(?![a-z])
```
Полная версия на 8 языках лежит в `ats_search/roles/pm.json`.

### 6.3 Другие языки (названия и фразы для постов)

| Язык | Product | Project / Program / Delivery |
|------|---------|------------------------------|
| Русский | продакт-менеджер, менеджер по продукту, менеджер продукта, руководитель продукта, владелец продукта, директор по продукту, head of product | проджект-менеджер, менеджер проекта, менеджер по проектам, руководитель проекта, руководитель программы, менеджер программы, руководитель отдела проектов |
| Українська | менеджер з продукту, менеджер продукту, власник продукту, керівник продукту | менеджер проєкту, керівник проєкту, менеджер програми |
| Polski | menedżer produktu, kierownik produktu, product owner | kierownik projektu, manager projektu, menedżer projektu, koordynator projektu |
| Deutsch | Produktmanager(in), Produktchef, Product Owner | Projektmanager(in), Projektleiter(in), Projektleitung |
| Français | chef de produit, responsable produit | chef de projet, responsable de projet |
| Español / Português | gerente de producto, responsable de producto, gestor de produto | gerente de proyecto, jefe de proyecto, gerente de projeto |
| Svenska | produktägare, produktchef | projektledare |

Фразы для поиска постов (замена `scout/post_queries.py`):
```text
EN  "hiring" "product manager" | "hiring" "project manager" | "we're hiring" "product owner" | "we are looking for" "product manager" | "open role" "head of product"
RU  "ищем" "продакт" | "ищем" "проджект" | "открыта вакансия" "Product Manager" | "в команду" "менеджер проекта"
UA  "шукаємо" "Product Manager" | "до команди" "Project Manager" | "відкрита вакансія" "менеджер проєкту"
PL  "szukamy" "Product Managera" | "rekrutujemy" "Project Manager" | "poszukujemy" "kierownika projektu"
DE  "wir suchen" "Product Manager" | "wir suchen" "Projektleiter"
```

### 6.4 Что отбрасывать (`title_drop`, частый мусор рядом с PM)
product marketing, product analyst, product designer, product specialist/support, marketing manager, brand manager, account manager, customer success, community manager,
office/property/facility/site/estate manager, construction, civil, real estate, QA/Test/Quality manager, engineering manager, software engineer/developer,
recruiter, talent acquisition, sales, business development, HR/people manager, logistics, supply chain, production/plant/store manager, restaurant, hotel, event, content, social media,
clinical, pharma, mechanical, electrical, warehouse, fleet, maintenance, intern, trainee.

### 6.5 Каталог запросов (замена `QUERY_CATALOG`, `LI_WORDS`)
```text
required:  Product Manager, Senior Product Manager, Product Owner, Project Manager, Senior Project Manager, Program Manager
extension: Technical Product Manager, Head of Product, Delivery Manager, Technical Project Manager, Scrum Master (по желанию)
```
По каналам (уже в `roles/pm.json` → `queries`): Djinni `Product+Manager`, `Project+Manager`, `Product+Owner`; Remotive категория `product`
(для проектных `project-management`); Jobicy `product manager`, `project manager`, `product owner`, `scrum master`; Jobtech `product manager`, `produktägare`, `projektledare`, `produktchef`;
Cypruswork `Manager`; Workday `product manager`, `project manager`, `product owner`, `program manager`.
Правило: сначала широкая выдача, затем сужение пакетом (`pm_product` или `pm_project`).

### 6.6 Слова в адресах страниц (sitemap, `slug_bits`)
`product-manager, product-owner, product-lead, head-of-product, technical-product-manager, director-of-product, project-manager, program-manager, delivery-manager, scrum-master, technical-project-manager, it-project-manager`

---

## 7. Product или Project: как не смешать
| | Product | Project |
|--|---------|---------|
| Суть | что строить, зачем, метрики | как доставить: срок, риски, бюджет |
| Пакет | `pm_product` | `pm_project` |
| Берём | Product Manager, PO, Head of Product | Project/Program/Delivery Manager |
| Отбрасываем | Project Manager, PMM | Product Manager, строительный PM |

Пакет `pm` включает оба семейства, чтобы человек сразу увидел поток вакансий. Потом сузьте: `SCOUT_ROLE=pm_product` и `role_id: pm_product`.

---

## 8. Анкета, CV и письма

Шаблон `profile/profile.json` (не коммитить; образец с вымышленными данными):
```json
{
  "full_name": "Andrey Example",
  "email": "you@example.com",
  "location": "Warsaw, Poland",
  "title": "Senior Product Manager",
  "title_variants": ["Product Manager", "Product Owner", "Project Manager"],
  "seniority": ["senior", "lead"],
  "years_experience": 7,
  "work_preference": ["remote", "hybrid"],
  "languages": ["English", "Russian"],
  "skills": ["Roadmap", "Discovery", "User research", "OKR", "Metrics", "Stakeholder management", "PRD", "Backlog", "Agile", "Jira"]
}
```
Для Project: `title: "Senior Project Manager"`, навыки: risk management, RAID log, budget, timeline, PMP, Prince2, MS Project, stakeholder reporting.
В коде проверьте и замените формулировки под QA: `core/terms.py` (словарь навыков), `core/tailor.py` и `core/letter.py` (шаблон письма), `core/intel/prompt.py` и `rules.py`.

---

## 9. Проверка: «ищет менеджера, а не тестировщика»
1. Тесты: `cd ats_search && python3 -I -c "import sys;sys.path.insert(0,'.');import unittest;r=unittest.TextTestRunner(verbosity=0).run(unittest.defaultTestLoader.discover('tests',top_level_dir='.'));sys.exit(not r.wasSuccessful())"` → `Ran 141 tests OK` (в том числе 7 на смену роли).
2. Заголовки: `SCOUT_ROLE=pm python3 -c "from claude_scout.runner.run_ats import qa_family as f; print([f(t) for t in ['Senior Product Manager','QA Engineer','Construction Project Manager']])"` → `[True, False, False]`.
3. Живая проверка: команда из §1 п.3; в `ats_board` 32 строки `active`, в `document` есть заголовки Product/Project, нет QA/Tester/SDET.
4. Уровни: `Junior Project Manager` → `rejected:level_junior`; `Associate Director of Product` принят.
5. Основной поиск (`scout/`, `search_v2`):
   ```bash
   mkdir -p data/scout && cp docs/examples/scout-settings-pm.json data/scout/settings.json
   PYTHONPATH=. python3 -c "from scout import role_filter as r, v2_match as m; print(r.role_id(), [r.is_role_title(t) for t in ['Senior Product Manager','QA Engineer']], m.dropped('Junior Project Manager'), m.dropped('Associate Director of Product'))"
   # ожидание: pm [True, False] True False
   PYTHONPATH=. python3 -m unittest discover -s tests      # 7 тестов OK
   cd search_v2 && python3 -m unittest                      # 20 тестов OK
   ```
   Затем «Поиск вакансий» на `/vacancies/`: в выдаче заголовки Product/Project.

---

## 10. Типичные ловушки
1. В QA-режиме `manager` считался уровнем senior, поэтому `Junior Project Manager` проходил. Для PM используйте `senior_plus` из пакета (уже подключён).
2. `Associate` это junior у Product Manager и это же senior у `Associate Director`. Пакет ловит оба случая.
3. Сокращение `PM` в заголовке даёт много ложных срабатываний (preventive maintenance, prime minister). Не используйте его одно.
4. `Product Manager` в медтехнике или стройке (Medical Devices, Construction PM): они проходят по заголовку, но не те. Добавляйте домены в `title_drop`.
5. Старая база после QA-поиска содержит чужие решения. Удалите локальные `*.sqlite` перед первым PM-поиском.
6. Агрегаторы отдают заголовки на разных языках; фильтр по заголовку включает русские, украинские, польские, немецкие и шведские названия, но не все языки мира. Добавьте свои варианты в `title_keep`.
7. Реестр бордов не нужно менять: это компании, а не роли.
8. Слово `Associate`: у `Associate Product Manager` это начальный уровень, у `Associate Director of Product` нет. Оба стека (`ats_search`, `scout/`) различают их по слову `Director`/`Head`/`VP`.

---

## 11. Что уже сделано и что осталось

**Сделано (Claude + Cursor, в GitHub):**
- `ats_search`: `SCOUT_ROLE` + `policy/role.py` + `ats_search/roles/*.json`, 141 тест OK, живой smoke PM.
- `scout/` + `search_v2`: `role_filter.py`, диспетчер title/queries/posts/URL bits, `search_v2/policy` без QA-knockouts для PM, `tests/test_role_filter_pm.py`.
- Словари: `data/roles/pm*.json` синхронизированы с `ats_search/roles` (`title_keep`/`title_drop`/`slug_bits`).
- Пример настроек: `docs/examples/scout-settings-pm.json`.
- Этот гайд (§1–§10).

**Осталось (не блокирует поиск вакансий):** шаблоны CV/писем и skill-словарь в `core/*` (§8); отдельные hiring-строки в `scout/hiring.py` / `v2_posts.py`; косметика UI/extension.

**Как пользоваться Андрею:** открыть этот файл → §1 → `SCOUT_ROLE=pm` для ATS и `data/scout/settings.json` из `docs/examples/scout-settings-pm.json` для основного поиска.

**Проверено Claude 2026-12-06 после коммита `1068196`:** тесты `ats_search` 141, `scout` 7, `search_v2` 20 — все OK; сканирование на личные данные чистое; наборы слов в `ats_search/roles/pm.json` и `data/roles/pm.json` совпадают (`title_keep`, `title_drop`, `slug_bits`); найдена и исправлена одна неточность: в `scout/` слово `Associate` не считалось начальным уровнем.
