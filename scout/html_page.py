import json
from datetime import date
from pathlib import Path

from scout.europe import ordered, page_name


def _tabs(active):
    parts = [
        '<a class="tab" href="index.html">Страны</a>',
        '<a class="tab" href="v2.html">V2</a>',
        '<a class="tab" href="v3.html">V3</a>',
    ]
    for country in ordered():
        mark = " on" if country["code"] == active else ""
        parts.append(f'<a class="tab{mark}" href="{page_name(country)}">{country["name"]}</a>')
    return "".join(parts)


def write_page(path, companies, country="Кипр", code="cy", checked=None, total=None):
    payload = json.dumps(companies, ensure_ascii=False).replace("<", "\\u003c")
    note = "Обновлено " + date.today().isoformat()
    if checked is not None and total is not None and checked < total:
        note += f". Проверено {checked} из {total}"
    html = (
        PAGE.replace("/*DATA*/", payload)
        .replace("/*COUNTRY*/", country)
        .replace("/*NOTE*/", note)
        .replace("/*TABS*/", _tabs(code))
    )
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(html, encoding="utf-8")
    return path


def write_hub(path, cards):
    by_code = {card["code"]: card for card in cards}
    groups = []
    for title, level in (("Сначала", 1), ("Дальше", 2), ("Остальная Европа", 3)):
        items = []
        for country in ordered():
            if country["priority"] != level:
                continue
            card = by_code.get(country["code"]) or {}
            qa = card.get("qa_companies") or 0
            links = card.get("qa_links") or 0
            state = card.get("state") or "ещё не собрано"
            items.append(
                f'<a class="card" href="{page_name(country)}">'
                f'<b>{country["name"]}</b>'
                f'<strong>{qa}</strong>'
                f'<span>{card.get("total") or 0} собрано · {card.get("checked") or 0} проверено · {links} QA · {state}</span>'
                f"</a>"
            )
        groups.append(f'<section><h2>{title}</h2><div class="grid">{"".join(items)}</div></section>')
    html = HUB.replace("/*TABS*/", _tabs("")).replace("/*GROUPS*/", "".join(groups))
    html = html.replace("/*NOTE*/", "Обновлено " + date.today().isoformat())
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(html, encoding="utf-8")
    return path


PAGE = r"""<!DOCTYPE html>
<html lang="ru">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>/*COUNTRY*/</title>
<style>
  :root {
    --bg: #f3f0e8;
    --paper: #fffcf7;
    --ink: #1c1915;
    --muted: #5e584e;
    --line: #e2dcd0;
    --accent: #1f4b3a;
  }
  * { box-sizing: border-box; }
  body {
    margin: 0;
    background: var(--bg);
    color: var(--ink);
    font: 16px/1.45 "Avenir Next", "Segoe UI", sans-serif;
  }
  main { max-width: 1440px; margin: 0 auto; padding: 22px 24px 64px; width: 100%; box-sizing: border-box; }
  .tabs { display: flex; gap: 6px; flex-wrap: wrap; margin: 0 0 22px; }
  .tab {
    border: 1px solid var(--line);
    background: var(--paper);
    color: var(--ink);
    text-decoration: none;
    padding: 6px 10px;
    font-size: 14px;
  }
  .tab.on { background: var(--accent); color: #f6f3ec; border-color: var(--accent); }
  h1 { font-size: 40px; line-height: 1; margin: 0; letter-spacing: -0.04em; }
  .note { color: var(--muted); margin: 8px 0 18px; }
  .qa { display: flex; gap: 36px; align-items: flex-end; margin: 0 0 8px; }
  .qa strong {
    display: block;
    font-size: 48px;
    line-height: 0.9;
    letter-spacing: -0.05em;
    color: #111;
    font-weight: 700;
  }
  .qa em { font-style: normal; color: var(--muted); font-size: 15px; }
  .counts { display: flex; gap: 22px; color: var(--muted); margin: 0 0 16px; font-size: 14px; }
  .counts b { color: var(--ink); font-size: 18px; font-weight: 650; margin-right: 6px; }
  input[type="search"] {
    width: 100%;
    border: 1px solid var(--line);
    background: var(--paper);
    color: var(--ink);
    font: inherit;
    padding: 10px 12px;
    margin: 0 0 16px;
  }
  table { width: 100%; border-collapse: collapse; background: var(--paper); }
  th, td { text-align: left; vertical-align: top; padding: 12px 10px; border-bottom: 1px solid var(--line); }
  th { font-size: 12px; letter-spacing: 0.04em; text-transform: uppercase; color: var(--muted); font-weight: 600; }
  td a { color: var(--accent); }
  .name { font-weight: 650; }
  .meta { color: var(--muted); font-size: 13px; margin-top: 3px; }
  .jobs { margin: 0; padding: 0; list-style: none; }
  .jobs li { margin: 0 0 4px; }
  .empty { padding: 28px 10px; color: var(--muted); }
  @media (max-width: 700px) {
    .qa strong { font-size: 36px; }
    table, thead, tbody, tr, th, td { display: block; }
    thead { display: none; }
    td { border: 0; padding: 4px 10px; }
    tr { border-bottom: 1px solid var(--line); padding: 8px 0; }
  }
</style>
</head>
<body>
<main>
  <nav class="tabs">/*TABS*/</nav>
  <h1>/*COUNTRY*/</h1>
  <p class="note">/*NOTE*/</p>
  <div class="qa" id="qa"></div>
  <div class="counts" id="counts"></div>
  <input id="q" type="search" placeholder="Название или домен">
  <table>
    <thead><tr><th>Компания</th><th>Вакансии</th></tr></thead>
    <tbody id="rows"></tbody>
  </table>
</main>
<script>
const DATA = /*DATA*/;

function esc(value) {
  return String(value || "").replace(/[&<>"]/g, ch => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[ch]));
}

function hasQa(row) {
  return (row.qa || []).length > 0;
}

function visible(query) {
  const q = query.trim().toLowerCase();
  return DATA.filter(row => {
    if (!q) return true;
    return (row.name + " " + row.domain).toLowerCase().includes(q);
  }).sort((a, b) => {
    const rank = Number(hasQa(b)) - Number(hasQa(a));
    if (rank) return rank;
    return (a.name || a.domain).localeCompare(b.name || b.domain, "en", { sensitivity: "base" });
  });
}

function draw(query) {
  const rows = visible(query || "");
  const qaLinks = DATA.reduce((sum, row) => sum + (row.qa || []).length, 0);
  const qaCompanies = DATA.filter(hasQa).length;
  const checked = DATA.filter(row => row.scan && row.scan !== "ещё не открывали").length;
  document.getElementById("qa").innerHTML =
    `<div><strong>${qaCompanies}</strong><em>компаний с QA</em></div>` +
    `<div><strong>${qaLinks}</strong><em>ссылок на QA</em></div>`;
  document.getElementById("counts").innerHTML =
    `<div><b>${rows.length}</b>на экране</div>` +
    `<div><b>${DATA.length}</b>собрано</div>` +
    `<div><b>${checked}</b>проверено</div>`;
  const body = document.getElementById("rows");
  if (!rows.length) {
    body.innerHTML = `<tr><td class="empty" colspan="2">Под этот поиск ничего не попало.</td></tr>`;
    return;
  }
  body.innerHTML = rows.map(row => {
    const shown = (row.qa || []).slice(0, 18);
    const more = (row.qa || []).length - shown.length;
    const jobs = shown.map(job => {
      const place = job.location ? ` — ${esc(job.location)}` : "";
      return `<li><a href="${esc(job.url)}">${esc(job.title)}</a>${place}</li>`;
    }).join("");
    const extra = more > 0 ? `<li class="meta">ещё ${more}</li>` : "";
    const page = row.career_url
      ? ` <a href="${esc(row.career_url)}">страница карьеры</a>`
      : "";
    const vacancies = jobs
      ? `<ul class="jobs">${jobs}${extra}</ul>`
      : `<span class="meta">${esc(row.scan || "ещё не открывали")}</span>${page}`;
    return `<tr>
      <td><div class="name">${esc(row.name)}</div><div class="meta"><a href="https://${esc(row.domain)}">${esc(row.domain)}</a></div></td>
      <td>${vacancies}</td>
    </tr>`;
  }).join("");
}

document.getElementById("q").addEventListener("input", event => draw(event.target.value));
draw("");
</script>
</body>
</html>
"""

HUB = r"""<!DOCTYPE html>
<html lang="ru">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Страны</title>
<style>
  :root { --bg: #f3f0e8; --paper: #fffcf7; --ink: #1c1915; --muted: #5e584e; --line: #e2dcd0; --accent: #1f4b3a; }
  * { box-sizing: border-box; }
  body { margin: 0; background: var(--bg); color: var(--ink); font: 16px/1.45 "Avenir Next", "Segoe UI", sans-serif; }
  main { max-width: 1440px; margin: 0 auto; padding: 22px 24px 64px; width: 100%; box-sizing: border-box; }
  .tabs { display: flex; gap: 6px; flex-wrap: wrap; margin: 0 0 22px; }
  .tab { border: 1px solid var(--line); background: var(--paper); color: var(--ink); text-decoration: none; padding: 6px 10px; font-size: 14px; }
  .tab.on { background: var(--accent); color: #f6f3ec; border-color: var(--accent); }
  h1 { font-size: 40px; margin: 0; letter-spacing: -0.04em; }
  .note { color: var(--muted); margin: 8px 0 8px; }
  h2 { font-size: 13px; letter-spacing: 0.06em; text-transform: uppercase; color: var(--muted); margin: 22px 0 10px; }
  .grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(180px, 1fr)); gap: 10px; }
  .card { display: block; background: var(--paper); border: 1px solid var(--line); color: inherit; text-decoration: none; padding: 12px; }
  .card b { display: block; }
  .card strong { display: block; font-size: 32px; letter-spacing: -0.04em; margin-top: 6px; }
  .card span { color: var(--muted); font-size: 13px; }
</style>
</head>
<body>
<main>
  <nav class="tabs">/*TABS*/</nav>
  <h1>Европа</h1>
  <p class="note">/*NOTE*/. Сначала компании с QA, ниже все собранные: у кого ролей нет, виден статус проверки.</p>
  /*GROUPS*/
</main>
</body>
</html>
"""
