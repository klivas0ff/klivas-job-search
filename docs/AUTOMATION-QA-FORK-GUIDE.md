# Automation Senior / Lead QA — install & de-restrict guide

For someone who clones the **public** export (no owner PII / no LinkedIn session).  
Full inventory: `out/ab/AUTOMATION-QA-FILTER-MAP-2026-12-06.md`. Privacy gate: `docs/GITHUB-EXPORT-PRIVACY.md`.

Target: keep search mechanics; flip Manual-first → Automation; keep **senior/lead** bias.

---

## 0. Local bring-up (after clone)

| Step | Command / action |
|------|------------------|
| 1 | `./setup.sh` then `./run.sh` → app `http://127.0.0.1:8765` |
| 2 | Load unpacked extension from `extension/` (points to `:8765`) |
| 3 | Optional ATS package: `cd ats_search` → offline tests from README; smoke: `python3 -m claude_scout.runner.run_ats --seeds seeds/ats_smoke.json --db state/smoke.sqlite --max-boards 100 --workers 4 --pause 1` |
| 4 | ATS viewer: `SCOUT_DB=state/smoke.sqlite SCOUT_PORT=8780 python3 -m claude_scout.web.server` (not 8765–8770) |
| 5 | Copy `profile/profile.example.json` → local `profile/profile.json` (gitignored) and fill **your** data |

Do not import owner `threads/`, `applications.json`, suppress/blocklists, or LinkedIn cookies.

---

## 1. Activate Automation role pack

| What | Where | Do |
|------|--------|-----|
| Role pack | `data/roles/qa_automation.json` | Default for the fork |
| Settings | `data/scout/settings.json` | `role_id: "qa_automation"` |
| Senior levels | same | `levels: ["senior","lead","head"]` |
| Lead-only levels | same | `levels: ["lead","head"]` (+ map staff/principal→head in `scout/v2_match.py` if needed) |
| Do not default | `data/scout/qa_role.json` | Manual/broad pack — leave unused |

Extend `qa_automation.json` skill/query hints: Senior SDET / Test Automation / Playwright / Selenium / Cypress / WebdriverIO / CI / Python|JS|TS|Java|C#.

Lead pack add: QA Automation Lead, SDET Lead, Head of Test Automation, QA Engineering Manager.

---

## 2. Lift automation knockouts (same change in every stack)

| Stack | File | Change |
|-------|------|--------|
| Scout | `scout/hands_on.py` | Stop using as reject; treat required automation as **fit** |
| Scout | `scout/job_screen.py` | Drop `hands-on-automation` reject |
| Scout | `scout/hiring.py` → `auto_block` | Disable for automation profile |
| Scout | `scout/post_harvest.py` | Remove `hands_on_automation` / `auto_block` reject |
| Scout | `scout/v2_match.py` `_DROP` / `dropped()` | Already skips auto-terms for `qa_automation`/`aqa`/`sdet` — ensure every run uses that `role_id` |
| Scout | `scout/v3_ats.py` `_AUTO_TITLE` / `_keep_title` | Make role-aware (today rejects automation titles always) |
| Scout | `scout/pipeline/fixture_oracle.py` | Invert `AUTOMATION_PRIMARY` from reject → accept |
| Intel | `core/intel/rules.py`, `view.py` | Automation/SDET = green when stack matches profile |
| Claude ATS | `claude_scout/policy/decide.py` | Remove `automation_title` / A5–A6 hard rejects |
| Claude ATS | `policy/screen.py` | A5/A6 = positive dimensions, not RED |
| Claude ATS | `policy/signals.py` | Keep classifiers as evidence only |
| Cursor v2 | `policy.py`, `linkedin_open/decide.py`, `posts_flow.py`, `ua_shift.py` | Remove AUTO / hands-on rejects |

**Lead nuance:** do not require daily coding for every Lead/Manager title; use optional `hands_on_required` preference.

---

## 3. Swap search keywords (Manual → Automation)

| File | Replace |
|------|---------|
| `scout/pipeline/queries.py` | Manual/Game Tester → Senior Automation / SDET |
| `scout/search_b.py` | Extensions + non-priority country queries (`Manual QA` → Automation terms) |
| `scout/v2_linkedin.py` `WORDS` | Manual/Game → Automation |
| `scout/v3_ats.py` `collect_slugs.queries` | Senior Automation / SDET / Playwright / Selenium |
| `scout/post_queries.py` | Same |
| Cursor `v2/pipeline.py` Q01–Q05 | Automation contract |
| Cursor `linkedin_open/run.py`, `open_pass.py`, `post_queries.json`, `ua_shift.py` | Drop Manual Poland feeds |

Keep junior/middle rejection via `level_out` / `JUNIOR` signals.

---

## 4. Language & geography (parameterize, don’t hard-code owner)

| Topic | Files | Fork action |
|-------|-------|-------------|
| Languages | `scout/post_screen.py`, `post_harvest.py`, `board_enrich.py`; Claude `signals/decide/screen`; Cursor `policy.py`, `linkedin_open/decide.py` | Reject mandatory languages **not** in candidate profile (not a fixed PL/DE list) |
| Geo | `workplace_deep.py`, `v2_places.py`, `search_b.py` country matrix; Claude `geo.py` + decide/screen; Cursor workplace rules | Set `home_countries`, `allowed_remote_regions`, `allowed_office_countries` — do not ship Warsaw-only defaults |
| Intel prompt | `core/intel/prompt.py` | Remove “Poland is the candidate’s country”; inject profile |

---

## 5. Empty personal state (mechanism stays)

| Keep code | Empty / example data |
|-----------|----------------------|
| `scout/company_suppress.py` | `company-suppress.json`, `company-blocklist.json` → `{}` / example |
| marks / closed | `board-marks.json`, `closed-urls.json` empty |
| champions | do not ship `VLD KLV` browser refs |
| seeding | disable `seed_from_applications()` in public default |

---

## 6. Branding (optional for public fork)

| Asset | Path |
|-------|------|
| K mark | `app/static/brand-mark.svg` + refs in `index.html`, hub/login/legal, `scout/v2_shell.html` |
| Name | extension manifests, legal pages, `app/server.py` title |
| Neutral reference | Claude ATS already uses a circle mark in `ats_search/claude_scout/web/static/brand-mark.svg` |

---

## 7. Senior vs Lead presets

| | Senior Automation | Lead Automation |
|--|-------------------|-----------------|
| Levels | senior, lead, head | lead, head (+ staff/principal if mapped) |
| Queries | Senior SDET / Senior QA Automation / Playwright… | + Automation Lead / Head of Test Automation / QA Eng Manager |
| Hands-on | Prefer required frameworks | Optional; strategy/CI/ownership evidence |
| Keep | Reject junior/intern/middle | Same |

---

## 8. Smoke after reconfiguration

1. Settings UI / `settings.json` shows `qa_automation` + chosen levels.  
2. Search round finds Automation/SDET titles (not dropped).  
3. Manual-only roles may still appear as weak fit — OK.  
4. ATS smoke: ≥29/32 boards active, postings > 0.  
5. Aggregators (Djinni / DOU / InGame / open feeds): responses with vacancies.  
6. No owner email/phone/LinkedIn/absolute local paths in the published tree.

---

## 9. Do not ship

LinkedIn logged-in session loaders, browser profiles, `local-auth.json`, real profile/threads/applications, owner suppress history. Public LinkedIn **guest**/index search may stay if paths are portable and outputs are local-only.
