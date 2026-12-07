/* Режим «Скаут»: ты сам копируешь страницу поиска (⌘A, ⌘C) и вставляешь сюда (⌘V).
   Этот файл не читает страницу: берёт только вставленный текст и отдаёт его локальному
   разбору на твоём же сервере (тот же адрес, что у расширения). Выключенная галочка оставляет расширение как было. */
(() => {
  window.SCOUT_ON = localStorage.getItem('scout') === '1';
  const toggle = document.getElementById('scoutOn');
  toggle.checked = window.SCOUT_ON;
  toggle.onchange = () => { localStorage.setItem('scout', toggle.checked ? '1' : '0'); location.reload(); };
  if (!window.SCOUT_ON) return;

  document.getElementById('app').style.display = 'none';
  const applyBar = document.getElementById('applyBar');
  if (applyBar) applyBar.style.display = 'none';
  document.getElementById('bar').style.display = 'none';
  const root = document.getElementById('scout');
  root.style.display = 'block';

  const el = (tag, cls, text) => {
    const e = document.createElement(tag);
    if (cls) e.className = cls;
    if (text !== undefined) e.textContent = text;
    return e;
  };
  const box = el('textarea', 'sc-box');
  box.placeholder = 'Вставьте сюда страницу: на LinkedIn ⌘A, ⌘C, здесь ⌘V';
  const status = el('div', 'sub');
  const list = el('div');
  const all = el('a', 'sub', 'Все посты с причинами и полным текстом');
  all.target = '_blank';
  resolveBase().then(({ base }) => { all.href = base + '/scout'; });
  root.append(box, status, list, all);

  async function call(body) {
    const r = await apiFetch('/api/clip', body ? { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) } : undefined);
    if (!r.ok) throw new Error('ответ ' + r.status);
    return r.json();
  }
  const down = e => { status.className = 'bad'; status.textContent = 'Сервер не отвечает (запущен ли ./run.sh?): ' + e.message; };
  const say = text => { status.className = 'sub'; status.textContent = text; };

  function card(p, isNew) {
    const c = el('div', 'sc-card ' + p.group);
    const head = el('div', 'sc-head');
    head.append(el('b', '', p.author || 'автор не определён'),
      el('span', 'sub', [isNew ? 'новый' : '', p.when].filter(Boolean).join(' · ')));
    const text = el('div', 'sc-text', p.text.slice(0, 220) + (p.text.length > 220 ? '…' : ''));
    text.onclick = () => { const full = text.dataset.full !== '1'; text.dataset.full = full ? '1' : ''; text.textContent = full ? p.text : p.text.slice(0, 220) + '…'; };
    c.append(head, el('div', 'sc-why', (p.group === 'take' ? 'БРАТЬ: ' : 'Глянуть: ') + p.why), text);
    const row = el('div', 'sc-row');
    const link = el('input');
    link.placeholder = 'Ссылка из «Copy link to post»';
    const send = el('button', '', 'На доску');
    const skip = el('button', 'ghost', 'Убрать');
    send.onclick = async () => {
      send.disabled = true;
      try {
        const a = await call({ action: 'take', id: p.id, url: link.value });
        if (!a.ok) { say(a.error); send.disabled = false; return; }
        say((p.author || 'Пост') + ': ' + a.note);
        c.remove();
      } catch (e) { down(e); send.disabled = false; }
    };
    skip.onclick = async () => { try { await call({ action: 'drop', id: p.id }); c.remove(); } catch (e) { down(e); } };
    row.append(link, send, skip);
    c.append(row);
    return c;
  }

  function draw(open, fresh) {
    const ids = new Set((fresh || []).map(p => p.id));
    list.replaceChildren(...open.map(p => card(p, ids.has(p.id))));
    if (!open.length) list.append(el('p', 'sub', 'Подходящих постов в работе нет.'));
  }

  async function run(text, html) {
    if (!text.trim()) return;
    say('Разбираю…');
    try {
      const a = await call({ text, html });
      box.value = '';
      draw(a.open, a.new);
      if (!a.found) { status.className = 'warn'; status.textContent = 'Посты в тексте не найдены. Скопируйте всю страницу поиска.'; return; }
      const n = g => a.new.filter(p => p.group === g);
      say(`В тексте ${a.found}, новых ${a.new.length}: брать ${n('take').length}, глянуть ${n('look').length}, отсеяно ${n('skip').length}` +
        (n('take').length ? '. Брать: ' + n('take').map(p => p.author).join(', ') : ''));
      const skipped = n('skip');
      if (skipped.length) {
        const d = el('details', 'sub');
        d.append(el('summary', '', 'Отсеянные из этой вставки'), ...skipped.map(p => el('div', '', (p.author || '?') + ': ' + p.why)));
        list.append(d);
      }
    } catch (e) { down(e); }
  }

  box.addEventListener('paste', e => { e.preventDefault(); run(e.clipboardData.getData('text/plain'), e.clipboardData.getData('text/html')); });
  call().then(a => draw(a.open)).catch(down);
  setTimeout(() => box.focus(), 50);
})();
