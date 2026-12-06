/* Попап Match Score. Один язык — выбранный (i18n.js). Сверху — какая вакансия, в
   середине — шкала, выбор CV и условия, внизу — прибитые кнопки. Chrome не даёт
   попапу быть выше 600px, поэтому пройденные условия свёрнуты в одну строку. */
let BASE = 'http://localhost:8765';
let OWN = /^https?:\/\/(localhost|127\.0\.0\.1):8765(\/|$)/;
function setBase(url) {
  BASE = String(url || BASE).replace(/\/$/, '');
  try {
    const u = new URL(BASE);
    const host = u.hostname.replace(/\./g, '\\.');
    OWN = new RegExp('^' + u.protocol.replace(':', '\\:') + '\\/\\/' + host + '(?:\\:' + u.port + ')?(\\/|$)');
  } catch (e) { /* keep default */ }
}
const app = document.getElementById('app');
const applyBar = document.getElementById('applyBar');
const barEl = document.getElementById('bar');
let TAB = null, SNAP = null, LOOK = null, SCORE = null, CV = null, VIEW = null;
let scoring = false, refreshTimer = null;
let INTEL = null, intelKey = '', intelSeq = 0;

const esc = s => String(s == null ? '' : s)
  .replace(/[&<>"]/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));
const on = (id, fn) => { const el = document.getElementById(id); if (el) el.onclick = fn; };
const openTab = url => { chrome.tabs.create({ url: fixOpen(url) }); window.close(); };
function fixOpen(url) {
  let u = String(url || '');
  if (/^https?:\/\/(localhost|127\.0\.0\.1):\d+\/#[^/]/.test(u)) u = u.replace(/\/(#)/, '/app/$1');
  return u;
}
function openThread(open, tail) {
  let u = fixOpen(open || (BASE + '/app/'));
  if (tail) {
    if (u.includes('#')) u += (String(tail).startsWith('/') ? tail : '/' + tail);
    else u += '#' + String(tail).replace(/^\//, '');
  }
  openTab(u);
}

// каждый экран — функция: при смене языка просто рисуем его заново
function view(fn) { VIEW = fn; fn(); }
function show(html) {
  if (applyBar) applyBar.innerHTML = '';
  // переключатель языка — в строке под названием вакансии (экономит высоту), иначе внизу
  const langs = `<span class="langs">${['en', 'uk', 'ru'].map(l =>
    `<a href="#" data-ui="${l}" class="${l === UI ? 'on' : ''}">${l === 'uk' ? 'UA' : l.toUpperCase()}</a>`).join(' · ')}</span>`;
  app.innerHTML = html;
  const slot = document.getElementById('langSlot');
  if (slot) slot.innerHTML = langs; else app.insertAdjacentHTML('beforeend', `<div class="langs-bottom">${langs}</div>`);
  app.querySelectorAll('[data-ui]').forEach(a => a.onclick = async e => {
    e.preventDefault();
    UI = a.dataset.ui;
    try { await chrome.storage.local.set({ ui: UI }); } catch (err) { /* не критично */ }
    // серверные тексты (условия, язык вакансии) тоже на новом языке — пересчитываем
    if (SCORE) return rescore();
    if (VIEW) VIEW();
  });
}
function bar(buttons) {
  const list = (buttons || []).filter(Boolean);
  barEl.innerHTML = list.map((b, i) => `<button id="bar${i}" class="${b.ghost ? 'ghost' : ''}">${esc(b.label)}</button>`).join('');
  list.forEach((b, i) => on('bar' + i, b.fn));
}

/* ---------- шкала ---------- */
const EDGES = [25, 40, 55, 70, 101];
const COLORS = ['var(--s1)', 'var(--s2)', 'var(--s3)', 'var(--s4)', 'var(--s5)'];
const bandIndex = v => EDGES.findIndex(e => v < e);
let DUP_HIDE = new Set();
const dupKeyOf = top => {
  if (!top) return '';
  return ['dup', (LOOK && LOOK.slug) || '', top.kind || '', top.company || '', top.role || ''].join('|');
};
async function loadDupHide() {
  try {
    const store = await chrome.storage.local.get(['dupDismissed']);
    DUP_HIDE = new Set(Object.keys(store.dupDismissed || {}));
  } catch (e) { DUP_HIDE = new Set(); }
}
async function dismissDup(top) {
  const key = dupKeyOf(top);
  if (!key) return;
  DUP_HIDE.add(key);
  try {
    const store = await chrome.storage.local.get(['dupDismissed']);
    const map = Object.assign({}, store.dupDismissed || {});
    map[key] = Date.now();
    await chrome.storage.local.set({ dupDismissed: map });
  } catch (e) { /* local only */ }
  if (VIEW) VIEW();
}

// value = null — оценки нет: вместо цифры знак (? — ещё не проверено, — — нечего оценивать).
// Цифра того же цвета, что и зона шкалы, где стоит стрелка.
function gauge(value, mark) {
  const W = 184, H = 96, C = [92, 86], R = 72, SW = 11, idle = value == null;
  const pt = (v, r) => { const t = Math.PI * (1 - Math.max(0, Math.min(100, v)) / 100); return [C[0] + r * Math.cos(t), C[1] - r * Math.sin(t)]; };
  let from = 0, segs = '';
  EDGES.forEach((edge, i) => {
    const to = Math.min(edge, 100), [x1, y1] = pt(from, R), [x2, y2] = pt(to, R);
    segs += `<path d="M${x1.toFixed(1)} ${y1.toFixed(1)} A${R} ${R} 0 0 1 ${x2.toFixed(1)} ${y2.toFixed(1)}"
      fill="none" stroke="${COLORS[i]}" stroke-width="${SW}" opacity="${idle ? 0.22 : 1}"/>`;
    from = to;
  });
  let needle = '';
  if (!idle) {
    const [nx, ny] = pt(value, R), [ix, iy] = pt(value, R - 21);
    needle = `<line x1="${ix.toFixed(1)}" y1="${iy.toFixed(1)}" x2="${nx.toFixed(1)}" y2="${ny.toFixed(1)}"
      stroke="var(--ink)" stroke-width="3" stroke-linecap="round"/><circle cx="${nx.toFixed(1)}" cy="${ny.toFixed(1)}" r="4" fill="var(--ink)"/>`;
  }
  const color = idle ? 'var(--sub)' : COLORS[bandIndex(value)];
  return `<svg width="${W}" height="${H}" viewBox="0 0 ${W} ${H}" role="img" style="flex:none"
      aria-label="${idle ? '' : value + '%'}">${segs}${needle}
    <text x="${C[0]}" y="${C[1] - 6}" text-anchor="middle" fill="${color}"
      style="font-size:27px;font-weight:800">${idle ? (mark || '?') : value + '%'}</text></svg>`;
}

// шкала по центру, под ней — статус зоны и короткий посыл; остальные цифры — ниже, у своих блоков
function hero(value, title, sub, color, mark, extra) {
  return `<div class="hero">${gauge(value, mark)}
    <div class="verdict" style="color:${color || 'var(--ink)'}">${esc(title)}</div>
    ${sub ? `<div class="sub">${esc(sub)}</div>` : ''}${extra || ''}</div>`;
}

/* ---------- сеть ---------- */
async function call(path, body) {
  const r = await apiFetch(path, body
    ? { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(Object.assign({ ui: UI }, body)) } : {});
  const data = await r.json().catch(() => ({}));
  if (r.status === 404 && !data.error) { const e = new Error('stale'); e.stale = true; throw e; }
  if (!r.ok) throw new Error(data.error || r.statusText);
  return data;
}
const down = e => e.stale || /Failed to fetch|NetworkError|load failed/i.test(e.message || '');

function serverDown(stale) {
  view(() => {
    show(`<p class="bad">${esc(stale ? T('stale') : T('down', { base: BASE }))}</p>
      <p class="sub">${esc(stale ? T('restart') : T('start'))}</p>
      <p><code>cd ~/Desktop/personal/AI\\ Projects/job-search && ./run.sh</code></p>`);
    bar([{ label: T('b_retry'), ghost: true, fn: () => location.reload() }]);
  });
}

/* ---------- старт ---------- */
async function init() {
  await loadUi();
  await loadDupHide();
  try {
    const cfg = await resolveBase();
    setBase(cfg.base);
    const caps = await readCapabilities();
    if (caps.public_base_url) setBase(caps.public_base_url);
  } catch (e) { /* localhost default */ }
  [TAB] = await chrome.tabs.query({ active: true, currentWindow: true });
  const url = (TAB && TAB.url) || '';
  if (OWN.test(url)) return renderHome();
  if (!/^https?:/.test(url)) return view(() => { show(`<p class="sub">${esc(T('open_normal'))}</p>`); bar([]); });
  try {
    const res = await chrome.scripting.executeScript({ target: { tabId: TAB.id, allFrames: true }, files: ['extract.js'] });
    const failed = (res || []).filter(item => item && item.error);
    if (!res || (!res.some(item => item && item.result) && failed.length)) {
      throw new Error((failed[0] && failed[0].error && failed[0].error.message) || 'extract');
    }
    SNAP = mergeFrameSnapshots(res);
  } catch (e) {
    return view(() => { show(`<p class="bad">${esc(T('read_fail'))}</p><p class="sub">${esc(e.message)}</p>`); bar([]); });
  }
  // страница отклика часто не похожа на вакансию. Если адрес уже привязан — открываем ту карточку.
  if (!SNAP || !SNAP.ok || !SNAP.isJob) {
    const page = (TAB && TAB.url) || '';
    try {
      LOOK = await call('/api/lookup', { url: page, canon: '', company: '', role: '', text: '' });
    } catch (e) {
      if (down(e)) return serverDown(e.stale);
      LOOK = { found: false, similar: [] };
    }
    if (LOOK.found) {
      const pageSnap = SNAP || {};
      SNAP = {
        ok: true, isJob: true, url: page, canon: pageSnap.canon || '',
        company: LOOK.company || pageSnap.company || '', role: LOOK.role || pageSnap.role || '',
        text: pageSnap.text || '', questions: pageSnap.questions || [], fields: pageSnap.fields || [],
        hasForm: !!pageSnap.hasForm, part: pageSnap.hasForm ? 'application' : (pageSnap.part || 'application'),
        formSource: pageSnap.formSource || ''
      };
      CV = cvItems()[cvItems().length - 1].id;
      return rescore();
    }
    return view(renderNoJob);
  }
  try {
    LOOK = await call('/api/lookup', {
      url: SNAP.url, canon: SNAP.canon || '', company: SNAP.company || '',
      role: SNAP.role || '', text: (SNAP.text || '').slice(0, 6000)
    });
  } catch (e) {
    if (down(e)) return serverDown(e.stale);
    LOOK = { found: false, similar: [] };
  }
  // для сохранённой вакансии показываем её имя, а не то, что угадали по странице.
  // оценка уже посчитана в треде — открытие попапа не должно сбрасывать её в «?»
  if (LOOK.found) {
    SNAP.company = LOOK.company || SNAP.company;
    SNAP.role = LOOK.role || SNAP.role;
    CV = cvItems()[cvItems().length - 1].id;
    return rescore();
  }
  view(renderIdle);
}

function renderNoJob() {
  const ver = (chrome.runtime.getManifest() || {}).version || '';
  show(hero(null, T('nojob_title'), T('nojob_sub'), '', '—') +
    linkPicker() +
    (ver ? `<p class="sub">plugin ${esc(ver)}</p>` : ''));
  bar([]);
  wire();
}

async function renderHome() {
  let h;
  try { h = await call('/api/home'); } catch (e) { return serverDown(e.stale); }
  view(() => {
    const gate = h.base_cv_ready === false
      ? `<div class="cond" style="margin-top:10px;border-color:var(--warn,#f59e0b)"><div style="flex:1"><b>Нужно базовое CV</b><div class="sub">Загрузите CV в Откликах, иначе совпадение и письма не соберутся.</div></div>
        <a href="#" id="openBaseCv" style="color:var(--accent)">Открыть</a></div>`
      : '';
    show(`<div class="top"><b>${esc(T('home_title'))}</b><div class="sub">${esc(T('home_sub', { n: h.count }))}</div></div>
      ${gate}
      <div class="conds" style="margin-top:10px">${h.threads.map(t => `<div class="cond"><div style="flex:1">
        <a href="#" data-open="${esc(t.open)}" style="color:var(--ink);text-decoration:none">${esc(t.company)}</a>
        <div class="sub">${esc(t.role)}</div></div><b class="sub">${t.coverage != null ? t.coverage + '%' : '—'}</b></div>`).join('')}</div>
      <p class="sub">${esc(T('home_badges'))}</p>`);
    app.querySelectorAll('[data-open]').forEach(a => a.onclick = e => { e.preventDefault(); chrome.tabs.update(TAB.id, { url: a.dataset.open }); window.close(); });
    const baseLink = app.querySelector('#openBaseCv');
    if (baseLink) baseLink.onclick = e => {
      e.preventDefault();
      chrome.tabs.create({ url: 'http://127.0.0.1:' + (localStorage.JOB_SEARCH_PORT || '8765') + '/app/#base' });
      window.close();
    };
    bar([]);
  });
}

/* ---------- куски экрана ---------- */
const saved = () => !!(LOOK && LOOK.found);

function duplicateAlert() {
  const list = (LOOK && LOOK.alerts) || [];
  if (!list.length) return '';
  const top = list[0];
  if (DUP_HIDE.has(dupKeyOf(top))) return '';
  const who = [top.company, top.role].filter(Boolean).join(' — ');
  const lineKey = top.kind === 'saved' ? 'dup_saved_line'
    : top.kind === 'role' ? 'dup_role'
    : top.kind === 'text' ? 'dup_text' : 'dup_company';
  const viaName = top.via === 'djinni' ? 'Djinni' : (top.via || '');
  const via = viaName ? T('dup_via', { via: viaName }) : '';
  const more = list.length > 1 ? T('dup_more', { n: list.length - 1 }) : '';
  const href = top.open || '';
  let detail = T(lineKey, { company: top.company || '', role: top.role || '' }).replace(/\s+[—-]\s*$/, '');
  const openBit = href
    ? `<a class="dup-open" id="dupOpen" href="${esc(href)}">${esc(T('dup_open'))}</a>`
    : '';
  return `<div class="dup${top.applied ? ' sent' : ''}">
    <div class="dup-row"><div class="dup-body">
      <b>${esc(top.applied ? T('dup_applied') : T('dup_saved'))}</b>
      <div class="who">${esc(who)}</div>
      <div class="sub">${esc(detail)}${via ? ' · ' + esc(via) : ''}${more ? ' · ' + esc(more) : ''}${openBit ? ' · ' + openBit : ''}</div>
      <label class="dup-ack"><input type="checkbox" id="dupAck"> ${esc(T('dup_ack'))}</label>
    </div></div>
  </div>`;
}

function linkPicker() {
  if (saved()) return '';
  return `<div class="linkbox"><b>${esc(T('link_title'))}</b>
    <input id="linkQ" placeholder="${esc(T('link_ph'))}" autocomplete="off">
    <div id="linkMenu" class="linkmenu"></div></div>`;
}

let LIST = null;

async function paintLinks() {
  const menu = document.getElementById('linkMenu');
  const box = document.getElementById('linkQ');
  if (!menu || !box) return;
  if (!LIST) {
    try {
      const data = await call('/api/vacancies');
      LIST = data.threads || [];
    } catch (e) {
      return;
    }
  }
  const draw = () => {
    const q = box.value.trim().toLowerCase();
    let shown;
    let example = false;
    if (q) {
      shown = LIST.filter(row => `${row.company} ${row.role}`.toLowerCase().includes(q)).slice(0, 8);
    } else {
      shown = LIST.slice(0, 1);
      example = shown.length > 0;
    }
    menu.classList.toggle('searching', !!q);
    menu.innerHTML = shown.map((row, i) =>
      `<button type="button" data-link="${esc(row.slug)}"><b>${esc(row.company)}</b><span class="sub">${esc(row.role)}${example && i === 0 ? ' · ' + esc(T('link_example')) : ''}</span></button>`
    ).join('') || `<div class="sub">${esc(T('link_empty'))}</div>`;
    menu.querySelectorAll('[data-link]').forEach(btn => { btn.onclick = () => linkTo(btn.dataset.link); });
  };
  box.oninput = draw;
  box.onfocus = draw;
  draw();
}

async function linkTo(slug) {
  const url = (SNAP && SNAP.url) || (TAB && TAB.url) || '';
  let data;
  try {
    data = await call('/api/link', { slug, url, has_form: !!(SNAP && SNAP.hasForm) });
  } catch (e) {
    if (down(e)) return serverDown(e.stale);
    return;
  }
  LOOK = {
    found: true, by: 'link', slug: data.slug, company: data.company, role: data.role,
    open: data.open, similar: [], applied: false,
    alerts: [{ kind: 'saved', company: data.company, role: data.role, open: data.open, applied: false }]
  };
  SNAP = SNAP || { questions: [], fields: [], hasForm: false, text: '' };
  SNAP.ok = true;
  SNAP.isJob = true;
  SNAP.url = url;
  SNAP.company = data.company || '';
  SNAP.role = data.role || '';
  SNAP.part = 'application';
  if (SNAP.hasForm || /\/(apply|application|form)\b|traffit\.com\/public\/form/i.test(url)) {
    SNAP.hasForm = true;
  }
  CV = cvItems()[cvItems().length - 1].id;
  rescore();
}

function timerRing() {
  if (!SCORE || SCORE.score == null || SCORE.weak || SCORE.no_description) return '';
  return `<svg class="tick run" id="tick" viewBox="0 0 16 16" width="18" height="18" role="img" aria-label="${esc(T('refresh_tip'))}">
    <title>${esc(T('refresh_tip'))}</title>
    <circle cx="8" cy="8" r="6" fill="none" stroke="#2b313c" stroke-width="2"></circle>
    <circle class="arc" cx="8" cy="8" r="6" fill="none" stroke="#4f8cff" stroke-width="2" stroke-linecap="round" transform="rotate(-90 8 8)"></circle>
  </svg>`;
}

function header() {
  return `<div class="top">
    <div class="row between"><div class="row" style="gap:2px;min-width:0"><b>${esc(SNAP.role || '—')}</b>
      <button class="icon" id="edit" title="${esc(T('edit'))}">✎</button></div>
      <span class="row" style="gap:8px">${timerRing()}${saved() ? `<a href="#" id="openSaved" class="pill" title="${esc(T(LOOK.by === 'url' ? 'saved_url' : 'saved_role'))}">${esc(T('saved'))}</a>` : ''}</span></div>
    <div class="row between"><div class="sub">${esc(SNAP.company || SNAP.site)}${SCORE && SCORE.lang ? ' · ' + esc(SCORE.lang) : ''}</div><span id="langSlot"></span></div>
    <div id="editBox" class="row hidden" style="margin-top:6px">
      <input id="company" value="${esc(SNAP.company)}" placeholder="${esc(T('company'))}" style="flex:1">
      <input id="role" value="${esc(SNAP.role)}" placeholder="${esc(T('role'))}" style="flex:1.4"></div></div>`;
}

/* ---------- выбор CV: базовое, потом версии CV под эту вакансию, у каждой — своя оценка ---------- */
const cvName = c => c.kind === 'base' ? T('cv_basic') : T('cv_version', { n: c.version || 1 });
function cvItems() {
  if (SCORE && SCORE.cvs) return SCORE.cvs;
  const list = [{ id: 'base', kind: 'base' }];
  if (saved()) list.push({ id: LOOK.slug, kind: 'version', latest: true, version: LOOK.versions || 1 });
  return list;
}
function cvSorted(list) {
  const rank = c => c.kind === 'base' ? -1 : (c.version || 0);
  return list.slice().sort((a, b) => {
    const as = a.score == null ? null : a.score;
    const bs = b.score == null ? null : b.score;
    if (as != null && bs != null && as !== bs) return bs - as;
    if (as == null && bs != null) return 1;
    if (bs == null && as != null) return -1;
    return rank(b) - rank(a);
  });
}

function cvPicker(idle) {
  const list = cvItems();
  if (!CV || !list.some(c => c.id === CV)) CV = list[list.length - 1].id;
  const cur = list.find(c => c.id === CV), more = list.length - 1;
  const shown = cvSorted(list);
  const label = c => `<span class="nm">${esc(cvName(c))}${c.latest ? ` <em>“${esc(T('latest'))}”</em>` : ''}</span>
    <span class="dt">${c.date ? esc(c.date.slice(5, 16)) : ''}</span>
    ${c.score != null ? `<b class="sc" style="color:${COLORS[bandIndex(c.score)]}">${c.score}%</b>` : ''}`;
  return `<h2>${esc(idle ? T('compare') : T('scored_with'))}</h2><div class="pick">
    <div id="pickBtn" class="pickbtn${more ? '' : ' single'}" role="button" tabindex="0">${label(cur)}
      ${more ? `<span class="cnt" title="${esc(T('cvs_title', { n: more }))}">+${more}</span><span class="chev">⌄</span>` : ''}</div>
    <div id="pickMenu" class="menu hidden">${shown.map(c =>
      `<div class="opt${c.id === CV ? ' on' : ''}" data-cv="${esc(c.id)}">${label(c)}</div>`).join('')}</div></div>`;
}

// было → стало: насколько выбранное CV сильнее (или слабее) другого
function deltaChip(s) {
  const list = s.cvs || [];
  const cur = list.find(c => c.id === s.cv);
  if (list.length < 2 || !cur) return '';
  const other = cur.kind === 'base' ? list[list.length - 1] : list[0];
  const d = cur.score - other.score;
  if (!d) return '';  // CV пока не отличаются — «41% → 41%» ничего не говорит
  return `<div class="delta ${d > 0 ? 'up' : d < 0 ? 'down' : ''}">${d > 0 ? '▲ +' + d : d < 0 ? '▼ −' + (-d) : '='}
    ${esc(T('vs', { name: cvName(other) + (other.latest ? ' “' + T('latest') + '”' : '') }))} · ${other.score}% → ${cur.score}%</div>`;
}

const ICON = { fail: '✕', check: '!', todo: '?', ok: '✓' };
const condText = k => k.code === 'form_q' ? k.line : k.label + ': ' + k.value;

function conditions(list, s) {
  if (!list || !list.length) return '';
  // одно и то же условие с одним выводом («$1000-1500» и «до $2000») — одной строкой
  const bad = [];
  for (const k of list.filter(x => x.fit && x.fit.verdict !== 'ok')) {
    const twin = bad.find(m => m.code !== 'form_q' && m.label === k.label && m.fit.verdict === k.fit.verdict && m.fit.why === k.fit.why);
    if (twin) twin.value += ' · ' + k.value; else bad.push(Object.assign({}, k));
  }
  const good = list.filter(k => k.fit && k.fit.verdict === 'ok');
  const n = v => bad.filter(k => k.fit.verdict === v).length;
  const row = (k, go) => `<div class="cond ${k.fit.verdict}${go ? ' go' : ''}"${go ? ' data-resolve="1"' : ''}><span class="ic">${ICON[k.fit.verdict]}</span>
    <div style="flex:1"><div class="t">${esc(condText(k))}</div><div class="sub">${esc(k.fit.why)}</div></div>${go ? '<span class="arr">›</span>' : ''}</div>`;
  const names = [...new Set(good.map(k => k.code === 'form_q' ? T('answers') : k.label.toLowerCase()))];
  const okRow = good.length ? `<div class="cond ok more" id="okMore"><span class="ic">✓</span>
    <div>${esc(T('passed', { list: names.join(', ') }))} <span class="sub">(${good.length}) · ${esc(T('details'))}</span></div></div>
    <div id="okList" class="hidden">${good.map(k => row(k, false)).join('')}</div>` : '';
  const pill = n('fail') ? `<span class="pill bad">${esc(T('p_fail', { n: n('fail') }))}</span>`
    : n('todo') ? `<span class="pill warn">${esc(T('p_todo', { n: n('todo') }))}</span>`
    : n('check') ? `<span class="pill warn">${esc(T('p_check', { n: n('check') }))}</span>` : `<span class="pill">${esc(T('p_ok'))}</span>`;
  // сколько даст решение открытых пунктов — теперь здесь, у самих условий
  const hint = !s ? '' : s.capped === 'fail' ? T('h_fail', { p: s.potential })
    : s.capped === 'open' ? T('h_open', { n: s.open_items, p: s.potential })
    : s.capped === 'minor' ? T('h_minor', { n: s.open_items, p: s.potential }) : '';
  const hintRow = hint ? `<div class="hint ${s.capped === 'fail' ? 'bad' : 'warn'}"><span>${esc(hint)}</span>
    ${bad.length ? `<a href="#" id="resolve">${esc(T('resolve'))}</a>` : ''}</div>` : '';
  return `<h2>${esc(T('conds'))} ${pill}</h2>${hintRow}<div class="conds">${bad.map(k => row(k, true)).join('')}${okRow}</div>`;
}

function missingBlock(s) {
  const miss = (s.missing_must || []).slice(0, 8).map(m => `<span class="chip">${esc(m)}</span>`).join('');
  const note = `<span class="note">${esc(T('must', { n: s.must_coverage }))}${s.from_stored ? ' · ' + esc(T('stored')) : ''}${s.inferred ? ' · ' + esc(T('inferred')) : ''}</span>`;
  return miss ? `<h2>${esc(T('not_in_cv'))} ${note}</h2><div class="chips">${miss}</div>`
    : `<p class="plain" style="margin:10px 0 0">✓ ${esc(T('all_must'))}${s.from_stored ? ' · ' + esc(T('stored')) : ''}</p>`;
}

function scoreBlock(s) {
  if (!s) return hero(null, T('idle_title'), T('idle_sub'));
  if (s.weak) return hero(null, T('weak_title'), T('weak_sub'), '', '—');
  const i = bandIndex(s.score);
  return hero(s.score, T('band')[i], T('band_sub')[i], COLORS[i], '', deltaChip(s));
}

function compatibilityBlock(s) {
  const scored = !!(s && s.score != null && !s.weak && !s.no_description);
  const open = scored ? '' : ' open';
  const mark = scored ? ` · ${s.score}%` : '';
  return `<details class="compat"${open}><summary>${esc(T('compat_title'))}${esc(mark)}</summary><div class="compat-body">${scoreBlock(s)}</div></details>`;
}

function renderApplyBar() {
  if (!applyBar) return;
  if (!(SNAP && SNAP.hasForm && saved())) {
    applyBar.innerHTML = '';
    return;
  }
  applyBar.innerHTML = `<button id="autoApply" class="apply"><span aria-hidden="true">⚡</span>${esc(T('b_autofill'))}</button>`;
  on('autoApply', autofill);
}

// открытые пункты решаются в инструменте: сразу к блоку условий этой вакансии
function resolveInTool(e) {
  if (e) e.preventDefault();
  if (saved()) return openThread(LOOK.open, 'conditions');
  save('conditions');
}

function wire() {
  on('openSaved', e => { e && e.preventDefault(); openThread(LOOK.open); });
  on('dupOpen', e => {
    e && e.preventDefault();
    const top = ((LOOK && LOOK.alerts) || [])[0];
    if (top && top.open) openTab(top.open);
  });
  const ack = document.getElementById('dupAck');
  if (ack) ack.onchange = () => {
    if (!ack.checked) return;
    const top = ((LOOK && LOOK.alerts) || [])[0];
    dismissDup(top);
  };
  on('edit', () => document.getElementById('editBox').classList.toggle('hidden'));
  on('intelRefresh', () => { loadIntel(true); view(VIEW); });
  ['company', 'role'].forEach(id => { const el = document.getElementById(id); if (el) el.oninput = () => { SNAP[id] = el.value.trim(); }; });
  app.querySelectorAll('[data-open]').forEach(a => a.onclick = e => { e.preventDefault(); openTab(a.dataset.open); });
  on('okMore', () => document.getElementById('okList').classList.toggle('hidden'));
  on('resolve', resolveInTool);
  app.querySelectorAll('[data-resolve]').forEach(el => el.onclick = resolveInTool);
  const btn = document.getElementById('pickBtn'), menu = document.getElementById('pickMenu');
  if (btn && !btn.classList.contains('single')) {
    btn.onclick = e => { e.stopPropagation(); menu.classList.toggle('hidden'); btn.classList.toggle('open'); };
    document.onclick = () => { menu.classList.add('hidden'); btn.classList.remove('open'); };
    menu.querySelectorAll('[data-cv]').forEach(o => o.onclick = e => {
      e.stopPropagation();
      if (o.dataset.cv === CV) { menu.classList.add('hidden'); return; }
      CV = o.dataset.cv;
      if (SCORE) rescore(); else view(renderIdle);
    });
  }
  const fold = document.getElementById('intelFold');
  if (fold) fold.ontoggle = () => { INTEL_OPEN = fold.open; };
  paintLinks();
}

/* ---------- экраны ---------- */
function renderIdle() {
  loadIntel(false);
  show(`${header()}${duplicateAlert()}${linkPicker()}${compatibilityBlock(null)}${cvPicker(true)}${intelFold()}`);
  wire();
  renderApplyBar();
  bar([{ label: T('b_compare'), fn: rescore }]);
}

function scorePayload() {
  return { text: SNAP.text, questions: SNAP.questions, fields: SNAP.fields,
           url: SNAP.url, canon: SNAP.canon || '', part: SNAP.part || '', role: SNAP.role, cv: CV };
}

function armRefresh() {
  clearTimeout(refreshTimer);
  refreshTimer = setTimeout(tickRefresh, 10000);
  const el = document.getElementById('tick');
  if (!el) return;
  el.classList.remove('run');
  void el.getBoundingClientRect();
  el.classList.add('run');
}

async function tickRefresh() {
  if (scoring || !SNAP || !SCORE) {
    armRefresh();
    return;
  }
  scoring = true;
  try {
    const next = await call('/api/score', scorePayload());
    const changed = next.score !== SCORE.score || next.must_coverage !== SCORE.must_coverage
      || next.cv_file !== SCORE.cv_file;
    SCORE = next;
    CV = next.cv;
    if (changed && VIEW === renderScored) view(renderScored);
  } catch (e) { /* следующий заход через 10 секунд */ }
  scoring = false;
  armRefresh();
}

async function rescore() {
  if (scoring) return;
  scoring = true;
  clearTimeout(refreshTimer);
  bar([]);
  try {
    SCORE = await call('/api/score', scorePayload());
  } catch (e) {
    scoring = false;
    armRefresh();
    if (down(e)) return serverDown(e.stale);
    return view(() => { show(`<p class="bad">${esc(e.message)}</p>`); bar([{ label: T('b_back'), ghost: true, fn: () => view(renderIdle) }]); });
  }
  CV = SCORE.cv;
  scoring = false;
  view(renderScored);
  armRefresh();
}

function intelCard() {
  if (!INTEL) return '';
  if (INTEL.pending) return '<div class="intel"><p class="sub">Смотрю полный текст…</p></div>';
  if (!INTEL.ok || !INTEL.view) {
    return '<div class="intel"><p class="bad">Разбор не получился.</p><button id="intelRefresh" class="ghost">Обновить разбор</button></div>';
  }
  const office = INTEL.analysis && INTEL.analysis.office_probability;
  const color = office >= 61 ? '#ff6b5e' : office >= 21 ? '#ffb454' : '#57c98a';
  const meter = office == null ? '' : `<div class="meter" title="Вероятность обязательного офиса"><span style="width:${office}%;background:${color}"></span></div>`;
  const rows = INTEL.view.map(row => `<p class="ln ${esc(row.tone || 'ink')}">${esc(row.text)}</p>`).join('');
  return `<div class="intel">${meter}${rows}<button id="intelRefresh" class="ghost">Обновить разбор</button></div>`;
}

let INTEL_OPEN = false;
// разбор вакансии: свёрнут по умолчанию, лежит ниже оценки и выбора CV
function intelFold() {
  const card = intelCard();
  if (!card) return '';
  return `<details class="intelfold" id="intelFold"${INTEL_OPEN ? ' open' : ''}><summary>${esc(T('intel_title'))}</summary>${card}</details>`;
}

function markQuotes(data) {
  const analysis = (data && data.analysis) || {};
  const items = []
    .concat(analysis.geographical_restrictions || [], analysis.evidence_quotes || [])
    .filter(item => item && String(item).length > 12)
    .slice(0, 6);
  if (!items.length || !TAB) return;
  chrome.scripting.executeScript({
    target: { tabId: TAB.id },
    args: [items],
    func: quotes => {
      const id = 'klivas-intel-style';
      if (!document.getElementById(id)) {
        const style = document.createElement('style');
        style.id = id;
        style.textContent = '::highlight(klivas-block){background:#6b2a28;color:#fff7f4}';
        document.documentElement.appendChild(style);
      }
      if (!window.CSS || !CSS.highlights || typeof Highlight === 'undefined') return;
      const needles = quotes.map(item => String(item).toLowerCase());
      const ranges = [];
      const walker = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
      while (walker.nextNode()) {
        const node = walker.currentNode;
        const hay = (node.nodeValue || '').toLowerCase();
        if (!hay.trim()) continue;
        for (const needle of needles) {
          const at = hay.indexOf(needle);
          if (at < 0) continue;
          const range = new Range();
          range.setStart(node, at);
          range.setEnd(node, at + needle.length);
          ranges.push(range);
        }
      }
      CSS.highlights.set('klivas-block', new Highlight(...ranges));
    }
  }).catch(() => {});
}

function loadIntel(force) {
  if (!SNAP || !SNAP.isJob) return;
  const text = (SNAP.text || '').trim();
  if (text.length < 40) return;
  const key = (SNAP.url || '') + '\n' + text;
  if (!force && intelKey === key && INTEL && (INTEL.pending || INTEL.ok)) return;
  intelKey = key;
  INTEL = { pending: true };
  const seq = ++intelSeq;
  call('/api/intel', {
    text: text.slice(0, 24000),
    company: SNAP.company || '',
    role: SNAP.role || '',
    url: SNAP.url || '',
    force: !!force
  }).then(data => {
    if (seq !== intelSeq) return;
    INTEL = data;
    markQuotes(data);
    if (VIEW === renderScored || VIEW === renderIdle) view(VIEW);
  }).catch(e => {
    if (seq !== intelSeq) return;
    INTEL = { ok: false, error: e.message };
    if (VIEW === renderScored || VIEW === renderIdle) view(VIEW);
  });
}

function openPreview() {
  const slug = (LOOK && LOOK.slug) || '';
  const id = CV || slug;
  openTab(BASE + '/cv-preview?slug=' + encodeURIComponent(slug) + '&cv=' + encodeURIComponent(id));
}

function openLetterPreview() {
  const slug = (LOOK && LOOK.slug) || '';
  if (!slug) return;
  openTab(BASE + '/letter-preview?slug=' + encodeURIComponent(slug));
}

function renderScored() {
  loadIntel(false);
  const s = SCORE;
  if (s.no_description) {
    show(`${header()}${duplicateAlert()}${linkPicker()}${compatibilityBlock(s)}${hero(null, T('nodesc_title'), T('nodesc_sub'), '', '—')}${conditions(s.knockouts)}${intelFold()}`);
    wire();
    renderApplyBar();
    return bar([saved() ? { label: T('b_addq'), fn: save } : null]);
  }
  show(`${header()}${duplicateAlert()}${linkPicker()}${compatibilityBlock(s)}${s.weak ? '' : cvPicker() + conditions(s.knockouts, s) + missingBlock(s)}${intelFold()}`);
  wire();
  renderApplyBar();
  if (s.weak) return bar([]);
  const improve = saved()
    ? (s.score >= 100 ? null : { label: T('b_improve'), fn: () => openThread(LOOK.open) })
    : { label: T('b_save'), fn: () => save(true) };
  bar([
    improve,
    saved() && s.cv_file ? { label: T('b_file'), ghost: true, fn: openPreview } : null,
    saved() ? { label: T('b_letter'), ghost: true, fn: openLetterPreview } : null
  ]);
}

/* ---------- сохранение ---------- */
async function save(thenOpen) {
  bar([]);
  let data;
  try {
    data = await call('/api/capture', Object.assign({}, SNAP));
  } catch (e) {
    if (down(e)) return serverDown(e.stale);
    return view(() => { show(`<p class="bad">${esc(e.message)}</p>`); bar([{ label: T('b_back'), ghost: true, fn: () => view(renderScored) }]); });
  }
  LOOK = { found: true, by: 'url', slug: data.slug, company: data.company, role: data.role,
           coverage: data.coverage, open: data.open, similar: [],
           alerts: (LOOK && LOOK.alerts) || [], applied: !!(LOOK && LOOK.applied) };
  try { chrome.runtime.sendMessage({ type: 'saved', tabId: TAB.id, url: SNAP.url }); } catch (e) { /* значок обновится при перезаходе */ }
  if (thenOpen === true) return openThread(data.open);
  if (thenOpen === 'conditions') return openThread(data.open, 'conditions');
  CV = data.slug;
  await rescore();
}

/* ---------- автозаполнение ---------- */
async function autofill() {
  bar([]);
  show(`${header()}<p class="sub">${esc(T('af_prep'))}</p>`);
  let data, rep;
  try { data = await call('/api/autofill?slug=' + encodeURIComponent(LOOK.slug) + '&ui=' + UI); } catch (e) {
    if (down(e)) return serverDown(e.stale);
    return view(() => { show(`<p class="bad">${esc(e.message)}</p>`); bar([]); });
  }
  if (data.missing_profile.length) {
    return view(() => {
      show(`${header()}<p class="bad">${esc(T('af_missing', { list: data.missing_profile.join(', ') }))}</p>
        <p class="sub">${esc(T('af_fill'))}</p>`);
      bar([{ label: T('b_tool'), fn: () => openTab(BASE + '/') }]);
    });
  }
  data.ui = UI;
  try {
    const res = await chrome.scripting.executeScript({ target: fillTarget(TAB.id, SNAP && SNAP.frameId), world: 'MAIN', func: FILL_FORM, args: [data] });
    rep = res && res[0] && res[0].result;
  } catch (e) {
    return view(() => { show(`<p class="bad">${esc(T('af_fail'))}</p><p class="sub">${esc(e.message)}</p>`); bar([]); });
  }
  const rows = (arr, cls, ic) => arr.map(x => `<div class="cond ${cls}"><span class="ic">${ic}</span><div class="t">${esc(x)}</div></div>`).join('');
  const warn = [
    ...(data.answers || []).filter(a => a.warn).map(a => a.question + ': ' + a.warn),
    ...((rep && rep.skipped) || [])
  ];
  const still = [...new Set([...(rep.missing || []), ...(data.unanswered || []).map(u => u.question + ' — ' + u.why)])];
  view(() => {
    show(`${header()}
      ${still.length ? `<h2>${esc(T('af_todo'))} <span class="pill warn">${still.length}</span></h2><div class="conds">${rows(still, 'todo', '?')}</div>` : ''}
      ${warn.length ? `<h2>${esc(T('af_check'))}</h2><div class="conds">${rows(warn, 'check', '!')}</div>` : ''}
      <h2>${esc(T('af_done'))} <span class="pill">${rep.filled.length}</span></h2><div class="conds">${rows(rep.filled, 'ok', '✓')}</div>
      ${[data.cv && data.cv.filename, data.letter_file && data.letter_file.filename].filter(Boolean).length ? `<p class="sub">${esc(T('file_will'))}<br>${[data.cv && data.cv.filename, data.letter_file && data.letter_file.filename].filter(Boolean).map(n => `<b>${esc(n)}</b>`).join('<br>')}</p>` : ''}
      <p class="sub">${esc(T('af_note'))}</p>`);
    wire();
    bar([data.unanswered.length ? { label: T('b_answer'), fn: () => openThread(data.open) } : null,
         data.letter_file ? { label: T('b_letter'), ghost: true, fn: openLetterPreview } : null,
         data.cv ? { label: T('b_file'), ghost: true, fn: openPreview } : null,
         { label: T('b_done'), ghost: true, fn: () => window.close() }]);
  });
}

if (!window.SCOUT_ON) init();
