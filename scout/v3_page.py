import json
from datetime import date
from pathlib import Path


def write_v3(path, payload):
    data = json.dumps(payload, ensure_ascii=False).replace("<", "\\u003c")
    note = payload.get("note") or ("Обновлено " + date.today().isoformat())
    html = PAGE.replace("/*DATA*/", data).replace("/*NOTE*/", note)
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(html, encoding="utf-8")
    return path


PAGE = r"""<!DOCTYPE html>
<html lang="ru" data-theme="graphite">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>ATS</title>
<style>
  :root, [data-theme="graphite"] {
    --bg:#0b0c0f; --paper:#14161c; --ink:#f5f5f7; --muted:#a1a1a6; --line:#2c2c2e;
    --accent:#2997ff; --accent-ink:#fff; --soft:#22242b; --li:#182230; --section:#1a1d24;
    --star:#f3d48a; --danger:#ff453a;
  }
  [data-theme="porcelain"] {
    --bg:#f5f5f7; --paper:#ffffff; --ink:#1d1d1f; --muted:#6e6e73; --line:#d2d2d7;
    --accent:#0071e3; --accent-ink:#fff; --soft:#ececf0; --li:#eef5ff; --section:#1d1d1f;
    --star:#f3d48a; --danger:#d70015;
  }
  [data-theme="sand"] {
    --bg:#f7f1ea; --paper:#fffaf4; --ink:#2b2118; --muted:#7a6a5c; --line:#e5d6c6;
    --accent:#c45c26; --accent-ink:#fff; --soft:#efe4d8; --li:#f3ebe2; --section:#2b2118;
    --star:#f3d48a; --danger:#b42318;
  }
  * { box-sizing: border-box; }
  body { margin:0; background:var(--bg); color:var(--ink); font:15px/1.45 -apple-system,BlinkMacSystemFont,"SF Pro Text","Segoe UI",sans-serif; }
  main { max-width:1440px; margin:0 auto; padding:22px 24px 72px; width:100%; box-sizing:border-box; }
  .topbar { display:flex; align-items:center; justify-content:space-between; gap:12px; flex-wrap:wrap; margin:0 0 18px; }
  .brand-home { display:inline-flex; align-items:center; text-decoration:none; flex:none; }
  .brand-mark { width:36px; height:36px; border-radius:9px; display:block; box-shadow:0 1px 2px rgba(0,0,0,.18); }
  .brand-mark .tile { fill:#14161c; }
  .brand-mark .letter { fill:var(--accent); }
  [data-theme="porcelain"] .brand-mark .tile, [data-theme="sand"] .brand-mark .tile { fill:#1d1d1f; }
  .nav-left { display:inline-flex; align-items:center; gap:12px; flex-wrap:wrap; }
  .themes { display:flex; gap:6px; flex-wrap:wrap; align-items:center; }
  .themes button { border:1px solid var(--line); background:var(--soft); color:var(--ink); border-radius:999px; padding:7px 11px; font:inherit; font-size:12px; cursor:pointer; }
  .themes button.on { background:var(--accent); color:var(--accent-ink); border-color:var(--accent); }
  .theme-mirror { display:inline-flex; align-items:center; gap:6px; margin-left:4px; font-size:12px; color:var(--muted); cursor:pointer; user-select:none; }
  .seg { display:inline-flex; gap:4px; padding:4px; border-radius:14px; background:var(--soft); border:1px solid var(--line); }
  .seg a { border:0; background:transparent; color:var(--ink); text-decoration:none; padding:8px 14px; border-radius:10px; font:inherit; font-weight:600; }
  .seg a.on { background:var(--paper); box-shadow:0 1px 2px rgba(0,0,0,.18); }
  h1 { font-size:clamp(28px,4vw,40px); line-height:1.05; margin:0 0 6px; letter-spacing:-0.04em; }
  .sub { color:var(--muted); margin:0 0 16px; font-size:14px; }
  .note, .legend, .stats { display:none !important; }
  .tabs { display:flex; gap:8px; flex-wrap:wrap; margin:0 0 14px; }
  .tab, button.tab {
    border:1px solid var(--line); background:var(--paper); color:var(--ink); text-decoration:none;
    padding:0 14px; min-height:40px; border-radius:12px; font:inherit; cursor:pointer;
    display:inline-flex; align-items:center; gap:8px;
  }
  .tab.on { background:var(--accent); color:var(--accent-ink); border-color:var(--accent); }
  .tab-n { font-weight:700; font-variant-numeric:tabular-nums; }
  .tools { display:grid; grid-template-columns:repeat(auto-fit, minmax(160px, 1fr)); gap:8px; margin:0 0 16px; }
  .tools select, .tools input[type="search"] {
    border:1px solid var(--line); background:var(--paper); color:var(--ink); font:inherit;
    padding:0 12px; min-height:40px; border-radius:12px; width:100%;
  }
  .tools #q { grid-column:1 / -1; }
  .acts { white-space:nowrap; width:108px; }
  .star, .mark { width:40px; height:40px; border:1px solid var(--line); background:var(--paper); color:var(--ink); font-size:20px; line-height:1; cursor:pointer; border-radius:10px; }
  .star.on { background:var(--star); border-color:var(--star); color:#1c1915; }
  .mark.on { background:var(--accent); color:var(--accent-ink); border-color:var(--accent); }
  tr.starred td { background:color-mix(in srgb, var(--star) 22%, var(--paper)); }
  table { width:100%; border-collapse:collapse; background:var(--paper); border-radius:16px; overflow:hidden; }
  th, td { text-align:left; vertical-align:top; padding:10px 12px; border-bottom:1px solid var(--line); }
  th { font-size:11px; letter-spacing:.04em; text-transform:uppercase; color:var(--muted); }
  a { color:var(--accent); }
  .badge-remote, .badge-hybrid, .badge-onsite, .badge-place { display:inline-block; margin-left:8px; padding:2px 8px; border-radius:999px; background:var(--accent); color:var(--accent-ink); font-size:11px; font-weight:700; letter-spacing:.08em; text-transform:uppercase; vertical-align:middle; }
  .badge-hybrid { background:#7a4b00; color:#fff; }
  .badge-onsite { background:var(--muted); color:var(--bg); }
  .place-cell { color:var(--muted); font-size:13px; white-space:nowrap; }
  .zero { color:var(--muted); padding:20px 0; }
</style>
</head>
<body>
<main>
  <div class="topbar">
    <div class="nav-left" aria-label="Разделы">
      <a class="brand-home" href="/" title="На главную" aria-label="На главную">
        <img class="brand-mark" src="/static/brand-mark.png" width="36" height="36" alt="">
      </a>
      <div class="seg">
        <a href="/vacancies/">Вакансии</a>
        <a href="/app/">Отклики</a>
      </div>
    </div>
    <div class="themes" id="themes" aria-label="Тема"></div>
  </div>
  <h1>ATS</h1>
  <p class="sub">Фильтры по системам · полный список также во вкладке ATS на странице Вакансии</p>
  <p class="note" id="note" hidden>/*NOTE*/</p>
  <div class="stats" id="stats" hidden></div>
  <nav class="tabs" id="views"></nav>
  <div class="tools">
    <input id="company" type="search" placeholder="Компания" aria-label="Компания">
    <select id="mode" aria-label="Режим">
      <option value="">Все режимы</option>
      <option value="remote">Remote</option>
      <option value="hybrid">Hybrid</option>
      <option value="onsite">On-site</option>
      <option value="unknown">Режим не указан</option>
    </select>
    <input id="q" type="search" placeholder="Поиск по роли / месту" aria-label="Поиск">
  </div>
  <div id="table"></div>
</main>
<script>
const DATA = /*DATA*/;
const jobs = DATA.jobs || [];
const starred = new Set(JSON.parse(localStorage.getItem("scout-v3-starred") || "[]"));
const done = new Set(JSON.parse(localStorage.getItem("scout-v3-done") || "[]"));
const views = document.getElementById("views");
const table = document.getElementById("table");
const companyInput = document.getElementById("company");
const modeSelect = document.getElementById("mode");
const qInput = document.getElementById("q");
let view = "all";

const ATS = [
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
  ["breezy", "Breezy"],
];

const THEMES = [["graphite","Graphite"],["porcelain","Porcelain"],["sand","Sand"]];
const THEME_OK = new Set(THEMES.map(([id]) => id));
(function initTheme() {
  const root = document.documentElement;
  const box = document.getElementById("themes");
  let saved = localStorage.getItem("js-theme") || "graphite";
  if (!THEME_OK.has(saved)) { saved = "graphite"; localStorage.setItem("js-theme", saved); }
  const mirror = localStorage.getItem("js-theme-mirror") === "1";
  root.setAttribute("data-theme", saved);
  box.innerHTML = THEMES.map(([id, label]) => `<button type="button" data-theme="${id}" class="${id===saved?"on":""}">${label}</button>`).join("") +
    `<label class="theme-mirror" title="В Откликах тот же цвет, чуть другой оттенок фона"><input type="checkbox" id="theme-mirror" ${mirror?"checked":""}><span>Чуть другой оттенок</span></label>`;
  box.onclick = (event) => {
    const btn = event.target.closest("button[data-theme]");
    if (!btn) return;
    localStorage.setItem("js-theme", btn.dataset.theme);
    root.setAttribute("data-theme", btn.dataset.theme);
    for (const b of box.querySelectorAll("button[data-theme]")) b.classList.toggle("on", b === btn);
  };
  const chk = document.getElementById("theme-mirror");
  if (chk) chk.onchange = () => localStorage.setItem("js-theme-mirror", chk.checked ? "1" : "0");
})();

function esc(value) {
  return String(value ?? "").replace(/[&<>"']/g, ch => ({"&":"&amp;","<":"&lt;",">":"&gt;","\"":"&quot;","'":"&#39;"}[ch]));
}

function save() {
  localStorage.setItem("scout-v3-starred", JSON.stringify([...starred]));
  localStorage.setItem("scout-v3-done", JSON.stringify([...done]));
}

function countAts(key) {
  if (key === "all") return jobs.length;
  return jobs.filter(job => job.ats === key).length;
}

function renderViews() {
  views.innerHTML = ATS.map(([key, label]) => {
    const on = key === view ? " on" : "";
    return `<button type="button" class="tab${on}" data-view="${key}">${label}<span class="tab-n">${countAts(key)}</span></button>`;
  }).join("");
}

function whereCell(row) {
  const place = row.location || row.geo || "";
  const mode = row.workplace || "";
  let badge = "";
  if (mode === "remote") badge = `<span class="badge-remote">remote</span>`;
  else if (mode === "hybrid") badge = `<span class="badge-hybrid">hybrid</span>`;
  else if (mode === "onsite") badge = `<span class="badge-onsite">onsite</span>`;
  const geo = row.geo && row.geo !== place ? ` · ${esc(row.geo)}` : "";
  return `<span class="place-cell">${esc(place)}${geo}</span>${badge}`;
}

function filtered() {
  const company = companyInput.value.trim().toLowerCase();
  const mode = modeSelect.value;
  const q = qInput.value.trim().toLowerCase();
  return jobs.filter(job => {
    if (view !== "all" && job.ats !== view) return false;
    if (company && !(job.company || "").toLowerCase().includes(company)) return false;
    if (mode && job.workplace !== mode) return false;
    if (q) {
      const hay = `${job.title || ""} ${job.company || ""} ${job.location || ""} ${job.geo || ""}`.toLowerCase();
      if (!hay.includes(q)) return false;
    }
    return true;
  });
}

function rowHtml(row) {
  const pin = starred.has(row.url) ? " starred" : "";
  const starOn = starred.has(row.url) ? " on" : "";
  const doneOn = done.has(row.url) ? " on" : "";
  return `<tr class="${pin.trim()}"><td class="acts"><button type="button" class="star${starOn}" data-act="star" data-url="${esc(row.url)}" aria-label="Интересно">★</button><button type="button" class="mark${doneOn}" data-act="done" data-url="${esc(row.url)}" aria-label="Готово">✓</button></td><td><a href="${esc(row.url)}" target="_blank" rel="noreferrer">${esc(row.title)}</a></td><td>${esc(row.company)}</td><td>${whereCell(row)}</td><td>${esc(row.ats || "")}</td></tr>`;
}

function render() {
  const rows = filtered();
  if (!rows.length) {
    table.innerHTML = `<p class="zero">Нет вакансий под текущий фильтр.</p>`;
    return;
  }
  table.innerHTML = `<table><thead><tr><th></th><th>Роль</th><th>Компания</th><th>Место</th><th>ATS</th></tr></thead><tbody>${rows.map(rowHtml).join("")}</tbody></table>`;
}

views.addEventListener("click", event => {
  const button = event.target.closest("[data-view]");
  if (!button) return;
  view = button.dataset.view;
  renderViews();
  render();
});

table.addEventListener("click", event => {
  const button = event.target.closest("[data-act]");
  if (!button) return;
  const url = button.dataset.url;
  if (button.dataset.act === "star") {
    if (starred.has(url)) starred.delete(url); else starred.add(url);
  } else if (button.dataset.act === "done") {
    if (done.has(url)) done.delete(url); else done.add(url);
  }
  save();
  render();
});

for (const node of [companyInput, modeSelect, qInput]) {
  node.addEventListener("input", render);
  node.addEventListener("change", render);
}

renderViews();
render();
</script>
</body>
</html>
"""
