import json
from datetime import date
from pathlib import Path


_SHELL = Path(__file__).with_name("v2_shell.html")


def _page_template():
    if _SHELL.exists():
        return _SHELL.read_text(encoding="utf-8")
    raw = Path(__file__).read_text(encoding="utf-8")
    marker = '\nPAGE = r"""'
    start = raw.rfind(marker)
    if start < 0:
        raise RuntimeError("PAGE template not found")
    start += len(marker)
    end = raw.rfind('"""')
    if end <= start:
        raise RuntimeError("PAGE template is not closed")
    return raw[start:end]


def sync_shell_from_page():
    raw = Path(__file__).read_text(encoding="utf-8")
    marker = '\nPAGE = r"""'
    start = raw.rfind(marker) + len(marker)
    end = raw.rfind('"""')
    _SHELL.write_text(raw[start:end], encoding="utf-8")
    return _SHELL


def _extract_payload_from_html(text):
    marker = "const DATA = "
    i = text.find(marker)
    if i < 0:
        raise ValueError("v2.html has no DATA")
    payload, _ = json.JSONDecoder().raw_decode(text, i + len(marker))
    return payload


def load_v2_payload(out_dir):
    out = Path(out_dir)
    html_path = out / "v2.html"
    if html_path.is_file():
        try:
            return _extract_payload_from_html(html_path.read_text(encoding="utf-8"))
        except (ValueError, json.JSONDecodeError):
            pass
    data_path = out / "v2-data.json"
    if data_path.is_file():
        return json.loads(data_path.read_text(encoding="utf-8"))
    return {"generated": date.today().isoformat(), "jobs": [], "posts": [], "companies": [], "boards": []}


def render_v2_html(payload):
    data = json.dumps(payload, ensure_ascii=False).replace("<", "\\u003c")
    return (
        _page_template()
        .replace("/*DATA*/", data)
        .replace("/*NOTE*/", "Обновлено " + date.today().isoformat())
    )


def write_v2(path, payload):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    (path.parent / "v2-data.json").write_text(
        json.dumps(payload, ensure_ascii=False),
        encoding="utf-8",
    )
    path.write_text(render_v2_html(payload), encoding="utf-8")
    return path


PAGE = r"""<!DOCTYPE html>
<html lang="ru" data-theme="sand">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Вакансии</title>
<link rel="stylesheet" href="/static/ds.css">
<style>
  :root, [data-theme="graphite"] {
    --bg:#0b0c0f; --paper:#14161c; --ink:#f5f5f7; --muted:#a1a1a6; --line:#2c2c2e;
    --accent:#2997ff; --accent-ink:#fff; --row:#1c1c1e; --li:#182230; --section:#1a1d24;
    --star:#f3d48a; --danger:#ff453a; --ok-bg:#12301f; --soft:#22242b;
  }
  [data-theme="porcelain"] {
    --bg:#f5f5f7; --paper:#ffffff; --ink:#1d1d1f; --muted:#6e6e73; --line:#d2d2d7;
    --accent:#0071e3; --accent-ink:#fff; --row:#fbfbfd; --li:#eef5ff; --section:#1d1d1f;
    --star:#f3d48a; --danger:#d70015; --ok-bg:#e8f8ef; --soft:#ececf0;
  }
  [data-theme="sand"] {
    --bg:#f7f1ea; --paper:#fffaf4; --ink:#2b2118; --muted:#7a6a5c; --line:#e5d6c6;
    --accent:#c45c26; --accent-ink:#fff; --row:#fff7ef; --li:#f3ebe2; --section:#2b2118;
    --star:#f3d48a; --danger:#b42318; --ok-bg:#edf7ef; --soft:#efe4d8;
  }
  [data-theme="moss"] {
    --bg:#eef3ea; --paper:#ffffff; --ink:#1f2a1c; --muted:#5f6d5a; --line:#d5e0cf;
    --accent:#3f6f4a; --accent-ink:#fff; --row:#f7faf5; --li:#e7efe3; --section:#1f2a1c;
    --star:#f3d48a; --danger:#b42318; --ok-bg:#e7f3ea; --soft:#e4ecdf;
  }
  * { box-sizing: border-box; }
  body { color:var(--ink); font:15px/1.45 var(--font, -apple-system,BlinkMacSystemFont,"SF Pro Text","Segoe UI",sans-serif); }
  main { max-width:var(--page-max,1440px); margin:0 auto; padding:0 var(--page-pad-x,24px) 72px; width:100%; box-sizing:border-box; }
  .sheet {
    position:fixed; inset:0; background:rgba(0,0,0,.45); display:none; align-items:stretch; justify-content:flex-end; z-index:40;
  }
  .sheet.on { display:flex; }
  .sheet .panel {
    width:min(420px,100%); background:var(--paper); color:var(--ink); border-left:1px solid var(--line);
    padding:20px; overflow:auto; box-shadow:-8px 0 24px rgba(0,0,0,.2);
  }
  .sheet label.f { display:block; font-size:12px; color:var(--muted); margin:12px 0 4px; }
  .sheet select, .sheet input[type="number"], .sheet input[type="search"], .sheet input[type="text"] {
    width:70%; max-width:100%; min-height:40px; border:1px solid var(--line); border-radius:12px; background:var(--bg); color:var(--ink);
    padding:0 12px; font:inherit; text-align:left;
  }
  .sheet select:focus, .sheet input:focus, .sheet .ds-select-btn:focus {
    outline:none; border-color:var(--accent); box-shadow:0 0 0 3px color-mix(in srgb, var(--accent) 35%, transparent);
  }
  .sheet .row { display:flex; gap:8px; flex-wrap:wrap; margin-top:16px; }
  .tools select, .tools input[type="search"], .tools .ds-select-btn {
    appearance:none; -webkit-appearance:none; text-align:left;
  }
  .tools select, .tools .ds-select-wrap { padding-right:0; }
  .tools .ds-select-btn { width:100%; min-height:40px; }
  .ats-filters { display:flex; gap:8px; flex-wrap:wrap; margin:0 0 12px; }
  .tabs { display:flex; gap:8px; flex-wrap:wrap; margin:0 0 14px; }
  .tab, button.tab {
    border:1px solid var(--line); background:var(--paper-solid,#fff); color:var(--ink); text-decoration:none;
    padding:0 14px; min-height:40px; border-radius:12px; font:inherit; cursor:pointer;
    display:inline-flex; align-items:center; gap:8px;
  }
  .tab.on { background:var(--accent); color:var(--accent-ink); border-color:var(--accent); }
  .tab-n { font-weight:700; font-variant-numeric:tabular-nums; opacity:.92; }
  .view-primary, .view-secondary { display:flex; gap:8px; flex-wrap:wrap; }
  .view-secondary { margin-top:8px; opacity:.92; }
  h1, h1.ds-display { font-size:clamp(28px,4vw,40px); line-height:1.05; margin:0 0 28px; letter-spacing:-0.04em; }
  .sub { color:var(--muted); margin:0 0 16px; font-size:14px; }
  .note, .counts { display:none !important; }
  .tools {
    display:grid; grid-template-columns:repeat(auto-fit, minmax(160px, 1fr)); gap:8px;
    margin:0 0 16px; align-items:stretch;
  }
  .tools .tab, .tools select, .tools input[type="search"], .tools .ds-select-btn, .tools .ds-input {
    border:1px solid var(--line); background:var(--paper-solid,#fff); color:var(--ink); font:inherit;
    padding:0 12px; margin:0; min-height:40px; border-radius:12px; width:100%;
  }
  .tools #q { grid-column: 1 / -1; }
  #source, #company, #status { min-width:0; }
  .acts { white-space:nowrap; width:108px; }
  .star, .mark, .keep-btn, .drop-btn {
    width:40px; height:40px; border:1px solid var(--line); background:var(--paper); color:var(--ink);
    font-size:20px; line-height:1; cursor:pointer; border-radius:10px;
  }
  .star.on { background:var(--star); border-color:var(--star); color:#1c1915; }
  .mark.on, .keep-btn.on { background:var(--accent); color:var(--accent-ink); border-color:var(--accent); }
  .drop-btn.on { background:var(--danger); color:#fff; border-color:var(--danger); }
  tr.starred td { background:color-mix(in srgb, var(--star) 22%, var(--paper)); }
  tr.seen td { background:var(--soft); }
  tr.keep td { background:var(--ok-bg); }
  tr.guide td { background:var(--paper); }
  .fold { display:inline-block; margin-top:6px; border:0; background:transparent; color:var(--accent); font:inherit; font-weight:650; cursor:pointer; padding:0; }
  .guide textarea { width:100%; min-height:96px; font:inherit; padding:12px; border:1px solid var(--line); background:var(--paper); color:var(--ink); border-radius:12px; }
  .guide .shot { display:inline-block; margin-top:8px; }
  .guide img { display:block; max-width:100%; max-height:280px; margin-top:8px; }
  .tag { color:var(--muted); font-size:13px; margin-left:8px; }
  table { width:100%; border-collapse:collapse; background:var(--paper); border-radius:16px; overflow:hidden; }
  th, td { text-align:left; vertical-align:top; padding:10px 12px; border-bottom:1px solid var(--line); }
  th { font-size:11px; letter-spacing:.04em; text-transform:uppercase; color:var(--muted); }
  tr.li td { background:var(--li); }
  tr.section td { background:var(--section); color:var(--accent-ink); font-size:12px; letter-spacing:.04em; text-transform:uppercase; }
  a { color:var(--accent); }
  details.bucket { background:var(--paper); border:1px solid var(--line); margin:0 0 8px; border-radius:14px; overflow:hidden; }
  details.bucket > summary { cursor:pointer; padding:10px 12px; font-weight:650; display:flex; justify-content:space-between; gap:12px; }
  details.letter > summary { background:var(--accent); color:var(--accent-ink); }
  details.land { margin:8px 12px; }
  details.bucket table { margin:0; border-radius:0; }
  summary::-webkit-details-marker { display:none; }
  .count { font-weight:500; color:var(--muted); }
  details.letter > summary .count { color:color-mix(in srgb, var(--accent-ink) 80%, transparent); }
  .pill { display:inline-block; border:1px solid var(--line); padding:1px 6px; font-size:12px; margin-right:4px; border-radius:999px; }
  .bad { color:var(--danger); border-color:color-mix(in srgb, var(--danger) 35%, var(--line)); }
  .warn { color:#ff9f0a; border-color:color-mix(in srgb, #ff9f0a 35%, var(--line)); }
  th[data-sort] { cursor: pointer; }
  .badge-new, .badge-remote, .badge-place { display:inline-block; margin-left:8px; padding:2px 8px; border-radius:999px; background:var(--accent); color:var(--accent-ink); font-size:11px; font-weight:700; letter-spacing:.08em; text-transform:uppercase; vertical-align:middle; }
  .badge-hybrid { background:#7a4b00; color:#fff; }
  .badge-onsite { background:var(--muted); color:var(--bg); }
  .place-cell { color:var(--muted); font-size:13px; white-space:nowrap; }
  tr.fresh td { background:color-mix(in srgb, var(--accent) 10%, var(--paper)); }
  .zero { color:var(--muted); }
  .more summary { list-style:none; cursor:pointer; color:var(--muted); font-size:13px; margin:0 0 10px; }
</style>
</head>
<body class="ds-page">
<main>
  <div class="topbar">
    <div class="topbar-left">
      <a class="brand-home" href="/" title="На главную" aria-label="KLIVAS">
        <img class="brand-mark" src="/static/brand-mark.svg?v=6" width="36" height="36" alt="">
        <span class="brand-word">LIVAS</span>
      </a>
      <div class="seg" aria-label="Разделы">
        <a class="on" href="/vacancies/">Вакансии</a>
        <a href="/app/">Отклики</a>
      </div>
      <button type="button" class="scout-btn" id="scout-run" aria-label="Поиск вакансий">
        <span class="scout-spin" aria-hidden="true"></span>
        <span class="scout-label">Поиск вакансий</span>
      </button>
      <span class="search-meta" id="scout-run-meta"></span>
    </div>
    <div class="topbar-right">
      <span class="settings-slot">
        <button type="button" class="settings-btn" id="scout-settings" aria-label="Настройки">
          <svg class="gear" viewBox="0 0 24 24" aria-hidden="true"><path fill="currentColor" d="M19.14 12.94c.04-.31.06-.63.06-.94s-.02-.63-.06-.94l2.03-1.58a.5.5 0 0 0 .12-.64l-1.92-3.32a.5.5 0 0 0-.6-.22l-2.39.96a7.03 7.03 0 0 0-1.63-.94l-.36-2.54a.5.5 0 0 0-.5-.42h-3.84a.5.5 0 0 0-.5.42l-.36 2.54c-.59.24-1.13.55-1.63.94l-2.39-.96a.5.5 0 0 0-.6.22L2.77 8.84a.5.5 0 0 0 .12.64l2.03 1.58c-.04.31-.06.63-.06.94s.02.63.06.94L2.89 14.52a.5.5 0 0 0-.12.64l1.92 3.32c.14.24.43.34.68.22l2.39-.96c.5.39 1.04.7 1.63.94l.36 2.54c.05.24.26.42.5.42h3.84c.24 0 .45-.18.5-.42l.36-2.54c.59-.24 1.13-.55 1.63-.94l2.39.96c.25.12.54.02.68-.22l1.92-3.32a.5.5 0 0 0-.12-.64l-2.03-1.58zM12 15.5A3.5 3.5 0 1 1 12 8.5a3.5 3.5 0 0 1 0 7z"/></svg>
          Настройки
        </button>
      </span>
      <div class="themes" id="themes" aria-label="Тема"></div>
    </div>
  </div>
  <div class="sheet" id="settings-sheet" aria-hidden="true">
    <div class="panel" role="dialog" aria-label="Настройки поиска">
      <div class="between" style="display:flex;justify-content:space-between;gap:12px;align-items:center">
        <h2 class="ds-title">Настройки</h2>
        <button type="button" class="settings-btn" id="settings-close">Закрыть</button>
      </div>
      <p class="sub" id="settings-role-hint" style="margin-top:8px">Роль для фильтров поиска</p>
      <label class="f" for="set-role">Роль</label>
      <select id="set-role" class="ds-select" data-ds="1"></select>
      <label class="f" for="set-role-query">Или введите роль</label>
      <input id="set-role-query" class="ds-input" type="search" list="role-catalog" placeholder="Frontend, DevOps, PM…" autocomplete="off">
      <datalist id="role-catalog"></datalist>
      <label class="f" for="set-level">Уровни</label>
      <select id="set-level" class="ds-select" data-ds="1" data-multi="1" multiple size="5">
        <option value="junior">Junior</option>
        <option value="mid">Mid</option>
        <option value="senior">Senior</option>
        <option value="lead">Lead</option>
        <option value="head">Head</option>
      </select>
      <label class="f" for="set-interval">Интервал автопоиска (часы)</label>
      <input id="set-interval" class="ds-input" type="number" min="1" max="48" step="1" value="6">
      <div class="row">
        <button type="button" class="settings-btn" id="settings-save" style="background:var(--accent);color:var(--accent-ink);border-color:var(--accent)">Сохранить</button>
      </div>
    </div>
  </div>
  <h1 class="ds-display">Вакансии</h1>
  <p class="note" id="note" hidden>/*NOTE*/</p>
  <div class="counts" id="counts" hidden></div>
  <div id="views-wrap">
    <nav class="tabs view-primary" id="views"></nav>
    <details class="more">
      <summary>Ещё · компании, источники, страны</summary>
      <nav class="tabs view-secondary" id="views-more"></nav>
      <p class="sub" style="margin-top:8px"><a href="/vacancies/index.html">Страны (архив обзора)</a></p>
    </details>
  </div>
  <div class="tools">
    <button class="tab" id="hide-li" type="button">Скрыть LinkedIn</button>
    <select id="source" class="ds-select" data-ds="1" aria-label="Источник"></select>
    <input id="company" class="ds-input" type="search" placeholder="Компания" aria-label="Компания">
    <select id="mode" class="ds-select" data-ds="1" aria-label="Режим">
      <option value="">Все режимы</option>
      <option value="remote">Remote</option>
      <option value="hybrid">Hybrid</option>
      <option value="onsite">On-site</option>
      <option value="unknown">Режим не указан</option>
    </select>
    <select id="lang" class="ds-select" data-ds="1" aria-label="Язык">
      <option value="">Все языки</option>
      <option value="en">English</option>
      <option value="ru">Русский</option>
      <option value="uk">Українська</option>
    </select>
    <button class="tab" id="hide-done" type="button">Скрыть отмеченные</button>
    <button class="tab" id="hide-applied" type="button">Скрыть отклики</button>
    <button class="tab" id="expand-all" type="button">Развернуть</button>
    <button class="tab" id="hide-posts" type="button">Скрыть пройденные</button>
    <select id="status" class="ds-select" data-ds="1" aria-label="Статус"></select>
    <button class="tab" id="hide-sites" type="button">Скрыть удалённые</button>
    <select id="pass" class="ds-select" data-ds="1" aria-label="Разбор">
      <option value="">Все</option>
      <option value="unseen">Не смотрел</option>
      <option value="seen">Уже смотрел</option>
      <option value="keep">Есть вакансии</option>
      <option value="drop">Удалённые</option>
    </select>
    <input id="q" class="ds-input" type="search" placeholder="Роль, страна, слово">
  </div>
  <div id="board"></div>
</main>
<script src="/static/ds-select.js"></script>
<script src="/static/themes.js"></script>
<script>
const DATA = /*DATA*/;
const VIEWS_PRIMARY = [
  ["jobs", "Доски"],
  ["linkedin", "LinkedIn"],
  ["posts", "Посты"],
  ["ats", "ATS"]
];
const VIEWS_SECONDARY = [
  ["companies", "Компании"],
  ["review", "Нужно проверить"],
  ["sources", "Источники"]
];
const VIEWS = VIEWS_PRIMARY.concat(VIEWS_SECONDARY);
const RANK = {remote:0, hybrid:1, onsite:2, unknown:3};
const STATUS = {
  readable: ["ok", "читается"],
  verified_zero: ["zero", "пусто на первой странице"],
  blocked: ["bad", "нет доступа"],
  login_required: ["bad", "нужен вход"],
  site_unavailable: ["bad", "сайт не открылся"],
  not_found: ["bad", "страница не найдена"],
  timeout: ["warn", "таймаут"],
  unverified: ["warn", "список не увидели"],
  partial_coverage: ["warn", "проверена только первая страница"],
  qa_found: ["ok", "QA есть"],
  no_qa: ["zero", "QA на странице нет"],
  no_open_roles: ["zero", "открытых ролей нет"],
  no_career_page: ["warn", "страница карьеры не открылась"],
  unreachable: ["bad", "сайт не открылся"]
};
let view = "jobs";
let hideLinkedIn = localStorage.getItem("scout-hide-linkedin") === "1";
let hideDone = localStorage.getItem("scout-hide-done") !== "0";
const dismissed = new Set(JSON.parse(localStorage.getItem("scout-dismissed") || "[]"));
const starred = new Set(JSON.parse(localStorage.getItem("scout-starred") || "[]"));
const q = document.getElementById("q");
const companyBox = document.getElementById("company");
const modeBox = document.getElementById("mode");
const langBox = document.getElementById("lang");
const sourceBox = document.getElementById("source");
const statusBox = document.getElementById("status");
const hideButton = document.getElementById("hide-li");
const hideDoneButton = document.getElementById("hide-done");
const hideAppliedButton = document.getElementById("hide-applied");
let hideApplied = localStorage.getItem("scout-hide-applied") !== "0";
const expandButton = document.getElementById("expand-all");
let expandAll = localStorage.getItem("scout-expand-all") === "1";
const hidePostsButton = document.getElementById("hide-posts");
let hidePassed = localStorage.getItem("scout-hide-posts") !== "0";
let postMarks = JSON.parse(localStorage.getItem("scout-post-triage") || "{}");
for (const url of DATA.passed_posts || []) {
  if (!postMarks[url]) postMarks[url] = {verdict: "pass", passedAt: "", title: ""};
}
const hideSitesButton = document.getElementById("hide-sites");
const passBox = document.getElementById("pass");
let hideSites = localStorage.getItem("scout-hide-sites") !== "0";
let triage = {};
let triageReady = false;
const openGuides = new Set();
let saveTimer = 0;
function saveMarks() {
  localStorage.setItem("scout-dismissed", JSON.stringify([...dismissed]));
  localStorage.setItem("scout-starred", JSON.stringify([...starred]));
}
function pill(status) {
  const pair = STATUS[status] || ["warn", status || "не проверено"];
  return `<span class="pill ${pair[0]}">${pair[1]}</span>`;
}
function statusLabel(code) {
  return (STATUS[code] || ["warn", code || "не проверено"])[1];
}
function statusList() {
  if (view === "companies") return DATA.companies;
  if (view === "review") return DATA.review;
  if (view === "sources") return DATA.sources;
  return [];
}
function fillStatus() {
  const counts = new Map();
  for (const row of statusList()) counts.set(row.status || "", (counts.get(row.status || "") || 0) + 1);
  const keep = statusBox.value;
  const options = [...counts.keys()].sort((a, b) => statusLabel(a).localeCompare(statusLabel(b), "ru"));
  statusBox.innerHTML = `<option value="">Все статусы</option>` + options.map(code => `<option value="${esc(code)}">${esc(statusLabel(code))} · ${counts.get(code)}</option>`).join("");
  if ([...statusBox.options].some(option => option.value === keep)) statusBox.value = keep;
}
function firmKey(name) {
  return String(name || "").toLowerCase().replace(/&amp;/g, " and ").replace(/&/g, " and ").replace(/\b(inc|llc|ltd|gmbh|corp|corporation|limited|plc|lp|sa|co)\b/g, " ").replace(/[^a-z0-9]+/g, "");
}
function titleKey(title) {
  return String(title || "").toLowerCase().replace(/&amp;/g, " ").replace(/[^a-z0-9+#]+/g, " ").trim().replace(/\s+/g, " ");
}
const TITLE_FILLER = new Set(["remote", "hybrid", "onsite", "full", "time", "part", "office", "work", "in", "the", "a", "and", "for", "fully"]);
function titleTokens(title) {
  return titleKey(title).split(" ").filter(token => token && !TITLE_FILLER.has(token));
}
function sameCompany(left, right) {
  if (!left || !right) return false;
  if (left === right) return true;
  if (Math.min(left.length, right.length) < 4) return false;
  if (left.includes(right) || right.includes(left)) return Math.min(left.length, right.length) / Math.max(left.length, right.length) >= 0.6;
  return false;
}
function sameRole(jobTitle, appliedTitle) {
  const job = titleKey(jobTitle);
  const applied = titleKey(appliedTitle);
  if (!job || !applied) return false;
  const short = applied.length <= job.length ? applied : job;
  const long = applied.length <= job.length ? job : applied;
  if (long.startsWith(short + " ") && short.split(" ").length >= 3) return true;
  const jobWords = titleTokens(jobTitle);
  const appliedWords = titleTokens(appliedTitle);
  if (!jobWords.length || !appliedWords.length || !appliedWords.every(token => jobWords.includes(token))) return false;
  return appliedWords.length / jobWords.length >= 0.75;
}
function siteMark(url) {
  return triage[url] || {name:"", seenAt:"", verdict:"", note:"", shot:"", updatedAt:""};
}
function putSite(url, name, patch, now) {
  const prev = siteMark(url);
  triage[url] = Object.assign({}, prev, patch, {name: name || prev.name || "", updatedAt: new Date().toISOString()});
  localStorage.setItem("scout-source-triage", JSON.stringify(triage));
  clearTimeout(saveTimer);
  if (now) flushSites();
  else saveTimer = setTimeout(flushSites, 350);
}
function flushSites() {
  fetch("/api/source-triage", {method:"POST", headers:{"Content-Type":"application/json"}, body: JSON.stringify({sites: triage})}).then(response => {
    triageReady = response.ok;
  }).catch(() => { triageReady = false; });
}
function mergeSites(fileSites, localSites) {
  const urls = new Set([...Object.keys(fileSites || {}), ...Object.keys(localSites || {})]);
  const merged = {};
  for (const url of urls) {
    const fileRow = fileSites[url];
    const localRow = localSites[url];
    if (!localRow) merged[url] = fileRow;
    else if (!fileRow) merged[url] = localRow;
    else merged[url] = (localRow.updatedAt || "") >= (fileRow.updatedAt || "") ? localRow : fileRow;
  }
  return merged;
}
async function loadTriage() {
  let fileSites = {};
  try {
    const response = await fetch("source-triage.json", {cache:"no-store"});
    if (response.ok) fileSites = ((await response.json()).sites) || {};
  } catch (error) {}
  let localSites = {};
  try { localSites = JSON.parse(localStorage.getItem("scout-source-triage") || "{}"); } catch (error) {}
  triage = mergeSites(fileSites, localSites);
  localStorage.setItem("scout-source-triage", JSON.stringify(triage));
  const localNewer = Object.keys(triage).some(url => (localSites[url] || {}).updatedAt && (localSites[url] || {}).updatedAt >= ((fileSites[url] || {}).updatedAt || ""));
  if (localNewer) flushSites();
  paint();
}
function shrinkShot(file) {
  return createImageBitmap(file).then(image => {
    const scale = Math.min(1, 1400 / image.width);
    const canvas = document.createElement("canvas");
    canvas.width = Math.max(1, Math.round(image.width * scale));
    canvas.height = Math.max(1, Math.round(image.height * scale));
    canvas.getContext("2d").drawImage(image, 0, 0, canvas.width, canvas.height);
    return new Promise(resolve => canvas.toBlob(resolve, "image/jpeg", 0.82));
  });
}
function uploadShot(url, name, file) {
  return shrinkShot(file).then(blob => new Promise(resolve => {
    const reader = new FileReader();
    reader.onload = () => resolve(reader.result);
    reader.readAsDataURL(blob);
  })).then(image => fetch("/api/source-triage-shot", {
    method:"POST",
    headers:{"Content-Type":"application/json"},
    body: JSON.stringify({url, name, image})
  })).then(response => response.ok ? response.json() : null).then(payload => {
    if (!payload || !payload.shot) return;
    putSite(url, name, {shot: payload.shot, seenAt: siteMark(url).seenAt || new Date().toISOString()}, true);
    openGuides.add(url);
    paint();
  });
}
function byStatus(rows) {
  if (!statusBox.value) return rows;
  return rows.filter(row => (row.status || "") === statusBox.value);
}
function isLinkedIn(row) {
  return /linkedin/i.test((row.sources || []).join(" ")) || /linkedin\.com/i.test(row.url || "");
}
function jobRows() {
  let rows = DATA.jobs;
  if (view === "playtests") rows = DATA.playtests;
  if (view === "jobs") rows = rows.filter(row => !isLinkedIn(row));
  if (view === "linkedin") rows = rows.filter(isLinkedIn);
  const seen = new Set();
  const unique = [];
  for (const row of rows) {
    if (!row.url || seen.has(row.url)) continue;
    seen.add(row.url);
    unique.push(row);
  }
  return unique.sort((a, b) => (a.title || "").localeCompare(b.title || ""));
}
const COUNTRIES = [
  ["Австрия", ["austria", "österreich"]],
  ["Албания", ["albania"]],
  ["Бельгия", ["belgium"]],
  ["Болгария", ["bulgaria"]],
  ["Великобритания", ["united kingdom", "great britain", "england", "scotland", "wales", "uk"]],
  ["Венгрия", ["hungary"]],
  ["Германия", ["germany", "deutschland"]],
  ["Греция", ["greece"]],
  ["Грузия", ["georgia"]],
  ["Дания", ["denmark"]],
  ["Израиль", ["israel"]],
  ["Ирландия", ["ireland"]],
  ["Исландия", ["iceland"]],
  ["Испания", ["spain"]],
  ["Италия", ["italy"]],
  ["Канада", ["canada"]],
  ["Кипр", ["cyprus"]],
  ["Латвия", ["latvia"]],
  ["Литва", ["lithuania"]],
  ["Люксембург", ["luxembourg"]],
  ["Мальта", ["malta"]],
  ["Нидерланды", ["netherlands", "holland"]],
  ["Норвегия", ["norway"]],
  ["ОАЭ", ["united arab emirates", "uae", "dubai", "abu dhabi", "дубай", "абу-даби"]],
  ["Бахрейн", ["bahrain", "manama"]],
  ["Катар", ["qatar", "doha", "доха"]],
  ["Кувейт", ["kuwait"]],
  ["Оман", ["oman", "muscat"]],
  ["Саудовская Аравия", ["saudi arabia", "saudi", "riyadh", "jeddah", "эр-рияд"]],
  ["Польша", ["poland", "warsaw", "варшава"]],
  ["Португалия", ["portugal"]],
  ["Румыния", ["romania"]],
  ["Сербия", ["serbia"]],
  ["Словакия", ["slovakia"]],
  ["Словения", ["slovenia"]],
  ["США", ["united states", "usa"]],
  ["Украина", ["ukraine", "україна", "київ", "киев", "львів", "львов", "lviv", "дніпро", "днепр", "dnipro", "харків", "харьков", "одеса", "одесса"]],
  ["Финляндия", ["finland"]],
  ["Франция", ["france"]],
  ["Хорватия", ["croatia"]],
  ["Чехия", ["czech republic", "czechia", "czech"]],
  ["Швейцария", ["switzerland"]],
  ["Швеция", ["sweden"]],
  ["Эстония", ["estonia"]]
];
const CODES = {at:"Австрия", be:"Бельгия", bg:"Болгария", gb:"Великобритания", uk:"Великобритания", hu:"Венгрия", de:"Германия", gr:"Греция", dk:"Дания", ie:"Ирландия", is:"Исландия", es:"Испания", it:"Италия", ca:"Канада", cy:"Кипр", lv:"Латвия", lt:"Литва", lu:"Люксембург", mt:"Мальта", nl:"Нидерланды", no:"Норвегия", pl:"Польша", pt:"Португалия", ro:"Румыния", rs:"Сербия", sk:"Словакия", si:"Словения", ua:"Украина", fi:"Финляндия", fr:"Франция", hr:"Хорватия", cz:"Чехия", ch:"Швейцария", se:"Швеция", ee:"Эстония", us:"США", il:"Израиль", ge:"Грузия"};
function hasWord(text, word) {
  const escaped = word.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
  return new RegExp("(^|[^a-zа-яёіїєґ])" + escaped + "([^a-zа-яёіїєґ]|$)", "i").test(text);
}
function countryOf(job) {
  const blob = `${job.location || ""} ${job.geo && job.geo !== "Remote" ? job.geo : ""}`.toLowerCase();
  let best = "";
  let bestLen = 0;
  for (const [name, aliases] of COUNTRIES) {
    for (const alias of aliases) {
      if (alias.length > bestLen && hasWord(blob, alias)) { best = name; bestLen = alias.length; }
    }
  }
  if (best) return best;
  if (/,\s*(AL|AK|AZ|AR|CA|CO|CT|DE|FL|GA|HI|ID|IL|IN|IA|KS|KY|LA|ME|MD|MA|MI|MN|MS|MO|MT|NE|NV|NH|NJ|NM|NY|NC|ND|OH|OK|OR|PA|RI|SC|SD|TN|TX|UT|VT|VA|WA|WV|WI|WY|DC)\b/i.test(job.location || "")) return "США";
  const host = String(job.url || "").toLowerCase();
  if (host.includes("reed.co.uk")) return "Великобритания";
  if (host.includes("jobware.de")) return "Германия";
  if (host.includes("meteojob.com")) return "Франция";
  if (host.includes("skillshot.pl")) return "Польша";
  if (host.includes("cypruswork.com")) return "Кипр";
  if (host.includes("tvinna.is")) return "Исландия";
  if (host.includes("dev.bg")) return "Болгария";
  if (host.includes("dou.ua")) return "Украина";
  if (host.includes(".co.il")) return "Израиль";
  if (/[\u0590-\u05ff]/.test(`${job.title || ""} ${job.location || ""}`)) return "Израиль";
  const tokens = blob.split(/[^a-zа-яё]+/).filter(Boolean);
  for (const token of tokens) if (CODES[token]) return CODES[token];
  return "";
}
function pureRemote(job) {
  if (countryOf(job)) return false;
  const loc = String(job.location || "");
  const marked = /remote|удал|віддален|anywhere|work from home/i.test(loc) || job.workplace === "remote" || job.geo === "Remote";
  if (!marked) return false;
  const leftover = loc.replace(/remote|удал[а-яёіїєґ]*|віддален[а-яёіїєґ]*|anywhere|work from home/ig, " ").replace(/[^a-zа-яёіїєґ]+/gi, " ").trim();
  return !leftover;
}
function esc(value) {
  return String(value ?? "").replace(/[&<>"]/g, ch => ({"&":"&amp;","<":"&lt;",">":"&gt;","\"":"&quot;"}[ch]));
}
function companyKey(name) {
  return String(name || "").trim().toLowerCase().replace(/\s+/g, " ");
}
function markedJobs() {
  return (DATA.jobs || []).concat(DATA.playtests || []);
}
function isAggregatorJob(row) {
  const src = ((row && row.sources) || []).join(" ").toLowerCase();
  const url = String((row && row.url) || "").toLowerCase();
  const firm = String((row && row.company) || "").toLowerCase();
  return /remoterocketship|emploive/.test(src + " " + url)
    || /remote rocketship|emploive/.test(firm);
}
function dismissedCompanyKeys() {
  const keys = new Set();
  for (const row of markedJobs()) {
    if (!dismissed.has(row.url)) continue;
    if (isAggregatorJob(row)) continue;
    const key = firmKey(row.company);
    if (key) keys.add(key);
  }
  return keys;
}
function hiddenByCompany(row, keys) {
  if (isAggregatorJob(row)) return false;
  const key = firmKey(row.company);
  if (!key) return false;
  if (keys.has(key)) return true;
  for (const saved of keys) {
    if (sameCompany(key, saved)) return true;
  }
  return false;
}
function hiddenJobCount() {
  if (!hideDone) return 0;
  const keys = dismissedCompanyKeys();
  const seen = new Set();
  let count = 0;
  for (const row of markedJobs()) {
    if (!row.url || seen.has(row.url) || starred.has(row.url)) continue;
    if (dismissed.has(row.url) || hiddenByCompany(row, keys)) {
      seen.add(row.url);
      count += 1;
    }
  }
  return count;
}
function whereCell(row) {
  const place = row.location || countryOf(row) || "";
  const mode = row.workplace === "remote" ? "remote" : row.workplace === "hybrid" ? "hybrid" : row.workplace === "onsite" ? "on-site" : "";
  if (!mode && !place) return "";
  return `${mode ? esc(mode) : ""}${place ? `<div>${esc(place)}</div>` : ""}`;
}
function foundStamp(row) {
  const at = Date.parse(row.foundAt || "");
  if (!Number.isFinite(at)) return "";
  const day = new Date(at);
  return `${String(day.getDate()).padStart(2, "0")}.${String(day.getMonth() + 1).padStart(2, "0")}`;
}
function isToday(row) {
  const at = Date.parse(row.foundAt || "");
  if (!Number.isFinite(at)) return false;
  const day = new Date(at);
  const now = new Date();
  return day.getFullYear() === now.getFullYear() && day.getMonth() === now.getMonth() && day.getDate() === now.getDate();
}
function newBadge(row) {
  if (!isToday(row) && !freshJob(row)) return "";
  const stamp = foundStamp(row);
  return stamp ? `<span class="badge-new">NEW “${stamp}”</span>` : `<span class="badge-new">NEW</span>`;
}
function jobLine(row) {
  const linked = isLinkedIn(row) ? " li" : "";
  const pin = starred.has(row.url) ? " starred" : "";
  const fresh = freshJob(row) ? " fresh" : "";
  const starOn = starred.has(row.url) ? " on" : "";
  const doneOn = dismissed.has(row.url) ? " on" : "";
  const badge = newBadge(row);
  return `<tr class="${(linked + pin + fresh).trim()}"><td class="acts"><button type="button" class="star${starOn}" data-act="star" data-url="${esc(row.url)}" aria-label="Интересно">★</button><button type="button" class="mark${doneOn}" data-act="done" data-url="${esc(row.url)}" aria-label="Не интересно">✓</button></td><td><a href="${esc(row.url)}" target="_blank" rel="noreferrer">${esc(row.title)}</a>${badge}</td><td>${esc(row.company)}</td><td>${whereCell(row)}</td><td>${esc((row.sources||[]).join(", "))}</td></tr>`;
}
const openKeys = new Set(["remote", "pins"]);
function rememberOpen() {
  for (const el of document.querySelectorAll("details[data-key]")) {
    if (el.open) openKeys.add(el.dataset.key); else openKeys.delete(el.dataset.key);
  }
}
let sortKey = localStorage.getItem("scout-sort-key") || "";
let sortDir = localStorage.getItem("scout-sort-dir") === "desc" ? "desc" : "asc";
function sortValue(row, key) {
  if (key === "title") return row.title || "";
  if (key === "company") return row.company || "";
  if (key === "where") return `${row.workplace || ""} ${countryOf(row)} ${row.location || ""}`;
  if (key === "source") return (row.sources || []).join(" ");
  return "";
}
function jobTable(rows) {
  const ordered = rows.slice().sort((a, b) => {
    if (freshJob(a) !== freshJob(b)) return Number(freshJob(b)) - Number(freshJob(a));
    if (!sortKey) return 0;
    const cmp = sortValue(a, sortKey).localeCompare(sortValue(b, sortKey), "ru", {sensitivity: "base"});
    return sortDir === "desc" ? -cmp : cmp;
  });
  const arrow = (key) => sortKey === key ? (sortDir === "asc" ? " ↑" : " ↓") : "";
  return `<table><thead><tr><th></th><th data-sort="title">Роль${arrow("title")}</th><th data-sort="company">Компания${arrow("company")}</th><th data-sort="where">Где${arrow("where")}</th><th data-sort="source">Источник${arrow("source")}</th></tr></thead><tbody>${ordered.map(jobLine).join("")}</tbody></table>`;
}
function bucket(key, title, count, inner, force) {
  const open = force || openKeys.has(key) ? " open" : "";
  const kind = key === "pins" ? "letter" : key === "remote" || key === "none" ? "remote" : key.startsWith("letter:") ? "letter" : "land";
  return `<details class="bucket ${kind}" data-key="${esc(key)}"${open}><summary><span>${esc(title)}</span><span class="count">${count}</span></summary>${inner}</details>`;
}
function groupedJobs(rows, force) {
  const openAll = force || expandAll;
  const today = rows.filter(isToday).sort((a, b) => Date.parse(b.foundAt || 0) - Date.parse(a.foundAt || 0));
  const todayUrls = new Set(today.map(row => row.url));
  const pins = rows.filter(row => starred.has(row.url) && !todayUrls.has(row.url));
  const rest = rows.filter(row => !starred.has(row.url) && !todayUrls.has(row.url));
  const fresh = rest.filter(freshJob);
  const later = rest.filter(row => !freshJob(row));
  const remote = [];
  const none = [];
  const byCountry = new Map();
  for (const row of later) {
    const country = countryOf(row);
    if (country) {
      if (!byCountry.has(country)) byCountry.set(country, []);
      byCountry.get(country).push(row);
    } else if (pureRemote(row)) remote.push(row);
    else none.push(row);
  }
  const letters = new Map();
  for (const name of [...byCountry.keys()].sort((a, b) => a.localeCompare(b, "ru"))) {
    const letter = name[0];
    if (!letters.has(letter)) letters.set(letter, []);
    letters.get(letter).push(name);
  }
  const parts = [];
  if (today.length) parts.push(bucket("today", `Сегодня “${foundStamp(today[0])}”`, today.length, jobTable(today), true));
  if (pins.length) parts.push(bucket("pins", "Интересные", pins.length, jobTable(pins), true));
  if (fresh.length) parts.push(bucket("fresh", "Новые", fresh.length, jobTable(fresh), true));
  if (remote.length) parts.push(bucket("remote", "Remote", remote.length, jobTable(remote), openAll));
  for (const letter of [...letters.keys()].sort((a, b) => a.localeCompare(b, "ru"))) {
    const names = letters.get(letter);
    const jobs = names.reduce((sum, name) => sum + byCountry.get(name).length, 0);
    const inner = names.map(name => bucket("land:" + name, name, byCountry.get(name).length, jobTable(byCountry.get(name)), openAll)).join("");
    parts.push(bucket("letter:" + letter, letter, `${names.length} · ${jobs}`, inner, openAll));
  }
  if (none.length) parts.push(bucket("none", "Без страны", none.length, jobTable(none), openAll));
  return parts.join("");
}
function reviewLine(row) {
  const mark = siteMark(row.url);
  const seen = mark.seenAt ? " seen" : "";
  const keep = mark.verdict === "keep" ? " keep" : "";
  const keepOn = mark.verdict === "keep" ? " on" : "";
  const dropOn = mark.verdict === "drop" ? " on" : "";
  const state = mark.verdict === "keep" ? `<span class="tag">есть вакансии</span>` : mark.seenAt ? `<span class="tag">смотрен</span>` : "";
  const guide = openGuides.has(row.url) ? `<tr class="guide"><td></td><td colspan="3"><textarea data-act="note" data-url="${esc(row.url)}" data-name="${esc(row.name)}" placeholder="Как искать: какое поле, что вводить, что пропускать. Сюда же можно вставить скриншот.">${esc(mark.note)}</textarea><label class="shot">Скриншот <input data-act="shot" data-url="${esc(row.url)}" data-name="${esc(row.name)}" type="file" accept="image/*"></label>${mark.shot ? `<img src="${esc(mark.shot)}" alt="">` : ""}</td></tr>` : "";
  return `<tr class="site${seen}${keep}"><td class="acts"><button type="button" class="keep-btn${keepOn}" data-act="keep" data-url="${esc(row.url)}" data-name="${esc(row.name)}" aria-label="Есть вакансии">✓</button><button type="button" class="drop-btn${dropOn}" data-act="drop" data-url="${esc(row.url)}" data-name="${esc(row.name)}" aria-label="Удалить навсегда">✕</button></td><td><a class="site-open" href="${esc(row.url)}" target="_blank" rel="noreferrer" data-act="seen" data-url="${esc(row.url)}" data-name="${esc(row.name)}">${esc(row.name)}</a>${state}<div><button type="button" class="fold" data-act="fold" data-url="${esc(row.url)}" data-name="${esc(row.name)}">${openGuides.has(row.url) ? "Свернуть" : "Как искать"}</button></div></td><td>${pill(row.status)}</td><td>${esc(row.detail || "")}</td></tr>${guide}`;
}
function postMark(url) {
  return postMarks[url] || {};
}
function freshPost(row) {
  const at = Date.parse(row.foundAt || "");
  return Number.isFinite(at) && Date.now() - at < 24 * 60 * 60 * 1000;
}
function freshJob(row) {
  const at = Date.parse(row.foundAt || "");
  return Number.isFinite(at) && Date.now() - at < 24 * 60 * 60 * 1000;
}
function postLang(row) {
  const text = `${row.title || ""} ${row.text || ""} ${row.author || ""}`;
  if (/[іїєґІЇЄҐ]/.test(text) || /шукаємо|шукаю|вакансія|тестувальник|потрібен/i.test(text)) return "uk";
  if (/[а-яёА-ЯЁ]/.test(text)) return "ru";
  return "en";
}
function postWorkplace(row) {
  if (row.workplace === "remote" || row.workplace === "hybrid" || row.workplace === "onsite") return row.workplace;
  const blob = `${row.title || ""} ${row.text || ""}`;
  if (/\bremote\b|work from home|\bwfh\b|удал[её]н|віддален/i.test(blob)) return "remote";
  if (/\bhybrid\b/i.test(blob)) return "hybrid";
  if (/\bon-?site\b|\bonsite\b/i.test(blob)) return "onsite";
  return "unknown";
}
function postPlace(row) {
  const mode = postWorkplace(row);
  const loc = (row.location || "").trim();
  if (!loc && mode === "unknown") return "—";
  if (loc && mode !== "unknown") return `${mode} · ${loc}`;
  if (loc) return loc;
  return mode;
}
function postModeBadge(row) {
  const mode = postWorkplace(row);
  if (mode === "remote") return `<span class="badge-remote">Remote</span>`;
  if (mode === "hybrid") return `<span class="badge-place badge-hybrid">Hybrid</span>`;
  if (mode === "onsite") return `<span class="badge-place badge-onsite">On-site</span>`;
  return "";
}
function postLine(row) {
  const badge = newBadge(row);
  const mode = postModeBadge(row);
  const passed = postMark(row.url).verdict === "pass" ? " on" : "";
  return `<tr class="${freshPost(row) ? "fresh" : ""}"><td class="acts"><button class="drop-btn${passed}" data-act="pass-post" data-url="${esc(row.url)}" data-title="${esc(row.title)}" title="Просмотрено">✕</button></td><td><a href="${esc(row.url)}" target="_blank" rel="noreferrer">${esc(row.title)}</a>${mode}${badge}<div>${esc(row.text)}</div></td><td>${esc(row.author)}</td><td class="place-cell">${esc(postPlace(row))}</td><td>${esc(row.when)}</td></tr>`;
}
let postSaveTimer = 0;
function passPost(url, title, verdict) {
  const row = postMarks[url] || {};
  postMarks[url] = {title: title || row.title || "", verdict, passedAt: verdict === "pass" ? new Date().toISOString() : "", reason: verdict === "pass" ? "просмотрен" : ""};
  localStorage.setItem("scout-post-triage", JSON.stringify(postMarks));
  clearTimeout(postSaveTimer);
  postSaveTimer = setTimeout(() => {
    fetch("/api/post-triage", {method: "POST", headers: {"Content-Type": "application/json"}, body: JSON.stringify({posts: postMarks})}).catch(() => {});
  }, 200);
}
function paint() {
  const needle = q.value.trim().toLowerCase();
  const board = document.getElementById("board");
  let rows = [];
  if (view === "jobs" || view === "playtests" || view === "linkedin") {
    const companyNeedle = companyBox.value.trim().toLowerCase();
    rows = jobRows().filter(row => `${row.title} ${row.company} ${row.location} ${row.geo || ""} ${(row.sources||[]).join(" ")}`.toLowerCase().includes(needle));
    if (sourceBox.value) rows = rows.filter(row => (row.sources || []).includes(sourceBox.value));
    if (companyNeedle) rows = rows.filter(row => (row.company || "").toLowerCase().includes(companyNeedle));
    if (modeBox.value) rows = rows.filter(row => (row.workplace || "unknown") === modeBox.value);
    if (hideDone) {
      const keys = dismissedCompanyKeys();
      rows = rows.filter(row => starred.has(row.url) || (!dismissed.has(row.url) && !hiddenByCompany(row, keys)));
    }
    board.dataset.applied = "0";
    if (hideApplied) {
      const hiddenApplied = rows.filter(row => row.applied && !starred.has(row.url));
      board.dataset.applied = String(hiddenApplied.length);
      rows = rows.filter(row => starred.has(row.url) || !row.applied);
    }
    board.innerHTML = groupedJobs(rows, needle.length > 0 || expandAll);
  } else if (view === "posts") {
    const pool = (DATA.posts || []).filter(row => `${row.title} ${row.author} ${row.text} ${row.location || ""} ${row.when}`.toLowerCase().includes(needle));
    const lang = langBox.value;
    const langPool = lang ? pool.filter(row => postLang(row) === lang) : pool;
    const passedCount = langPool.filter(row => postMark(row.url).verdict === "pass").length;
    rows = langPool.filter(row => !hidePassed || postMark(row.url).verdict !== "pass");
    if (modeBox.value) rows = rows.filter(row => postWorkplace(row) === modeBox.value);
    const placeRank = {remote: 0, hybrid: 1, onsite: 2, unknown: 3};
    rows.sort((a, b) => {
      const day = Number(isToday(b)) - Number(isToday(a));
      if (day) return day;
      const time = (Date.parse(b.foundAt || "") || 0) - (Date.parse(a.foundAt || "") || 0);
      if (time) return time;
      return placeRank[postWorkplace(a)] - placeRank[postWorkplace(b)];
    });
    board.dataset.passed = String(passedCount);
    board.innerHTML = `<table><thead><tr><th></th><th>Пост</th><th>Кто</th><th>Где</th><th>Когда</th></tr></thead><tbody>${rows.map(postLine).join("")}</tbody></table>`;
  } else if (view === "ats") {
    const companyNeedle = companyBox.value.trim().toLowerCase();
    let pool = ATS_JOBS.slice();
    if (atsFilter !== "all") pool = pool.filter(row => row.ats === atsFilter);
    if (companyNeedle) pool = pool.filter(row => (row.company || "").toLowerCase().includes(companyNeedle));
    if (modeBox.value) pool = pool.filter(row => (row.workplace || "unknown") === modeBox.value);
    if (needle) pool = pool.filter(row => `${row.title} ${row.company} ${row.location || ""} ${row.geo || ""} ${row.ats || ""}`.toLowerCase().includes(needle));
    rows = pool;
    const filters = ATS_LABELS.map(([key, label]) =>
      `<button type="button" class="tab${key===atsFilter?" on":""}" data-ats="${key}">${label}<span class="tab-n">${atsCount(key)}</span></button>`
    ).join("");
    const body = rows.length
      ? `<table><thead><tr><th></th><th>Роль</th><th>Компания</th><th>Место</th><th>ATS</th></tr></thead><tbody>${rows.map(atsLine).join("")}</tbody></table>`
      : `<p class="zero">Нет ATS-вакансий под фильтр.</p>`;
    board.innerHTML = `<div class="ats-filters" id="ats-filters">${filters}</div>${body}`;
  } else if (view === "companies") {
    rows = byStatus(DATA.companies.filter(row => `${row.name} ${row.domain} ${row.status}`.toLowerCase().includes(needle)));
    rows.sort((a, b) => (b.qa||0) - (a.qa||0) || a.name.localeCompare(b.name));
    board.innerHTML = `<table><thead><tr><th>Компания</th><th>Статус</th><th>QA</th><th>Карьера</th></tr></thead><tbody>${rows.map(row => `<tr><td>${row.name}<div>${row.domain}</div></td><td>${pill(row.status)}</td><td>${row.qa || 0}</td><td>${row.career_url ? `<a href="${row.career_url}" target="_blank" rel="noreferrer">открыть</a>` : ""}</td></tr>`).join("")}</tbody></table>`;
  } else if (view === "review") {
    const pool = byStatus(DATA.review.filter(row => `${row.name} ${row.status} ${row.detail||""}`.toLowerCase().includes(needle)));
    const droppedCount = pool.filter(row => siteMark(row.url).verdict === "drop").length;
    const keptCount = pool.filter(row => siteMark(row.url).verdict === "keep").length;
    const unseenCount = pool.filter(row => siteMark(row.url).verdict !== "drop" && !siteMark(row.url).seenAt).length;
    rows = pool.filter(row => {
      const mark = siteMark(row.url);
      if (passBox.value === "drop") return mark.verdict === "drop";
      if (hideSites && mark.verdict === "drop") return false;
      if (passBox.value === "unseen") return !mark.seenAt;
      if (passBox.value === "seen") return Boolean(mark.seenAt);
      if (passBox.value === "keep") return mark.verdict === "keep";
      return true;
    });
    board.innerHTML = `<table><thead><tr><th></th><th>Что</th><th>Статус</th><th>Почему</th></tr></thead><tbody>${rows.map(reviewLine).join("")}</tbody></table>`;
    board.dataset.progress = `Не смотрел ${unseenCount}. С вакансиями ${keptCount}. Удалено ${droppedCount}. `;
  } else {
    rows = byStatus(DATA.sources.filter(row => `${row.name} ${row.category} ${row.status} ${(row.countries||[]).join(" ")}`.toLowerCase().includes(needle)));
    board.innerHTML = `<table><thead><tr><th>Источник</th><th>Статус</th><th>QA</th><th>Раздел</th></tr></thead><tbody>${rows.map(row => { const shot = siteMark(row.url).shot; return `<tr><td><a href="${esc(row.url)}" target="_blank" rel="noreferrer">${esc(row.name)}</a>${shot ? `<div><img src="${esc(shot)}" alt="" style="display:block;max-width:320px;margin-top:8px;border:1px solid var(--line)"></div>` : ""}</td><td>${pill(row.status)}</td><td>${row.qa || 0}</td><td>${esc(row.category)}</td></tr>`; }).join("")}</tbody></table>`;
  }
  paintTabs();
  const extra = view === "posts" && DATA.post_note ? DATA.post_note + " " : "";
  const hidden = hiddenJobCount();
  const hiddenNote = hidden && (view === "jobs" || view === "linkedin" || view === "playtests") ? `Скрыто отмеченных ${hidden}. ` : "";
  const progress = view === "review" ? (board.dataset.progress || "") : "";
  const appliedNote = (view === "jobs" || view === "linkedin" || view === "playtests") && Number(board.dataset.applied || 0) ? `Скрыто откликов ${board.dataset.applied}. ` : "";
  const passedNote = view === "posts" && hidePassed && Number(board.dataset.passed || 0) ? `Скрыто пройденных ${board.dataset.passed}. ` : "";
  const note = document.getElementById("note");
  if (note) note.dataset.screen = String(rows.length);
  const postCountNode = document.getElementById("post-count");
  if (postCountNode) postCountNode.textContent = (DATA.posts || []).filter(row => postMark(row.url).verdict !== "pass").length;
  syncHide();
}
let ATS_JOBS = [];
let atsFilter = "all";
const ATS_LABELS = [
  ["all", "Все"],
  ["greenhouse", "Greenhouse"],
  ["ashby", "Ashby"],
  ["lever", "Lever"],
  ["workable", "Workable"],
  ["bamboohr", "BambooHR"],
  ["smartrecruiters", "SmartRecruiters"],
  ["teamtailor", "Teamtailor"],
  ["personio", "Personio"],
  ["recruitee", "Recruitee"],
  ["softgarden", "Softgarden"],
  ["elevato", "Elevato"],
  ["pinpoint", "Pinpoint"],
  ["join", "Join"],
  ["breezy", "Breezy"]
];
function tabCount(id) {
  if (id === "jobs") return openJobs.filter(row => !isLinkedIn(row)).length;
  if (id === "linkedin") return openJobs.filter(isLinkedIn).length;
  if (id === "posts") return (DATA.posts || []).filter(row => postMark(row.url).verdict !== "pass").length;
  if (id === "ats") return ATS_JOBS.length;
  if (id === "playtests") return (DATA.playtests || []).length;
  if (id === "companies") return DATA.companies.filter(row => row.qa).length;
  if (id === "review") return (DATA.review || []).length;
  if (id === "sources") return DATA.sources.length;
  return 0;
}
function atsCount(key) {
  if (key === "all") return ATS_JOBS.length;
  return ATS_JOBS.filter(job => job.ats === key).length;
}
function tabHtml(id, label) {
  return `<button class="tab${id===view?" on":""}" data-view="${id}">${label}<span class="tab-n">${tabCount(id)}</span></button>`;
}
function paintTabs() {
  document.getElementById("views").innerHTML = VIEWS_PRIMARY.map(([id, label]) => tabHtml(id, label)).join("");
  const more = document.getElementById("views-more");
  if (more) more.innerHTML = VIEWS_SECONDARY.map(([id, label]) => tabHtml(id, label)).join("");
}
function onViewClick(event) {
  const button = event.target.closest("button");
  const next = button && button.dataset.view;
  if (!next) return;
  view = next;
  for (const node of document.querySelectorAll("#views .tab, #views-more .tab")) node.classList.toggle("on", node.dataset.view === view);
  fillStatus();
  rememberOpen();
  paint();
}
document.getElementById("views").onclick = onViewClick;
const viewsMore = document.getElementById("views-more");
if (viewsMore) viewsMore.onclick = onViewClick;
if (window.JobThemes) JobThemes.paintSwitcher(document.getElementById("themes"), "vacancies");
(function scoutRunUi() {
  const btn = document.getElementById("scout-run");
  const meta = document.getElementById("scout-run-meta");
  const label = btn && btn.querySelector(".scout-label");
  if (!btn || !meta) return;
  function fmt(iso) {
    if (!iso) return "";
    try {
      const d = new Date(iso);
      if (Number.isNaN(d.getTime())) return iso;
      return d.toLocaleString(undefined, { month: "short", day: "numeric", hour: "2-digit", minute: "2-digit" });
    } catch (_) { return iso; }
  }
  function setRunning(on) {
    btn.disabled = !!on;
    btn.classList.toggle("is-running", !!on);
    if (label) label.textContent = on ? "Поиск…" : "Поиск вакансий";
  }
  function paint(st) {
    if (!st) return;
    const running = !!st.running;
    setRunning(running);
    let line = "";
    if (running) line = "Идёт раунд…";
    else if (st.last_run) {
      line = "Последний: " + fmt(st.last_run);
      if (st.last_status === "error" && st.last_error) line += " · ошибка";
      else if (st.last_status === "ok") line += " · +" + (st.added_jobs || 0) + " / постов +" + (st.added_posts || 0);
      if (st.due) line += " · пора";
    }
    meta.textContent = line;
  }
  async function refresh() {
    try {
      const r = await fetch("/api/scout/status", { cache: "no-store" });
      if (!r.ok) return;
      paint(await r.json());
    } catch (_) {}
  }
  btn.onclick = async () => {
    setRunning(true);
    meta.textContent = "Идёт раунд…";
    try {
      const r = await fetch("/api/scout/run", { method: "POST", headers: { "Content-Type": "application/json" }, body: "{}" });
      const data = await r.json();
      paint(data.status || data);
    } catch (_) {
      setRunning(false);
      meta.textContent = "";
    }
    refresh();
  };
  refresh();
  setInterval(refresh, 5000);
})();
(function settingsUi() {
  const sheet = document.getElementById("settings-sheet");
  const openBtn = document.getElementById("scout-settings");
  const closeBtn = document.getElementById("settings-close");
  const saveBtn = document.getElementById("settings-save");
  const roleSel = document.getElementById("set-role");
  const levelSel = document.getElementById("set-level");
  const roleQuery = document.getElementById("set-role-query");
  const intervalInp = document.getElementById("set-interval");
  const hint = document.getElementById("settings-role-hint");
  const catalogList = document.getElementById("role-catalog");
  if (!sheet || !openBtn) return;
  function close() { sheet.classList.remove("on"); sheet.setAttribute("aria-hidden", "true"); }
  function open() { sheet.classList.add("on"); sheet.setAttribute("aria-hidden", "false"); load(); }
  function setLevels(values) {
    const wanted = new Set((values || []).map(String));
    [...levelSel.options].forEach(opt => { opt.selected = wanted.has(opt.value); });
    if (window.DsSelect) DsSelect.enhance(levelSel);
  }
  async function load() {
    try {
      const r = await fetch("/api/scout/settings", { cache: "no-store" });
      const data = await r.json();
      const packs = data.packs || [];
      const settings = data.settings || {};
      roleSel.innerHTML = packs.map(p => `<option value="${p.role_id}">${p.display_name}</option>`).join("");
      roleSel.value = settings.role_id || "qa";
      setLevels(settings.levels || [settings.level || "senior"]);
      if (roleQuery) roleQuery.value = settings.role_query || "";
      intervalInp.value = Math.max(1, Math.round((settings.interval_sec || 21600) / 3600));
      if (catalogList) {
        catalogList.innerHTML = (data.catalog || []).slice(0, 800).map(row => {
          const title = row.title || row.name || "";
          return `<option value="${title.replace(/"/g, "")}"></option>`;
        }).join("");
      }
      if (window.DsSelect) {
        DsSelect.enhance(roleSel);
        DsSelect.enhance(levelSel);
      }
      if (hint && data.active_pack) hint.textContent = "Сейчас: " + (data.active_pack.display_name || data.active_pack.role_id);
    } catch (_) {}
  }
  openBtn.onclick = open;
  closeBtn.onclick = close;
  sheet.addEventListener("click", (e) => { if (e.target === sheet) close(); });
  saveBtn.onclick = async () => {
    const levels = window.DsSelect ? DsSelect.selectedValues(levelSel) : [...levelSel.selectedOptions].map(o => o.value);
    const body = {
      role_id: roleSel.value,
      levels: levels.length ? levels : ["senior", "lead"],
      role_query: roleQuery ? roleQuery.value.trim() : "",
      interval_sec: Math.max(1, Number(intervalInp.value) || 6) * 3600
    };
    try {
      const r = await fetch("/api/scout/settings", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });
      const data = await r.json();
      if (hint && data.active_pack) hint.textContent = "Сейчас: " + (data.active_pack.display_name || data.active_pack.role_id);
      close();
    } catch (_) {}
  };
})();
if (window.DsSelect) {
  DsSelect.enhanceAll(document);
  ["source", "mode", "lang", "status", "pass"].forEach(id => {
    const el = document.getElementById(id);
    if (!el) return;
    const obs = new MutationObserver(() => DsSelect.enhance(el));
    obs.observe(el, { childList: true });
  });
}
function atsLine(row) {
  const place = row.location || row.geo || "";
  const mode = row.workplace || "";
  let badge = "";
  if (mode === "remote") badge = `<span class="badge-remote">remote</span>`;
  else if (mode === "hybrid") badge = `<span class="badge-hybrid">hybrid</span>`;
  else if (mode === "onsite") badge = `<span class="badge-onsite">onsite</span>`;
  const geo = row.geo && row.geo !== place ? ` · ${esc(row.geo)}` : "";
  return `<tr><td class="acts"></td><td><a href="${esc(row.url)}" target="_blank" rel="noreferrer">${esc(row.title)}</a></td><td>${esc(row.company || "")}</td><td><span class="place-cell">${esc(place)}${geo}</span>${badge}</td><td>${esc(row.ats || "")}</td></tr>`;
}
document.getElementById("board").addEventListener("click", (event) => {
  const btn = event.target.closest("button[data-ats]");
  if (!btn || view !== "ats") return;
  atsFilter = btn.dataset.ats;
  paint();
});
q.oninput = () => { rememberOpen(); paint(); };
function jobView() {
  return view === "jobs" || view === "linkedin" || view === "playtests" || view === "ats";
}
function syncHide() {
  hideButton.textContent = hideLinkedIn ? "Показать LinkedIn" : "Скрыть LinkedIn";
  hideButton.classList.toggle("on", hideLinkedIn);
  hideButton.style.display = "none";
  hideDoneButton.textContent = hideDone ? "Показать отмеченные" : "Скрыть отмеченные";
  hideDoneButton.classList.toggle("on", hideDone);
  const showFilters = jobView();
  hideDoneButton.style.display = showFilters ? "" : "none";
  hideAppliedButton.style.display = showFilters ? "" : "none";
  hideAppliedButton.textContent = hideApplied ? "Показать отклики" : "Скрыть отклики";
  hideAppliedButton.classList.toggle("on", hideApplied);
  sourceBox.style.display = showFilters ? "" : "none";
  companyBox.style.display = showFilters ? "" : "none";
  modeBox.style.display = showFilters || view === "posts" ? "" : "none";
  langBox.style.display = view === "posts" ? "" : "none";
  statusBox.style.display = view === "sources" || view === "companies" || view === "review" ? "" : "none";
  const showSites = view === "review";
  hideSitesButton.style.display = showSites ? "" : "none";
  passBox.style.display = showSites ? "" : "none";
  hideSitesButton.textContent = hideSites ? "Показать удалённые" : "Скрыть удалённые";
  hideSitesButton.classList.toggle("on", hideSites);
  hidePostsButton.style.display = view === "posts" ? "" : "none";
  hidePostsButton.textContent = hidePassed ? "Показать пройденные" : "Скрыть пройденные";
  hidePostsButton.classList.toggle("on", hidePassed);
  expandButton.textContent = expandAll ? "Свернуть" : "Развернуть";
  expandButton.classList.toggle("on", expandAll);
  expandButton.style.display = jobView() ? "" : "none";
}
function applyExpandAll() {
  if (!expandAll) {
    openKeys.clear();
    openKeys.add("pins");
    openKeys.add("fresh");
  }
  for (const el of document.querySelectorAll("details[data-key]")) {
    el.open = expandAll || el.dataset.key === "pins" || el.dataset.key === "fresh";
  }
}
hideButton.onclick = () => {
  hideLinkedIn = !hideLinkedIn;
  localStorage.setItem("scout-hide-linkedin", hideLinkedIn ? "1" : "0");
  syncHide();
  paint();
};
hideDoneButton.onclick = () => {
  hideDone = !hideDone;
  localStorage.setItem("scout-hide-done", hideDone ? "1" : "0");
  syncHide();
  paint();
};
hideAppliedButton.onclick = () => {
  hideApplied = !hideApplied;
  localStorage.setItem("scout-hide-applied", hideApplied ? "1" : "0");
  syncHide();
  paint();
};
expandButton.onclick = () => {
  expandAll = !expandAll;
  localStorage.setItem("scout-expand-all", expandAll ? "1" : "0");
  applyExpandAll();
  syncHide();
};
sourceBox.onchange = () => { rememberOpen(); paint(); };
statusBox.onchange = () => paint();
passBox.onchange = () => paint();
hideSitesButton.onclick = () => {
  hideSites = !hideSites;
  localStorage.setItem("scout-hide-sites", hideSites ? "1" : "0");
  syncHide();
  paint();
};
hidePostsButton.onclick = () => {
  hidePassed = !hidePassed;
  localStorage.setItem("scout-hide-posts", hidePassed ? "1" : "0");
  syncHide();
  paint();
};
document.getElementById("board").addEventListener("input", (event) => {
  const field = event.target;
  if (field.dataset.act !== "note") return;
  putSite(field.dataset.url, field.dataset.name || "", {note: field.value, seenAt: siteMark(field.dataset.url).seenAt || new Date().toISOString()});
});
document.getElementById("board").addEventListener("change", (event) => {
  const field = event.target;
  if (field.dataset.act !== "shot" || !field.files[0]) return;
  uploadShot(field.dataset.url, field.dataset.name || "", field.files[0]);
});
document.getElementById("board").addEventListener("paste", (event) => {
  const field = event.target;
  if (field.dataset.act !== "note" || !event.clipboardData) return;
  const image = [...event.clipboardData.items].find(item => item.type.startsWith("image/"));
  if (!image) return;
  event.preventDefault();
  uploadShot(field.dataset.url, field.dataset.name || "", image.getAsFile());
});
companyBox.oninput = () => { rememberOpen(); paint(); };
modeBox.onchange = () => { rememberOpen(); paint(); };
langBox.onchange = () => { rememberOpen(); paint(); };
document.getElementById("board").onclick = (event) => {
  const head = event.target.closest("[data-sort]");
  if (head) {
    const key = head.dataset.sort;
    if (sortKey === key) sortDir = sortDir === "asc" ? "desc" : "asc";
    else { sortKey = key; sortDir = "asc"; }
    localStorage.setItem("scout-sort-key", sortKey);
    localStorage.setItem("scout-sort-dir", sortDir);
    paint();
    return;
  }
  const button = event.target.closest("[data-act]");
  if (!button) return;
  const url = button.dataset.url;
  const act = button.dataset.act;
  if (act === "note" || act === "shot") return;
  if (act === "seen" || act === "keep" || act === "drop" || act === "fold") {
    const name = button.dataset.name || "";
    if (act === "fold") {
      if (openGuides.has(url)) openGuides.delete(url);
      else openGuides.add(url);
      if (!siteMark(url).seenAt) putSite(url, name, {seenAt: new Date().toISOString()}, true);
      paint();
      const field = [...document.querySelectorAll("textarea[data-act=note]")].find(node => node.dataset.url === url);
      if (field) field.focus();
      return;
    }
    if (act === "seen") {
      putSite(url, name, {seenAt: new Date().toISOString()}, true);
      const line = button.closest("tr");
      if (line) line.classList.add("seen");
      return;
    }
    const current = siteMark(url).verdict;
    const verdict = current === act ? "" : act;
    putSite(url, name, {verdict, seenAt: siteMark(url).seenAt || new Date().toISOString()}, true);
    paint();
    return;
  }
  if (act === "pass-post") {
    const current = postMark(url).verdict === "pass" ? "" : "pass";
    passPost(url, button.dataset.title || "", current);
    paint();
    return;
  }
  if (button.dataset.act === "star") {
    if (starred.has(url)) starred.delete(url);
    else { starred.add(url); dismissed.delete(url); }
  } else if (dismissed.has(url)) dismissed.delete(url);
  else { dismissed.add(url); starred.delete(url); }
  saveMarks();
  rememberOpen();
  paint();
};
const sourceCounts = new Map();
for (const job of DATA.jobs) for (const source of job.sources || []) sourceCounts.set(source, (sourceCounts.get(source) || 0) + 1);
sourceBox.innerHTML = `<option value="">Все источники</option>` + [...sourceCounts.keys()].sort((a, b) => a.localeCompare(b)).map(name => `<option value="${esc(name)}">${esc(name)} · ${sourceCounts.get(name)}</option>`).join("");
const counts = document.getElementById("counts");
const openJobs = DATA.jobs.filter(job => !job.applied);
const linkedinCount = openJobs.filter(isLinkedIn).length;
const boardCount = openJobs.length - linkedinCount;
const postCount = (DATA.posts || []).filter(row => postMark(row.url).verdict !== "pass").length;
if (counts) {
  counts.innerHTML = `<span hidden id="post-count">${postCount}</span>`;
}
fillStatus();
syncHide();
const noteBoot = document.getElementById("note");
if (noteBoot) noteBoot.dataset.base = noteBoot.textContent || "";
paint();
loadTriage();
fetch("post-triage.json").then(response => response.ok ? response.json() : null).then(payload => {
  if (!payload || !payload.posts) return;
  postMarks = {...postMarks, ...payload.posts};
  localStorage.setItem("scout-post-triage", JSON.stringify(postMarks));
  paint();
}).catch(() => {});
fetch("v3-jobs.json").then(response => response.ok ? response.json() : null).then(payload => {
  ATS_JOBS = (payload && payload.jobs) || [];
  paintTabs();
  if (view === "ats") paint();
}).catch(() => {});
fetch("/api/applied").then(response => response.ok ? response.json() : null).then(payload => {
  if (!payload) return;
  let changed = false;
  for (const job of DATA.jobs) {
    const matched = (payload.applications || []).some(app => sameCompany(firmKey(job.company), firmKey(app.company)));
    if (Boolean(job.applied) !== matched) {
      job.applied = matched;
      changed = true;
    }
  }
  if (changed) paint();
}).catch(() => {});
</script>
</body>
</html>
"""
