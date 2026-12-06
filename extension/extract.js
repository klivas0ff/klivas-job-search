/* Снятие вакансии с открытой страницы.
   Порядок источников: правило для конкретного сайта -> JSON-LD JobPosting ->
   самый «плотный» текстовый блок страницы. Последнее выражение файла — результат:
   именно его получает chrome.scripting.executeScript. */
(async () => {
  const clean = s => String(s || '')
    .replace(/ /g, ' ')
    .replace(/[ \t]{2,}/g, ' ')
    .replace(/\n[ \t]+/g, '\n')
    .replace(/\n{3,}/g, '\n\n')
    .trim();

  const txt = sel => {
    for (const one of sel.split('|')) {
      const el = document.querySelector(one.trim());
      if (el) {
        const v = clean(el.getAttribute && el.tagName === 'META'
          ? el.getAttribute('content') : el.innerText);
        if (v) return v;
      }
    }
    return '';
  };

  const decode = s => {
    const box = document.createElement('textarea');
    box.innerHTML = String(s);               // &lt;p&gt; -> <p>, &amp;nbsp; -> пробел
    return box.value;
  };

  const htmlToText = html => {
    if (!html) return '';
    // описание в JSON-LD часто приезжает дважды экранированным, поэтому декодируем
    // СНАЧАЛА — иначе теги остаются в тексте как «&lt;p&gt;»
    let s = decode(html);
    if (/</.test(s)) {
      s = s.replace(/<\s*(br|\/p|\/div|\/li|\/h[1-6]|\/tr)[^>]*>/gi, '\n')
        .replace(/<\s*li[^>]*>/gi, '\u2022 ')
        .replace(/<[^>]+>/g, '');
      s = decode(s);
    }
    return clean(s);
  };

  // Многие сайты кладут в JSON-LD сырые переводы строк внутри значений — по стандарту
  // это невалидный JSON, и строгий JSON.parse на них падает. Тогда выкидываем
  // управляющие символы и парсим ещё раз: иначе теряется лучший источник вакансии.
  const parseLoose = text => {
    try { return JSON.parse(text); } catch (e) { /* пробуем мягче */ }
    try { return JSON.parse(String(text).replace(/[\u0000-\u001f]/g, ' ')); } catch (e) { return null; }
  };

  /* ---------- 1. JSON-LD JobPosting ---------- */
  const locName = loc => {
    const one = Array.isArray(loc) ? loc[0] : loc;
    if (!one) return '';
    if (typeof one === 'string') return one;
    const a = one.address || one;
    return clean([a.addressLocality, a.addressRegion, a.addressCountry]
      .map(x => (typeof x === 'object' && x ? x.name : x)).filter(Boolean).join(', '));
  };

  const fromJsonLd = () => {
    const queue = [];
    for (const node of document.querySelectorAll('script[type="application/ld+json"]')) {
      const parsed = parseLoose(node.textContent);
      if (parsed) queue.push(parsed);
    }
    let guard = 0;
    while (queue.length && guard++ < 200) {
      const item = queue.shift();
      if (!item || typeof item !== 'object') continue;
      if (Array.isArray(item)) { queue.push(...item); continue; }
      if (item['@graph']) queue.push(...[].concat(item['@graph']));
      const type = [].concat(item['@type'] || '').join(' ');
      if (!/JobPosting/i.test(type)) continue;
      const org = item.hiringOrganization;
      const body = htmlToText(item.description || '');
      if (body.length < 300) continue;
      const remote = /TELECOMMUTE/i.test(String(item.jobLocationType || '')) ? 'Remote' : '';
      return {
        role: clean(item.title || ''),
        company: clean(typeof org === 'string' ? org : (org && org.name) || ''),
        location: locName(item.jobLocation) || remote,
        text: body,
        method: 'JSON-LD JobPosting'
      };
    }
    return null;
  };

  /* ---------- 2. правила под конкретные сайты ---------- */
  const SITES = [
    { host: /linkedin\./i, name: 'LinkedIn',
      role: '.job-details-jobs-unified-top-card__job-title|.topcard__title|.top-card-layout__title|h1',
      company: '.job-details-jobs-unified-top-card__company-name|.topcard__org-name-link|a[href*="/company/"]',
      loc: '.job-details-jobs-unified-top-card__bullet|.topcard__flavor--bullet',
      body: '#job-details|.jobs-description__content|.jobs-box__html-content|.show-more-less-html__markup|.description__text|[class*="jobs-description"]|[data-testid="expandable-text-box"]|.jobs-description-content__text' },
    { host: /greenhouse\.io/i, name: 'Greenhouse',
      role: 'h1.section-header|h1.app-title|h1', company: '.company-name',
      body: '#content|.job__description|main' },
    { host: /lever\.co/i, name: 'Lever',
      role: '.posting-headline h2|h2', loc: '.posting-categories .location|.sort-by-time',
      body: '[data-qa="job-description"]|.section-wrapper|.content' },
    { host: /ashbyhq\.com/i, name: 'Ashby',
      role: 'h1', body: '[class*="_description"]|[class*="jobPosting"]|main' },
    { host: /workable\.com/i, name: 'Workable', role: '[data-ui="job-title"]|h1',
      loc: '[data-ui="job-location"]',
      // описание, требования и бенефиты — три отдельных блока. Раньше брался только
      // первый: требований в тексте не было, must = 0, и плагин показывал «100%»
      bodyAll: ['[data-ui="job-description"]', '[data-ui="job-requirements"]', '[data-ui="job-benefits"]'],
      body: '[data-ui="overview"]|main' },
    { host: /smartrecruiters\.com/i, name: 'SmartRecruiters',
      // первый h1 на странице — пустой баннер «Internet Explorer 11 больше не поддерживается»,
      // его заполняет скрипт. Должность лежит в h1.job-title.
      // #st-jobDescription — только обязанности. Требования в #st-qualifications.
      // Если взять один блок, требований мало и оценка не считается.
      role: 'h1.job-title|h1[itemprop="title"]',
      company: '[itemprop="hiringOrganization"] [itemprop="name"]',
      bodyAll: ['#st-companyDescription', '#st-jobDescription', '#st-qualifications', '#st-additionalInformation'],
      body: '.job-sections|main' },
    { host: /recruitee\.com/i, name: 'Recruitee',
      role: 'h1', body: '.job-description|main' },
    { host: /teamtailor\.com/i, name: 'Teamtailor',
      role: 'h1', body: '.block-body|main' },
    { host: /indeed\./i, name: 'Indeed',
      role: 'h1.jobsearch-JobInfoHeader-title|h1',
      company: '[data-testid="inlineHeader-companyName"]|.jobsearch-CompanyInfoContainer a',
      body: '#jobDescriptionText' },
    { host: /glassdoor\./i, name: 'Glassdoor',
      role: 'h1', company: '[data-test="employer-name"]',
      body: '[class*="JobDetails_jobDescription"]|#JobDescriptionContainer' },
    { host: /djinni\.co/i, name: 'Djinni', role: 'h1',
      body: '.job-post__description|.profile-page-section|main', extra: () => djinniConditions() },
    { host: /ingamejob\.com/i, name: 'InGame Job',
      role: 'h1.text-success|h1',
      company: 'a[href*="/en/company/"]',
      bodyEach: '.job-view-single-section' },
    { host: /justjoin\.it/i, name: 'JustJoin.it',
      role: 'h1', body: '[class*="MuiBox-root"] [class*="description"]|main' },
    { host: /nofluffjobs\./i, name: 'NoFluffJobs',
      role: 'h1', body: 'nfj-posting-requirements|#posting-description|main' },
    { host: /welcometothejungle\.com/i, name: 'Welcome to the Jungle',
      role: 'h1', body: '[data-testid="job-section-description"]|main' },
    { host: /wellfound\.com|angel\.co/i, name: 'Wellfound',
      role: 'h1', body: '[class*="JobDescription"]|main' }
  ];

  /* Djinni: справа блок условий — стаж, вилка, формат, страны, уровень английского,
     навыки с годами. Это и есть отсекающие условия, в описании их часто нет вовсе.
     Строки «Your …» — это данные из ТВОЕГО профиля Djinni, не требования: выкидываем. */
  const djinniConditions = () => {
    const aside = document.querySelector('aside');
    if (!aside) return '';
    const lines = aside.innerText.split('\n').map(clean).filter(Boolean)
      .filter(l => !/^(your |apply for the job|response activity|last responded|see stats|see applicant)/i.test(l));
    const out = [];
    for (let i = 0; i < lines.length; i++) {
      if (/^countries where we consider candidates/i.test(lines[i])) continue;
      if (/^countries where we consider candidates/i.test(lines[i + 1] || '')) {
        out.push('Candidates must be located in: ' + lines[i]);
        continue;
      }
      out.push(lines[i].replace(/^(.+?)\s+(\d+)\s+years?$/i, '$1 — $2+ years'));
    }
    return out.length ? 'Requirements (Djinni)\n' + out.join('\n') : '';
  };

  const isTeamtailorSite = () => /teamtailor\.com$/i.test(location.hostname)
    || !!document.querySelector('script[src*="teamtailor-cdn"], script[src*="teamtailor"]')
    || !!document.querySelector('[data-careersite--jobs--form-overlay-job-application-url-value]')
    || /teamtailor/i.test(document.body && document.body.className || '');

  const fromSite = () => {
    let rule = SITES.find(s => s.host.test(location.hostname));
    if (!rule && isTeamtailorSite()) {
      rule = { host: /./, name: 'Teamtailor', role: 'h1', body: 'main|.block-body' };
    }
    if (!rule) return null;
    let body = '';
    if (rule.bodyEach) {
      body = clean([...document.querySelectorAll(rule.bodyEach)]
        .map(el => clean(el.innerText)).filter(Boolean).join('\n\n'));
    }
    if (body.length < 300 && rule.bodyAll) {
      body = clean(rule.bodyAll.map(sel => {
        const el = document.querySelector(sel);
        return el ? clean(el.innerText) : '';
      }).filter(Boolean).join('\n\n'));
    }
    if (body.length < 300 && rule.body) body = txt(rule.body);
    if (rule.extra) { const more = rule.extra(); if (more) body = clean(body + '\n\n' + more); }
    if (body.length < 300) return null;
    return {
      role: rule.role ? txt(rule.role) : '',
      company: rule.company ? txt(rule.company) : '',
      location: rule.loc ? txt(rule.loc) : '',
      text: body,
      method: rule.name
    };
  };

  /* ---------- обрезка хвоста: футер и «похожие вакансии» ---------- */
  const TAIL_JUNK = [
    'Get the LinkedIn app', 'LinkedIn Corporation', 'Get job alerts', 'Similar jobs',
    'People also viewed', 'More jobs', 'Похожие вакансии', 'Cookie Policy', 'Cookie Preferences',
    'Privacy Policy', 'Terms of Service', 'All rights reserved', 'Подписаться на рассылку',
    'Report this job', 'Пожаловаться на вакансию', 'Try Premium', 'Help Center',
    'Privacy & Terms', 'Ad Choices', 'Business Services'
  ];

  const trimTail = text => {
    let cut = text.length;
    for (const mark of TAIL_JUNK) {
      const at = text.indexOf(mark);
      // режем только если мусор действительно в хвосте, а не внутри описания
      if (at > text.length * 0.5 && at < cut) cut = at;
    }
    return clean(text.slice(0, cut));
  };

  /* ---------- 3. самый «плотный» блок текста ---------- */
  const fromDensity = () => {
    const junk = /(nav|header|footer|sidebar|menu|cookie|banner|subscribe|related|similar|recommend|breadcrumb)/i;
    const seen = [];
    for (const node of document.querySelectorAll('main, article, [role="main"], section, div')) {
      if (node.closest('nav, header, footer, aside')) continue;
      const mark = node.id + ' ' + (typeof node.className === 'string' ? node.className : '');
      if (junk.test(mark)) continue;
      const text = clean(node.innerText || '');
      if (text.length < 400) continue;
      const links = node.querySelectorAll('a').length;
      seen.push({ node, text, score: text.length - links * 60 });
    }
    if (!seen.length) return null;
    if (/linkedin\./i.test(location.hostname)) {
      const jobs = seen.filter(s =>
        /about the job|responsibilities|what we.?re looking for|qualifications/i.test(s.text) &&
        !/more jobs|people also viewed|similar jobs/i.test(s.text));
      if (jobs.length) {
        jobs.sort((a, b) => a.text.length - b.text.length);
        const pick = jobs.find(s => s.text.length > 700) || jobs[0];
        return { role: '', company: '', location: '', text: trimTail(pick.text), method: 'LinkedIn' };
      }
    }
    const top = Math.max(...seen.map(s => s.score));
    // из блоков сопоставимого объёма берём самый глубокий — он ближе к самой вакансии,
    // а не к обёртке всей страницы
    const depth = n => { let d = 0; while ((n = n.parentElement)) d++; return d; };
    const best = seen.filter(s => s.score >= top * 0.75).sort((a, b) => depth(b.node) - depth(a.node))[0];
    return { role: '', company: '', location: '', text: best.text, method: 'плотный блок текста' };
  };

  /* ---------- 4. вопросы формы отклика ----------
     Самое ценное на странице отклика: по документации Greenhouse, Ashby и Comeet
     автоотказ срабатывает по ответам в форме, а не по ключевым словам резюме.
     Вопрос почти никогда не лежит в <label> — у радиогрупп он привязан через
     aria-labelledby, поэтому читаем именно его. На Djinni текст вопроса — отдельный
     блок над радиокнопками, у кнопок подписи только Yes/No, а значения 1/0.
     Подпись варианта вопросом не считаем. «Save message as a template» и
     «Save this CV in my profile» — настройки страницы, не вопросы рекрутера. */
  const PERSONAL = /^(first ?name|last ?name|full ?name|name|e-?mail|phone|mobile|tel|address|city|postcode|post ?code|zip|country|state|region|headline|summary|linkedin|website|portfolio|github|photo|avatar|resume|cv|имя|фамилия|телефон|адрес|город|страна|повне ім|електронн\w* пошт|номер телефон|прізвище)\b/i;
  const OPTION_WORD = /^(yes|no|да|нет|так|ні|nie|tak|true|false|on|off)$/i;
  const SECTION_HEAD = /^(questions from the recruiter|message & contact details|job application|salary expectations|cv|resume|питання від рекрутера|вопросы рекрутера|вопросы от рекрутера)$/i;
  const UI_TOGGLE = /save (this )?(message|cv|resume)|save message as a template|(зберегти|сохранить) (це |это )?(повідомлення|сообщение|cv|резюме)|remember me/i;
  const COVER = /^(message|cover letter|covering letter|сопроводительное письмо|супровідний лист|повідомлення|сообщение)$/i;
  const UI_MARK = /save_msg_template|msg_template_name|template_name|save_cv|js-salary-input|js-cv-url-input|js-cv-file-input/i;

  const textOf = node => {
    if (!node) return '';
    return clean(node.innerText || '') || clean(node.textContent || '');
  };
  const polishLabel = s => clean(s).replace(/\s*\*+\s*/g, ' ').replace(/\s*required\s*$/i, '').trim();
  const cssEsc = s => (window.CSS && CSS.escape) ? CSS.escape(s) : String(s).replace(/["\\]/g, '\\$&');
  const markOf = el => [el.id, el.name, typeof el.className === 'string' ? el.className : ''].join(' ');

  const labelOf = el => {
    const byId = el.id && document.querySelector('label[for="' + cssEsc(el.id) + '"]');
    if (byId) return polishLabel(textOf(byId));
    const wrap = el.closest('label');
    if (wrap) return polishLabel(textOf(wrap));
    const near = nearbyLabel(el);
    return near ? polishLabel(near) : '';
  };

  const ariaLabel = el => {
    const ids = (el.getAttribute('aria-labelledby') || '').split(/\s+/).filter(Boolean);
    const parts = ids.map(id => { const n = document.getElementById(id); return n ? textOf(n) : ''; });
    return parts.filter(Boolean).join(' — ') || clean(el.getAttribute('aria-label') || '');
  };

  const groupLabel = el => {
    const group = el.closest('[role="radiogroup"], [role="group"], fieldset');
    if (group) {
      const viaAria = ariaLabel(group);
      if (viaAria && !OPTION_WORD.test(viaAria)) return viaAria;
      const legend = group.querySelector('legend');
      if (legend) { const t = textOf(legend); if (t && !OPTION_WORD.test(t)) return t; }
    }
    return '';
  };

  const optionText = el => {
    const own = labelOf(el);
    if (own && own.length <= 80) return own;
    const value = clean(el.value || '');
    if (value && value.length <= 80 && !/^(0|1|on|off|true|false)$/i.test(value)) return value;
    return '';
  };

  const isChromeControl = el => UI_MARK.test(markOf(el)) || UI_TOGGLE.test(optionText(el));

  const nearestText = (el, accept, stop) => {
    let node = el;
    for (let depth = 0; depth < 6 && node && node !== stop && node !== document.body; depth++) {
      for (let sib = node.previousElementSibling; sib; sib = sib.previousElementSibling) {
        if (sib.querySelector('input, textarea, select, button')) continue;
        const t = textOf(sib);
        if (accept(t)) return t;
      }
      node = node.parentElement;
    }
    return '';
  };

  const JUNK_FORM = /(flag|report|complain|abuse|subscribe|newsletter|search|login|sign-?in|feedback)/i;
  const formMark = f => [f.id, typeof f.className === 'string' ? f.className : '', f.getAttribute('action'), f.getAttribute('name')].join(' ');
  const visible = el => !!(el.offsetParent || el.getClientRects().length);
  const trap = el => {
    const blob = ((el.name || '') + ' ' + (typeof el.className === 'string' ? el.className : '')).toLowerCase();
    if (/hp_field|honeypot|honey-?pot|gotcha/.test(blob)) return true;
    const rect = el.getBoundingClientRect();
    return rect.width > 0 && rect.right < -200;
  };
  const formShown = f => {
    const box = f.getBoundingClientRect();
    return box.width > 80 && box.height > 80;
  };
  const dialogShown = el => {
    if (el.tagName === 'DIALOG' && !el.open) return false;
    const box = el.getBoundingClientRect();
    return box.width > 80 && box.height > 80;
  };
  const easyApplyDialog = () => [...document.querySelectorAll('dialog, [role="dialog"], .artdeco-modal, .jobs-easy-apply-modal')].find(el => {
    if (!dialogShown(el)) return false;
    const text = el.innerText || '';
    const resumeAndLetter = /upload resume|загрузить резюме|прикрепить резюме/i.test(text)
      && /cover letter|сопроводительн|супровідн/i.test(text);
    const stepped = /\d+\s*\/\s*\d+\s*pages/i.test(text) && /apply to|easy apply/i.test(text);
    return resumeAndLetter || stepped;
  });
  const formScope = () => {
    const dialog = easyApplyDialog();
    if (dialog) return dialog;
    const ttFrame = document.querySelector('turbo-frame#application_form');
    if (ttFrame) {
      const ttForm = ttFrame.querySelector('#job-application-form, form[action*="/applications"]');
      if (ttForm) return ttForm;
    }
    const ttForm = document.querySelector('#job-application-form, form[action*="/applications"][id*="application"]');
    if (ttForm && ttForm.querySelectorAll('input:not([type=hidden]), textarea, select').length >= 3) return ttForm;
    const forms = [...document.forms].filter(f => !JUNK_FORM.test(formMark(f)));
    const score = f => {
      const n = f.querySelectorAll('input:not([type=hidden]), textarea, select').length;
      let s = Math.min(n, 12);
      if (formShown(f)) s += 40;
      if (f.querySelector('input[type="file"]')) s += 15;
      if (f.closest('.job__form, #jobForm, .job__form-wrapper, .jobs__form-wrap')) s += 25;
      if (f.querySelector('input[type="email"]')) s += 8;
      return s;
    };
    forms.sort((a, b) => score(b) - score(a));
    return forms.length && score(forms[0]) >= 8 ? forms[0] : document.body;
  };
  const nearbyLabel = el => {
    let node = el;
    for (let depth = 0; depth < 8 && node && node !== document.body; depth++) {
      for (let sib = node.previousElementSibling; sib; sib = sib.previousElementSibling) {
        if (sib.matches && sib.matches('input, textarea, select, button')) continue;
        if (sib.querySelector && sib.querySelector('input, textarea, select, button')) continue;
        const nested = sib.tagName === 'LABEL' ? sib : (sib.querySelector && sib.querySelector('label'));
        const t = clean(nested ? textOf(nested) : textOf(sib));
        if (!t || t.length > 80 || /^\+\d{1,4}$/.test(t)) continue;
        return t;
      }
      node = node.parentElement;
    }
    return '';
  };

  const deepControls = root => {
    const found = [];
    const walk = node => {
      if (!node || !node.querySelectorAll) return;
      for (const el of node.querySelectorAll('input, textarea, select')) found.push(el);
      for (const el of node.querySelectorAll('*')) if (el.shadowRoot) walk(el.shadowRoot);
    };
    walk(root || document);
    return found;
  };
  const hostLabel = el => {
    const root = el.getRootNode && el.getRootNode();
    const host = root && root.host;
    return host ? clean(host.getAttribute('label') || host.getAttribute('aria-label') || '') : '';
  };

  const fromFormFields = () => {
    const questions = [];
    const fields = [];
    const groups = {};
    const scope = formScope();
    const inForm = scope !== document.body;
    const questionAbove = (el, optionLabels) => nearestText(el, t => {
      if (!t || t.length < 12 || t.length > 400) return false;
      if (OPTION_WORD.test(t) || SECTION_HEAD.test(t) || UI_TOGGLE.test(t) || COVER.test(t)) return false;
      if (optionLabels.some(o => o.toLowerCase() === t.toLowerCase())) return false;
      return true;
    }, scope);
    const fileHeading = el => nearestText(el, t => /^(cv|resume|curriculum vitae|резюме)$/i.test(t), scope);
    const fileCaption = el => {
      let node = el;
      for (let depth = 0; depth < 6 && node && node !== document.body; depth++) {
        const blob = textOf(node);
        if (/resume/i.test(blob) && /cover letter|сопроводительн|супровідн/i.test(blob)) {
          node = node.parentElement;
          continue;
        }
        const hit = [...node.querySelectorAll('button, label, h2, h3, span')]
          .map(item => textOf(item))
          .find(item => /^(upload )?(resume|cover letter)$|^(резюме|сопроводительное письмо|супровідний лист)$/i.test(item));
        if (hit) return hit;
        node = node.parentElement;
      }
      return '';
    };
    for (const el of deepControls(scope)) {
      if (el.type === 'hidden' || el.type === 'submit' || el.type === 'button' || trap(el)) continue;
      if (el.getAttribute('aria-hidden') === 'true' || el.closest('.phone-dropdown, .v-overlay')) continue;
      if (el.closest('form') && JUNK_FORM.test(formMark(el.closest('form')))) continue;
      // поиск сайта — не вопрос анкеты: у LinkedIn поле «Search by title, skill, or company»
      // живёт вне <form>, в шапке, как combobox
      const inEasy = scope !== document.body && scope.contains(el);
      if (!inEasy && (el.type === 'search' || el.getAttribute('role') === 'combobox' ||
          el.closest('header, nav, [role="search"], [role="banner"], .global-nav') ||
          /search|describe the job|поиск|пошук|szukaj/i.test([el.getAttribute('aria-label'), el.placeholder, el.name, el.id].join(' ')))) continue;
      const kind = (el.tagName === 'SELECT' ? 'select' : (el.type || 'text')).toLowerCase();
      // форма отклика на Djinni лежит в DOM скрытой, пока не нажали Apply: радио и
      // чекбоксы читались, а текст вопроса и письмо — нет. Внутри выбранной формы читаем всё
      if (!inForm && kind !== 'radio' && kind !== 'checkbox' && kind !== 'file' && !visible(el)) continue;

      if (kind === 'file' || /js-cv-file-input|js-cv-url-input/i.test(markOf(el))) {
        const named = labelOf(el);
        if (/photo|avatar/i.test(named)) { fields.push(named); continue; }
        const shown = (named && !/^[\w-]+$/.test(named) ? named : '') || fileCaption(el) || fileHeading(el) || 'CV';
        fields.push('файл: ' + shown);
        continue;
      }
      if (/\.filename$/.test(el.name || '') && /choose file/i.test(el.placeholder || '')) {
        const named = labelOf(el);
        const shown = named && named !== el.name ? named : (fileHeading(el) || 'CV');
        fields.push('файл: ' + shown);
        continue;
      }
      if (kind === 'radio' || kind === 'checkbox') {
        const key = el.name || el.id || optionText(el);
        if (!key || groups[key]) continue;
        groups[key] = true;
        if (isChromeControl(el)) continue;
        if (/политик|privacy|consent|соглас/i.test(optionText(el) + ' ' + (el.name || ''))) continue;
        const mates = el.name
          ? [...scope.querySelectorAll('[name="' + cssEsc(el.name) + '"]')]
          : [el];
        const options = [];
        for (const mate of mates) {
          const t = optionText(mate);
          if (t && !options.some(o => o.toLowerCase() === t.toLowerCase())) options.push(t);
        }
        let q = groupLabel(el);
        if (!q || OPTION_WORD.test(q) || options.some(o => o.toLowerCase() === q.toLowerCase()))
          q = questionAbove(el, options);
        if (!q || OPTION_WORD.test(q) || SECTION_HEAD.test(q) || UI_TOGGLE.test(q)) {
          const own = optionText(el);
          if (kind === 'checkbox' && mates.length === 1 && own && own.length > 8 && !OPTION_WORD.test(own) && !UI_TOGGLE.test(own))
            q = own;
          else continue;
        }
        const shown = (kind === 'checkbox' && options.length <= 1) ? [] : options.slice(0, 8);
        questions.push({ label: q, type: kind, required: mates.some(x => x.required), options: shown });
        continue;
      }

      let label = polishLabel(ariaLabel(el) || labelOf(el) || hostLabel(el) || clean(el.placeholder || '') || clean(el.name || ''));
      label = clean(label.replace(/\s*\(optional\)\s*/i, '').replace(/^\*\s*/, ''));
      if (isChromeControl(el) || UI_TOGGLE.test(label)) continue;
      if (!label) continue;
      // подпись не нашлась, и вместо неё — служебное имя поля вроде flag_msg: это не вопрос
      if (label === clean(el.name || '') && (/[_-]/.test(label) || /\./.test(label) || (/[a-z]/.test(label) && /[A-Z]/.test(label)))) continue;
      if (COVER.test(label) || (!labelOf(el) && /^(message|cover_letter|coverletter)$/i.test(el.name || ''))) {
        fields.push(COVER.test(label) ? label : 'Message');
        continue;
      }
      if (PERSONAL.test(label) || PERSONAL.test(el.name || '')) { fields.push(label); continue; }
      const options = kind === 'select'
        ? [...el.options].map(o => textOf(o)).filter(Boolean).slice(0, 8) : [];
      questions.push({ label: label, type: kind, required: !!el.required || /\*/.test(labelOf(el)), options: options });
    }
    return { questions: questions.slice(0, 40), fields: fields.slice(0, 20) };
  };

  /* ---------- 5. Workable: анкета через их же публичное API ----------
     Страница описания сама запрашивает /api/v1/jobs/<код>/form — там полная анкета
     с типами и обязательностью. Так вопросы снимаются уже с Overview, одним кликом,
     без захода на вкладку Application. */
  const WF_PERSONAL = /^(firstname|lastname|email|headline|phone|address|avatar|experience|education|title|company|industry|summary|start_date|end_date|current|resume|school|field_of_study|degree)$/;

  const TT_PERSONAL = /^(first name|last name|email|phone|resume|cv|cover letter|location|linkedin|address)\b/i;

  const teamtailorApplyUrl = () => {
    const overlay = document.querySelector('[data-careersite--jobs--form-overlay-job-application-url-value]');
    if (overlay) return overlay.getAttribute('data-careersite--jobs--form-overlay-job-application-url-value');
    const frame = document.querySelector('turbo-frame#application_form[src]');
    if (frame && frame.getAttribute('src')) return frame.getAttribute('src');
    const m = location.pathname.match(/\/jobs\/\d+[^/]*/);
    return m ? (location.origin + m[0].replace(/\/applications\/new\/?$/, '') + '/applications/new') : '';
  };

  const parseTeamtailorFormRoot = root => {
    const doc = root.querySelector ? root : new DOMParser().parseFromString(String(root), 'text/html');
    const form = (doc.querySelector && doc.querySelector('#job-application-form, form[action*="/applications"]')) || doc;
    const questions = [], fields = [];
    for (const block of form.querySelectorAll('.question[data-question-uuid], .question')) {
      const required = block.getAttribute('data-question-mandatory') === 'true';
      const multi = block.getAttribute('data-question-multiple-choice') === 'true';
      const labelEl = block.querySelector('label[for]') || block.querySelector('label.font-medium, label');
      const label = labelEl ? polishLabel(textOf(labelEl)) : '';
      if (!label || label.length < 8 || form_chrome_label(label)) continue;
      if (multi) {
        const mates = [...block.querySelectorAll('input[type="radio"], input[type="checkbox"]')];
        const options = [];
        for (const mate of mates) {
          const t = polishLabel(optionText(mate));
          if (t && !options.some(o => o.toLowerCase() === t.toLowerCase())) options.push(t);
        }
        if (options.length) questions.push({ label, type: 'radio', required, options: options.slice(0, 8) });
        continue;
      }
      const input = block.querySelector('input:not([type=hidden]), textarea, select');
      if (!input) continue;
      const kind = input.tagName === 'SELECT' ? 'select' : (input.type || 'text').toLowerCase();
      if (kind === 'file' || TT_PERSONAL.test(label) || PERSONAL.test(label)) {
        fields.push(kind === 'file' ? ('файл: ' + (label || 'CV')) : label);
        continue;
      }
      const options = kind === 'select'
        ? [...input.options].map(o => textOf(o)).filter(Boolean).slice(0, 8) : [];
      questions.push({ label, type: kind, required: required || !!input.required, options });
    }
    return { questions: questions.slice(0, 40), fields: [...new Set(fields)].slice(0, 20) };
  };

  const form_chrome_label = label => UI_TOGGLE.test(label) || OPTION_WORD.test(label);

  const fromTeamtailorForm = async () => {
    if (!isTeamtailorSite()) return null;
    const inline = document.querySelector('turbo-frame#application_form #job-application-form, #job-application-form');
    if (inline && inline.querySelectorAll('.question').length) {
      const parsed = parseTeamtailorFormRoot(inline.closest('turbo-frame') || inline.closest('form') || document);
      if (parsed.questions.length) return parsed;
    }
    const applyUrl = teamtailorApplyUrl();
    if (!applyUrl) return null;
    try {
      const r = await fetch(applyUrl, { credentials: 'same-origin' });
      if (!r.ok) return null;
      const parsed = parseTeamtailorFormRoot(await r.text());
      return parsed.questions.length ? parsed : null;
    } catch (e) { return null; }
  };

  const fromWorkableForm = async () => {
    const m = location.hostname === 'apply.workable.com' && location.pathname.match(/^\/[^/]+\/j\/([A-Z0-9]+)/i);
    if (!m) return null;
    try {
      const r = await fetch('/api/v1/jobs/' + m[1] + '/form', { credentials: 'same-origin' });
      if (!r.ok) return null;
      const data = await r.json();
      const questions = [], fields = [];
      const walk = node => {
        if (!node || typeof node !== 'object') return;
        if (Array.isArray(node)) { node.forEach(walk); return; }
        if (node.id && node.label && node.type && node.type !== 'group') {
          if (WF_PERSONAL.test(node.id)) fields.push(clean(node.label));
          else {
            const yesno = node.type === 'boolean';
            const options = yesno ? ['YES', 'NO']
              : (node.choices || []).map(c => clean(c.body || c.label || c.name || '')).filter(Boolean).slice(0, 8);
            questions.push({ label: clean(node.label), type: yesno ? 'radio' : node.type,
                             required: !!node.required, options: options });
          }
        }
        for (const k of Object.keys(node)) if (node[k] && typeof node[k] === 'object') walk(node[k]);
      };
      walk(data);
      return { questions: questions.slice(0, 40), fields: [...new Set(fields)].slice(0, 20) };
    } catch (e) { return null; }
  };

  /* ---------- признаки вакансии — те же, что у значка на иконке (detect.js) ---------- */
  const JOB_URL = new RegExp([
    'greenhouse\\.io/.+/jobs/', 'lever\\.co/[^/]+/[0-9a-f-]{8,}', 'ashbyhq\\.com/[^/]+/[0-9a-f-]{8,}',
    'workable\\.com/[^/]+/j/', 'smartrecruiters\\.com/[^/]+/\\d', 'recruitee\\.com/o/', 'teamtailor\\.com/jobs/',
    'jobs\\.personio\\.', 'join\\.com/companies/.+/\\d', 'linkedin\\.com/jobs/(view|search|collections)',
    'indeed\\.[a-z.]+/(viewjob|jobs|rc/clk)', 'glassdoor\\.[a-z.]+/(job-listing|Job)', 'djinni\\.co/jobs/\\d',
    'justjoin\\.it/(job-offer|offers)/', 'nofluffjobs\\.com/.*job/', 'welcometothejungle\\.com/.+/jobs/',
    'wellfound\\.com/jobs', 'pracuj\\.pl/praca/.+,oferta,', 'weworkremotely\\.com/remote-jobs/',
    'simployer\\.com/.+/view-job', 'recruitment\\.simployer\\.com',
    '/vacancies/[a-z0-9_-]{8,}',
    '/view-job(?:/|$|\\?)',
    '/jobs/\\d{6,}(/|$)'
  ].join('|'), 'i');
  const HEADS = ['responsibilities', 'requirements', 'qualifications', 'what you will do', "what you'll do",
    'what will you do', 'what are we doing', 'about the role', 'about your role', 'in this role, you will',
    "it's all about you", 'it’s all about you', 'would be a plus', 'job description', 'nice to have',
    'обязанности', 'требования', 'будет плюсом', "who we're looking for", 'who we’re looking for',
    'why this role matters', "what you'll actually do", 'what you’ll actually do', 'what your journey looks like',
    'looking for', 'чем предстоит', 'что предстоит', 'что мы ждем', 'что мы ждём', 'мы ожидаем', 'наши ожидания',
    'ключевые задачи', 'твои задачи', 'ваши задачи', 'чем будете заниматься',
    "обов'язки", 'вимоги', 'кого шукаємо', 'буде плюсом', 'wymagania', 'obowiązki'];

  /* Вкладки вроде United Tech держат в DOM только открытую секцию.
     Остальные лежат в исходнике страницы как contentHtml. Берём их, чтобы
     требования не пропадали, пока открыта вкладка «что будешь делать». */
  const buriedSections = () => {
    const html = document.documentElement ? document.documentElement.innerHTML : '';
    if (!html || html.indexOf('contentHtml') < 0) return '';
    const slug = (location.pathname.split('/').filter(Boolean).pop() || '').replace(/^apply-/, '');
    if (slug.length < 8) return '';
    let at = -1;
    let from = 0;
    while (from < html.length) {
      const i = html.indexOf(slug, from);
      if (i < 0) break;
      if (html.slice(i, i + slug.length + 40).indexOf('title') !== -1) { at = i; break; }
      from = i + slug.length;
    }
    if (at < 0) return '';
    const token = '\\"slug\\":\\"';
    const next = html.indexOf(token, at + slug.length + 8);
    const windowText = html.slice(at, next > at ? next : at + 12000);
    const decode = s => s
      .replace(/\\n/g, '\n').replace(/\\u003c/gi, '<').replace(/\\u003e/gi, '>')
      .replace(/\\u0026amp;/gi, '&').replace(/\\u0026/gi, '&').replace(/\\"/g, '"')
      .replace(/<[^>]+>/g, '\n').replace(/[ \t]+\n/g, '\n').replace(/\n{2,}/g, '\n')
      .replace(/\\+/g, '').trim();
    const parts = [];
    const re = /heading\\":\\"([^\\]{3,80})\\",\\"contentHtml\\":\\"/g;
    let m;
    while ((m = re.exec(windowText))) {
      let raw = '';
      let end = re.lastIndex;
      for (let j = re.lastIndex; j < windowText.length - 2; j++) {
        if (windowText[j] === '\\' && windowText[j + 1] === '"' && /[,}\]]/.test(windowText[j + 2] || '')) {
          end = j + 3;
          break;
        }
        raw += windowText[j];
        end = j + 1;
      }
      re.lastIndex = end;
      const text = decode(raw);
      if (!text || /^\$[0-9a-z]+$/i.test(text)) continue;
      parts.push(m[1] + '\n' + text);
    }
    return parts.join('\n\n');
  };

  /* Simployer / Omnium: Next.js кладёт JobPosting в __NEXT_DATA__, без h1 и без JSON-LD. */
  const fromSimployerNext = () => {
    if (!/simployer\.com$/i.test(location.hostname) && !/\/view-job\b/i.test(location.pathname)) return null;
    const node = document.getElementById('__NEXT_DATA__');
    if (!node || !node.textContent) return null;
    let data;
    try { data = JSON.parse(node.textContent); } catch (e) { return null; }
    const job = (((data || {}).props || {}).pageProps || {}).advert_job
      || (((data || {}).props || {}).pageProps || {}).job_details
      || null;
    const details = (job && (job.job_details || job)) || null;
    if (!details || typeof details !== 'object') return null;
    const title = clean(details.title || '');
    const org = details.hiringOrganization || {};
    const slugCompany = clean((((data || {}).query || {}).client_slug || '').replace(/[-_]+/g, ' '));
    const ogCompany = clean((document.querySelector('meta[property="og:description"]') || {}).content || '');
    const company = clean(details.company_name || org.name || '')
      || (/^[A-Za-z0-9 .&+-]{2,40}$/.test(ogCompany) ? ogCompany : '')
      || (slugCompany ? slugCompany.replace(/\b\w/g, c => c.toUpperCase()) : '');
    const locationName = clean(details.city_country || details.city || locName(details.jobLocation) || '');
    const body = htmlToText(details.description || '');
    if (!title && body.length < 300) return null;
    return {
      role: title,
      company: company,
      location: locationName,
      text: body,
      method: 'Simployer __NEXT_DATA__'
    };
  };

  /* ---------- склейка ---------- */
  let site = fromSite() || fromSimployerNext();
  const ld = fromJsonLd();
  if (site && ld && ld.text.length > site.text.length * 1.3) {
    site = Object.assign({}, site, { text: ld.text, method: site.method + ' + JSON-LD' });
  }
  const dense = (!site && !ld) ? fromDensity() : null;
  const base = site || ld || dense || {
    role: '', company: '', location: '',
    text: clean(document.body ? document.body.innerText : ''),
    method: 'весь текст страницы'
  };

  const metaOf = n => {
    const el = document.querySelector('meta[property="' + n + '"], meta[name="' + n + '"]');
    return el ? clean(el.getAttribute('content')) : '';
  };

  const titleGuess = () => {
    const t = clean(document.title);
    return t.split(/\s+[|–—]\s+|\s+-\s+/)[0];
  };

  const companyGuess = () => {
    const title = clean(document.title);
    const fromTitle = title.match(/\s+(?:at|@|в)\s+([^|\-–—]{2,40})/i);
    // «Senior QA Engineer | DCG | LinkedIn» -> DCG: середина заголовка обычно компания
    let parts = title.split(/\s*\|\s*/).map(clean).filter(Boolean);
    // Workable: «QA Lead (hybrid, full time) - CoolGames - Application» — разделитель тире
    if (parts.length < 3) parts = title.split(/\s+[-–—]\s+/).map(clean).filter(Boolean);
    const middle = parts.length >= 3 && parts[1].length <= 40 ? parts[1] : '';
    return (ld && ld.company) || (fromTitle && clean(fromTitle[1])) || middle
      || metaOf('og:site_name') || location.hostname.replace(/^www\./, '').split('.')[0];
  };

  // JSON-LD title — каноническое название; у заголовка страницы бывают приписки
  // на второй строке (на Djinni получалось «QA Engineer\Hybrid»).
  // Баннер браузера («Internet Explorer 11 is no longer supported») не должность.
  const firstLine = s => clean(String(s || '').split('\n')[0]);
  const junkRole = s => /internet explorer|no longer supported|enable javascript|cookie preferences/i.test(s || '');
  const pickRole = (...cands) => {
    for (const cand of cands) {
      const line = firstLine(cand);
      if (line && !junkRole(line)) return line;
    }
    return '';
  };
  const role = pickRole(ld && ld.role, base.role, metaOf('og:title'), txt('h1'), titleGuess());
  const AGGREGATORS = /^(notion|linkedin|greenhouse|lever|workable|ashby|ashbyhq|djinni|dou|indeed|glassdoor|wellfound|otta|recruitee|comeet|smartrecruiters|bamboohr|teamtailor|reed|xing|hitmarker|remotive|arbeitnow|justjoin|just join it|nofluffjobs|no fluff jobs|cyprus work|jobs ch|meteojob|jobware|pracuj|stepstone|totaljobs|cwjobs|himalayas|we work remotely|working nomads|jobindex|duunitori|profesia|ejobs|ingame|ingamejob|screenloop|welcome to the jungle|app|jobs)$/i;
  const isAggregator = name => {
    const key = clean(name).toLowerCase().replace(/[._]+/g, ' ').replace(/\s+/g, ' ').trim();
    if (!key) return false;
    if (AGGREGATORS.test(key)) return true;
    const bare = key.replace(/\b(job|jobs|careers|board)\b/g, ' ').replace(/\s+/g, ' ').trim();
    return AGGREGATORS.test(bare);
  };
  const notEmployer = name => {
    const key = clean(name).toLowerCase();
    if (!key || isAggregator(key)) return true;
    return /^(this|that|we|the|our|it|remote|hybrid|onsite|europe|remote europe)$/.test(key);
  };
  const employerFromText = text => {
    const about = String(text || '').match(/(?:^|\n)\s*(?:about|life at)\s+([A-Z][\w.&+-]{1,40})\s*(?:\n|$)/);
    if (about && !notEmployer(about[1])) return about[1];
    const isA = String(text || '').match(/(?:^|\n)\s*([A-Z][A-Za-z0-9.&+-]{1,40})(?:\s*\([^)\n]{1,40}\))?\s+is an?\b/);
    if (isA && !notEmployer(isA[1])) return isA[1];
    const firm = String(text || '').match(/(?:^|\n)\s*([A-Z][\w.&+-]{1,40})\s+[·•]\s+\S/);
    if (firm && !notEmployer(firm[1])) return firm[1];
    const dash = String(text || '').match(/(?:^|\n)\s*([A-Z][A-Za-z0-9.&+-]{1,40})\s+[—–-]\s+\S/);
    return dash && !notEmployer(dash[1]) ? dash[1] : '';
  };
  const employerFromTitle = title => {
    const raw = clean(title);
    let parts = raw.split(/\s*\|\s*/).map(clean).filter(Boolean);
    if (parts.length < 2) parts = raw.split(/\s+[-–—]\s+/).map(clean).filter(Boolean);
    const names = parts.filter(part => part.length <= 40 && !notEmployer(part)
      && !/\b(engineer|tester|developer|designer|manager|analyst|qa)\b/i.test(part));
    return names.length ? names[names.length - 1] : '';
  };
  const logoName = () => {
    const img = document.querySelector('header img[alt], a img[alt], img[alt]');
    const alt = img ? clean(img.getAttribute('alt')).replace(/\s+logo$/i, '') : '';
    return alt && alt.length <= 40 && !notEmployer(alt) ? alt : '';
  };
  let company = base.company || companyGuess();
  if (!company || notEmployer(company)) {
    const linkName = [...document.querySelectorAll('a[href*="/company/"]')]
      .map(el => clean(el.innerText))
      .find(name => name && name.length <= 40 && !notEmployer(name) && !/^https?:/i.test(name) && !/view all/i.test(name));
    const fromTitle = employerFromTitle(document.title) || employerFromTitle(metaOf('og:title'));
    const fromPage = employerFromText(base.text || (document.body && document.body.innerText) || '');
    company = fromTitle || fromPage || logoName() || linkName || company;
  }
  const place = base.location || (ld && ld.location) || '';

  // заголовок в начале текста: по нему же инструмент угадывает должность
  const head = [role, [company, place].filter(Boolean).join(' · '), location.href]
    .filter(Boolean).join('\n');
  let buried = '';
  try { buried = buriedSections(); } catch (e) { buried = ''; }
  const pageJob = () => {
    const h1 = txt('h1').toLowerCase();
    const og = metaOf('og:title').toLowerCase();
    if (!/\b(qa|quality|tester|testing|engineer|sdet)\b/.test(h1)
      && !/\b(qa|quality|tester|testing|engineer|sdet)\b/.test(og)) return false;
    return [...document.querySelectorAll('a, button')].some(el => /\bapply\b/i.test(el.innerText || ''));
  };

  const mergeFormSnapshot = (api, source) => {
    if (!api) return;
    const seen = new Set(form.questions.map(q => q.label.toLowerCase()));
    for (const q of api.questions) if (!seen.has(q.label.toLowerCase())) form.questions.push(q);
    for (const f of api.fields) if (!form.fields.includes(f)) form.fields.push(f);
    form.source = source;
  };

  const form = fromFormFields();
  const formQuestionsOnPage = form.questions.length;
  mergeFormSnapshot(await fromWorkableForm(), 'Workable API');
  mergeFormSnapshot(await fromTeamtailorForm(), 'Teamtailor apply');
  // Djinni: Message + файл CV. После отсечения чекбоксов полей меньше трёх,
  // но это и есть форма отклика — иначе кнопка автозаполнения не появляется.
  const applyForm = document.querySelector('#apply_form, form.js-inbox-reply-form');
  const hasApply = !!(applyForm && applyForm.querySelector('textarea, input[type="file"]'));
  const scoped = formScope();
  const applyShape = scoped && scoped !== document.body
    && scoped.querySelector('input[type="email"]')
    && (scoped.querySelector('input[type="file"]') || scoped.querySelector('textarea'));
  // DOU и похожие доски: только Cover letter и файл резюме. Двух полей мало для
  // порога «три», но это форма отклика, и без неё кнопки Auto apply нет.
  const letterField = form.fields.some(f => /cover letter|супровід|сопровод|^message$/i.test(f));
  const cvFile = form.fields.some(f => /файл:/i.test(f) && /resume|\bcv\b|резюме|curriculum|attach/i.test(f));
  const applyPath = /\/apply\/?$|#apply\b|\/reply\/?$|\/oneclick-ui\/.+\/publication\//i.test(location.pathname + location.hash);
  const bareApply = applyPath && !!document.querySelector('textarea') && !!document.querySelector('input[type="file"]');
  const oneClickFields = deepControls(document).filter(el => !['hidden', 'submit', 'button'].includes((el.type || '').toLowerCase()));
  const oneClickApply = /\/oneclick-ui\/.+\/publication\//i.test(location.pathname)
    && oneClickFields.some(el => (el.type || '').toLowerCase() === 'email' || /e-?mail/i.test(hostLabel(el)))
    && oneClickFields.length >= 3;
  const easy = easyApplyDialog();
  const easyNeedsFill = !!(easy && (easy.querySelector('input:not([type="hidden"]), select, textarea')
    || [...easy.querySelectorAll('button')].some(btn => /upload resume|upload cover letter|загрузить резюме|сопроводительн|супровідн/i.test(btn.innerText || ''))));
  // Traffit и похожие ATS: длинная анкета на /public/form с CV и телефоном.
  const traffitForm = /traffit\.com\/public\/form/i.test(location.href)
    && !!document.querySelector('input[type="file"], input[type="email"]')
    && document.querySelectorAll('input:not([type="hidden"]), textarea, select').length >= 4;
  const hasForm = form.questions.length + form.fields.length >= 3 || hasApply || applyShape || (letterField && cvFile) || bareApply || oneClickApply || easyNeedsFill || traffitForm;

  return {
    questions: form.questions,
    fields: form.fields,
    part: hasForm ? 'application' : 'overview',
    hasForm: hasForm,
    formSource: form.source || (form.questions.length ? 'страница' : ''),
    ok: trimTail(base.text).length >= 200 || form.questions.length > 0 || hasForm,
    // вакансия ли это вообще: без этого страница банка с длинным текстом считалась вакансией
    isJob: !!(ld || site || formQuestionsOnPage || JOB_URL.test(location.hostname + location.pathname) ||
              pageJob() ||
              (/(^|\.)notion\.(site|so)$/i.test(location.hostname)
                && /\b(qa|quality|tester|engineer|manager|lead|developer)\b/i.test(role || txt('h1') || '')
                && /application form|job description|looking for|what will you do/i.test(trimTail(base.text) + '\n' + buried)) ||
              HEADS.filter(w => (trimTail(base.text) + '\n' + buried).toLowerCase().includes(w)).length >= 2),
    url: location.href,
    canon: (document.querySelector('link[rel="canonical"]') || {}).href || '',
    site: location.hostname.replace(/^www\./, ''),
    role: role,
    company: company,
    location: place,
    method: base.method,
    text: clean(head + '\n\n' + trimTail(base.text) + (buried ? '\n\n' + buried : '')),
    chars: trimTail(base.text).length
  };
})();
