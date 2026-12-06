# PM fork guide — Product / Project Manager

**Для кого:** друг/коллега, который клонирует публичный репозиторий и хочет искать **не QA**, а роли PM (Product Manager, Project Manager, Product Owner и соседние).  
**Аналог для QA Automation:** `docs/AUTOMATION-QA-FORK-GUIDE.md`.

Цель: те же борды и ATS, другой словарь должностей и другие фильтры «своё / чужое».

---

## 0. Быстрый старт (после clone)

```bash
git clone https://github.com/klivas0ff/klivas-job-search.git klivas && cd klivas
./setup.sh && ./run.sh   # http://127.0.0.1:8765
```

1. Скопируй `profile/profile.example.json` → `profile/profile.json` (в Git не попадёт).
2. В профиле поставь свой `title`, например `Senior Product Manager` или `Project Manager`.
3. Включи role pack (см. §1).
4. **Обязательно** поменяй зашитый QA-фильтр в коде (§2) — иначе ATS/search_v2 будут отбрасывать почти всё с `not_qa`.
5. На `/vacancies/` нажми «Поиск вакансий». Автопоиск выключен (`SCOUT_CATCHUP=0`).

Готовые packs уже в репо:

| Файл | Когда брать |
|------|-------------|
| `data/roles/pm.json` | Первый прогон: Product **и** Project вместе |
| `data/roles/pm_product.json` | Только Product / PO / Head of Product |
| `data/roles/pm_project.json` | Только Project / Program / Delivery |
| `data/roles/_schema.json` | Поля JSON, если правишь свой pack |

Локальные настройки (создаются на машине, не в Git):

```json
{
  "role_id": "pm",
  "levels": ["mid", "senior", "lead", "head"],
  "remote": true,
  "hybrid": true,
  "onsite": false,
  "countries": [],
  "role_query": "",
  "ui_lang": "ru"
}
```

Положи это в `data/scout/settings.json` **или** выбери роль в UI `/app/`, если селект ролей уже подхватил packs из `data/roles/`.

---

## 1. Что уже умеет система без правок кода

`scout/role_pack.py` читает `data/roles/<role_id>.json` и отдаёт:

- `include_phrases` / `include_tokens` — что считать «нашим» заголовком (`scout/qa_match.py` → `is_qa_title`, имя историческое);
- `exclude_phrases` / `stubs` — явный мусор;
- `search_queries` / `keywords_seed` / `skill_hints` — подсказки для покрытия и сидов.

Этого **мало** для полного поиска: часть каналов всё ещё жёстко заточена под QA (см. §2).

---

## 2. Карта мест, где зашит QA (менять обязательно)

Приоритет сверху вниз. Пока эти места не тронуты, поиск будет «QA-only», даже с `role_id: pm`.

### 2.1 Фильтр «это вообще наша роль?»

| Стек | Файл | Что сейчас | Что сделать для PM |
|------|------|------------|--------------------|
| Scout | `scout/qa_match.py` | `is_qa_title()` по pack | Оставить; pack уже PM |
| Scout | `scout/v2_match.py` | `is_software_tester()`, `_TESTER`, `_DROP` | Заменить `_TESTER` на PM-семейство **или** ветка `if role_id.startswith("pm")` → `is_pm_title` |
| Scout | `scout/search_b.py` | `filter_keep` зовёт `is_software_tester`; `LI_WORDS` = QA | Свои слова из pack; keep через PM-матчер |
| Scout | `scout/pipeline/queries.py` | `QUERY_CATALOG` = Senior QA / Tester… | Заменить на словарь §4 |
| Scout | `scout/post_queries.py` | hiring-фразы с QA | Заменить на PM hiring (§4.3) |
| Scout | `scout/qa_hunt.py` | `QA_BITS` в URL (`qa`, `tester`…) | Добавить `product-manager`, `project-manager`, `product-owner` |
| Claude ATS | `ats_search/claude_scout/policy/signals.py` | `QA_TITLE`, `NOT_QA_TITLE` | Добавить `PM_TITLE` / `NOT_PM_TITLE` (или обобщить `ROLE_TITLE`) |
| Claude ATS | `ats_search/claude_scout/policy/decide.py` | reject `not_qa` | reject `not_pm` по новым сигналам; **снять** rejects `automation_primary` (к PM не относятся) |
| Claude ATS | `ats_search/claude_scout/runner/run_ats.py` | `qa_family(title)` | `role_family(title)` = PM regex |
| Claude ATS | `ats_search/claude_scout/discovery/sitemaps.py` | `QA_SLUG` | `PM_SLUG` (§4.4) |
| Claude ATS | `ats_search/claude_scout/channels/boards.py` | query `QA`, `tester`, remotive `/qa` | query Product/Project (§3) |
| Claude ATS | `ats_search/claude_scout/channels/ats.py` | Workday words `QA/tester/...` | `product manager`, `project manager`, `product owner` |
| Cursor v2 | `search_v2/policy.py` | `QA_TITLE`, `AUTOMATION_TITLE`, hands-on | `PM_TITLE`; убрать automation knockouts |
| Core | `core/fit.py` | `ROLE_FAMILIES` уже знает `product` | В профиле `title` / `title_variants` должны быть PM, иначе `role_check` даст fail |
| Profile | `profile/profile.json` | пример — Automation QA | Свой title + skills из §5 |

### 2.2 Что можно не трогать сначала

- География / remote / hybrid / junior — логика общая, оставь senior/mid bias.
- Реестр ATS-бордов `ats_search/seeds/ats_boards.json` — это компании, не роли; **не выкидывать**.
- Расширение Chrome — работает от сервера; менять не нужно для смены роли.

### 2.3 Минимальный патч «чтобы хоть что-то нашлось» (чеклист)

1. `data/scout/settings.json` → `"role_id": "pm"` (или `pm_product` / `pm_project`).
2. `scout/pipeline/queries.py` → каталог из §4.1.
3. `scout/search_b.py` → `LI_WORDS` из того же каталога; в `filter_keep` не звать `is_software_tester` для pm.
4. `search_v2/policy.py` → `QA_TITLE` → PM regex из §4.2.
5. `ats_search/.../signals.py` + `decide.py` + `run_ats.qa_family` → семейство PM.
6. `boards.py` / Workday words → PM queries.
7. Перезапуск `./run.sh`, новый поиск (старая sqlite может быть пустой/чужой — можно удалить локальный `*.sqlite`).

После этого на `/vacancies/` должны появляться Product/Project, а не Tester.

---

## 3. Запросы к агрегаторам (те же системы, другие слова)

Подставь вместо QA-сидов:

| Канал (пример) | Было (QA) | Стало (PM) |
|----------------|-----------|------------|
| Remotive | `/remote-jobs/qa` | искать `product` / category product если есть; иначе title-filter после fetch |
| RemoteOK / EU Remote | `?s=QA` | `?s=product+manager` и отдельно `project+manager` |
| Cyprus / Skillshot / Hive | `filter-title=QA` | `Product Manager`, `Project Manager` |
| WeWorkRemotely | `QA`, `QA+Manual` | `Product Manager`, `Project Manager`, `Product Owner` |
| LinkedIn-like words | Senior QA, Manual QA… | §4.1 |
| Workday search words | QA, tester, quality assurance | product manager, project manager, product owner |
| Djinni / DOU helpers | `*_qa` collectors | либо обобщить фильтр title, либо временно отключить UA-QA фиды |

Правило: **сначала широкая выдача с title-фильтром**, потом сужение pack’ом (`pm_product` vs `pm_project`).

---

## 4. Словарь должностей и запросов

### 4.1 English — поисковые фразы (LinkedIn / boards / QUERY_CATALOG)

**Product (required + extension):**

- Product Manager  
- Senior Product Manager  
- Product Owner  
- Technical Product Manager  
- Group Product Manager  
- Lead Product Manager  
- Head of Product  
- Director of Product  
- VP Product / Vice President of Product  
- Chief Product Officer  
- Associate Product Manager  
- Digital Product Manager  
- Product Lead  
- Product Operations Manager / Product Ops  

**Project / Program / Delivery:**

- Project Manager  
- Senior Project Manager  
- Technical Project Manager  
- IT Project Manager  
- Software Project Manager  
- Program Manager  
- Senior Program Manager  
- Delivery Manager  
- Delivery Lead  
- Implementation Manager  
- Agile Project Manager  
- Scrum Master *(соседняя роль — включай сознательно)*  

**Короткие токены (осторожно, много ложных):** `PM`, `PO`, `TPM`, `GPM`, `CPO`, `SPM` — лучше только вместе с контекстом title, не как единственный критерий URL.

### 4.2 English — regex-скелет для title keep

```text
product manager|product owner|product lead|head of product|director of product|
vp(?: of)? product|chief product officer|product management|product ops|
project manager|program manager|delivery manager|delivery lead|
implementation (?:project )?manager|scrum master|agile coach|
technical (?:product|project) manager|group product manager
```

**Title drop (частый мусор рядом с PM):**

```text
product marketing|marketing manager|account manager|customer success|
community manager|office manager|property manager|facility manager|
construction project|civil project|qa manager|test manager|quality manager|
engineering manager|recruiter|talent acquisition|brand manager
```

### 4.3 Russian / Ukrainian — фразы для постов и локальных бордов

**RU**

- продакт менеджер / продакт-менеджер / Product Manager  
- проджект менеджер / проджект-менеджер / Project Manager  
- менеджер продукта / менеджер проекта  
- руководитель продукта / руководитель проекта  
- владелец продукта / Product Owner  
- руководитель программы / program manager  
- ищем продакта / ищем проджекта / открыта вакансия Product Manager  

**UA**

- менеджер з продукту / менеджер продукту  
- менеджер проекту / керівник проєкту  
- власник продукту  
- шукаємо Product Manager / Project Manager  

**Примеры hiring-queries (замена `scout/post_queries.py`):**

```text
"hiring" "product manager"
"hiring" "project manager"
"we're hiring" "product owner"
"we are looking for" "product manager"
"ищем" "продакт"
"ищем" "проджект"
"открыта вакансия" "Product Manager"
"шукаємо" "Product Manager"
"до команди" "Project Manager"
```

### 4.4 URL / sitemap slug bits

```text
product-manager, product_manager, product-owner, project-manager,
program-manager, delivery-manager, head-of-product, scrum-master
```

---

## 5. Шаблон профиля (локально)

`profile/profile.json` (не коммитить):

```json
{
  "full_name": "Andrey Example",
  "email": "you@example.com",
  "phone": "+48 000 000 000",
  "linkedin": "https://www.linkedin.com/in/example",
  "location": "Warsaw, Poland",
  "title": "Senior Product Manager",
  "title_variants": [
    "Product Manager",
    "Product Owner",
    "Project Manager"
  ],
  "seniority": ["senior", "lead"],
  "years_experience": 7,
  "work_preference": ["remote", "hybrid"],
  "languages": ["English", "Russian"],
  "skills": [
    "Roadmap", "Discovery", "User research", "OKR", "Metrics",
    "Stakeholder management", "PRD", "Backlog", "Agile", "Jira"
  ],
  "notes": "Trial PM profile. Replace with real data locally."
}
```

Для чистого Project — `title: "Senior Project Manager"`, skills: risk/RAID/budget/timeline/PMP.

---

## 6. Product vs Project — как не смешать

| | Product | Project |
|--|---------|---------|
| Суть | что строить / зачем / метрики | как доставить / срок / риски / бюджет |
| Pack | `pm_product` | `pm_project` |
| Типичный keep | Product Manager, PO, Head of Product | Project/Program/Delivery Manager |
| Типичный drop | Project Manager*, PMM | Product Manager*, construction PM |

\*В trial-pack `pm.json` оба семейства **включены** специально, чтобы Андрей увидел поток. Потом сузить.

Если пользователь скажет «только Product» — `role_id: pm_product` и исключи project-фразы в queries.

---

## 7. Что оставить из «алгоритмов K (QA)»

Оставь без ломки:

- пайплайн бордов + ATS + дедуп + гео/remote;
- UI vacancies / progress;
- расширение и подготовку отклика;
- junior/intern reject (если нужен mid+);
- privacy: не коммитить `profile.json`, sqlite, browser.

Выкинь / нейтрализуй:

- automation / SDET / hands-on test automation rejects;
- Manual QA bias в LinkedIn words;
- `not_qa` как единственный gate;
- remotive `/qa` и sitemap `QA_SLUG` без PM-аналога.

---

## 8. Проверка «поиск ищет менеджера, не тестировщика»

1. `role_id` в settings = `pm` / `pm_product` / `pm_project`.  
2. В выдаче title содержит Product/Project/Owner, а не QA/Tester/SDET.  
3. `PYTHONPATH=. python3 -c "from scout.role_pack import load_pack; print(load_pack('pm')['display_name'])"` → trial pack.  
4. После правок policy: unit-тест на 5–10 заголовков (PM accept, QA reject, PMM reject).  
5. Smoke: короткий ATS run (`ats_smoke.json`) → в sqlite есть PM titles.

---

## 9. Если правите вместе с кодом / Cursor / Claude

- Мелочи и словарь — в этом файле + `data/roles/*.json`.  
- Крупный рефактор (`ROLE_TITLE` вместо `QA_TITLE` во всех стеках) — отдельная задача; для первой оценки достаточно §2.3.  
- Не пушить личные CV/threads; публичный remote: `klivas0ff/klivas-job-search`.

---

## 10. Файл, который смотреть первым

**Этот документ:** `docs/PM-ROLE-FORK-GUIDE.md`  
**Pack по умолчанию для пробы:** `data/roles/pm.json`  
**Уже в GitHub:** после pull/clone открыть именно их.
