/* Фон: значок на иконке. «1» — на странице вакансия, «✓» — она уже в твоей системе,
   на самом инструменте — своя иконка и никакого счёта. */
let BASE = 'http://localhost:8765';
let OWN = /^https?:\/\/(localhost|127\.0\.0\.1):8765(\/|$)/;
async function loadBase() {
  try {
    const stored = await chrome.storage.local.get(['klivas_base']);
    if (stored.klivas_base) BASE = String(stored.klivas_base).replace(/\/$/, '');
  } catch (e) { /* default */ }
}
const ICON = { 16: 'icon16.png', 48: 'icon48.png', 128: 'icon128.png' };
const HOME = { 16: 'icon-home16.png', 48: 'icon-home48.png', 128: 'icon-home128.png' };

const quiet = p => p.catch(() => {});
const TITLES = {
  en: { home: 'Job Search Toolkit — you are in the toolkit', none: 'Match Score: no job on this page',
        job: 'Match Score: job found — check your match', saved: 'Match Score: already saved — ' },
  uk: { home: 'Job Search Toolkit — ти в інструменті', none: 'Match Score: на сторінці немає вакансії',
        job: 'Match Score: знайдено вакансію — перевір збіг', saved: 'Match Score: уже збережено — ' },
  ru: { home: 'Job Search Toolkit — ты в инструменте', none: 'Match Score: вакансии на странице не видно',
        job: 'Match Score: найдена вакансия — проверь совпадение', saved: 'Match Score: уже сохранена — ' }
};
async function titles() {
  try { const v = (await chrome.storage.local.get('ui')).ui; if (TITLES[v]) return TITLES[v]; } catch (e) { /* по умолчанию */ }
  const nav = (navigator.language || 'en').slice(0, 2);
  return TITLES[nav] || TITLES[nav === 'uk' ? 'uk' : 'en'];
}

async function mark(tabId, url, job) {
  const tt = await titles();
  if (OWN.test(url)) {
    await quiet(chrome.action.setIcon({ tabId, path: HOME }));
    await quiet(chrome.action.setBadgeText({ tabId, text: '' }));
    await quiet(chrome.action.setTitle({ tabId, title: tt.home }));
    return;
  }
  await quiet(chrome.action.setIcon({ tabId, path: ICON }));
  if (!job) {
    await quiet(chrome.action.setBadgeText({ tabId, text: '' }));
    await quiet(chrome.action.setTitle({ tabId, title: tt.none }));
    return;
  }
  await quiet(chrome.action.setBadgeBackgroundColor({ tabId, color: '#4f8cff' }));
  await quiet(chrome.action.setBadgeText({ tabId, text: '1' }));
  await quiet(chrome.action.setTitle({ tabId, title: tt.job }));
  try {
    await loadBase();
    const headers = {};
    try {
      const auth = await chrome.storage.local.get(['ext_access']);
      if (auth.ext_access) headers.Authorization = 'Bearer ' + auth.ext_access;
    } catch (e) { /* no token */ }
    const r = await fetch(BASE + '/api/lookup?url=' + encodeURIComponent(url), { headers });
    const d = await r.json();
    if (d.found) {
      await quiet(chrome.action.setBadgeBackgroundColor({ tabId, color: '#2e9e63' }));
      await quiet(chrome.action.setBadgeText({ tabId, text: '✓' }));
      await quiet(chrome.action.setTitle({ tabId, title: tt.saved + d.company + ' · ' + d.role }));
    }
  } catch (e) { /* сервер не запущен — остаётся «1» */ }
}

chrome.runtime.onMessage.addListener((msg, sender) => {
  if (msg && msg.type === 'detect' && sender.tab) {
    mark(sender.tab.id, msg.url || sender.tab.url || '', !!msg.job);
    if (msg.job) prefetchIntel(sender.tab.id, msg.url || sender.tab.url || '');
  }
  if (msg && msg.type === 'saved' && msg.tabId) mark(msg.tabId, msg.url || '', true);
});

const intelSeen = new Set();
async function prefetchIntel(tabId, url) {
  if (!url || intelSeen.has(url)) return;
  intelSeen.add(url);
  try {
    const res = await chrome.scripting.executeScript({ target: { tabId }, files: ['extract.js'] });
    const snap = res && res[0] && res[0].result;
    if (!snap || !snap.isJob || !snap.text || snap.text.trim().length < 40) return;
    await fetch(BASE + '/api/intel', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        text: String(snap.text).slice(0, 24000),
        company: snap.company || '',
        role: snap.role || '',
        url
      })
    });
  } catch (e) { /* страница закрыта или сервер не запущен */ }
}

chrome.tabs.onUpdated.addListener((tabId, info, tab) => {
  if (info.status === 'complete' && tab.url && OWN.test(tab.url)) mark(tabId, tab.url, false);
});
