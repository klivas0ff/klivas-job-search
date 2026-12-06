/* Автозаполнение анкеты отклика. Функция целиком передаётся в страницу через
   chrome.scripting.executeScript({ func: FILL_FORM, args: [data], world: 'MAIN' }).
   В MAIN — потому что формы на React (Workable и др.) не видят значение, выставленное
   обычным присваиванием: нужен нативный setter и событие input.
   Уже заполненное руками не трогаем. Кнопку отправки не нажимаем никогда. */
function FILL_FORM(data) {
  const report = { filled: [], skipped: [], missing: [], file: '' };
  const L = ({
    en: { filled: 'already filled', nofield: 'field not found', noopt: 'answer option not found', notext: 'not a text field',
          nofile: 'CV — no file field found', hasfile: 'CV — a file is already attached',
          noletter: 'Cover letter — no file field found',
          pdf: 'Djinni accepts PDF only — attached file is not a PDF' },
    uk: { filled: 'вже заповнено', nofield: 'поле не знайдено', noopt: 'не знайшов варіант відповіді', notext: 'не текстове поле',
          nofile: 'CV — поле для файлу не знайдено', hasfile: 'CV — файл уже додано',
          noletter: 'Cover letter — поле для файлу не знайдено',
          pdf: 'Djinni приймає лише PDF — прикріплений файл не PDF' },
    ru: { filled: 'уже заполнено', nofield: 'поле не найдено', noopt: 'не нашёл вариант ответа', notext: 'не текстовое поле',
          nofile: 'CV — поле для файла не найдено', hasfile: 'CV — файл уже приложен',
          noletter: 'Cover letter — поле для файла не найдено',
          pdf: 'Djinni принимает только PDF — приложенный файл не PDF' }
  })[data.ui] || null;
  const say = k => (L || { filled: 'уже заполнено', nofield: 'поле не найдено', noopt: 'не нашёл вариант ответа',
    notext: 'не текстовое поле', nofile: 'CV — поле для файла не найдено', hasfile: 'CV — файл уже приложен',
    noletter: 'Cover letter — поле для файла не найдено',
    pdf: 'Djinni принимает только PDF — приложенный файл не PDF' })[k];
  const clean = s => String(s || '').replace(/\s+/g, ' ').trim();
  const polishLabel = s => clean(s).replace(/\s*\*+\s*/g, ' ').replace(/\s*required\s*$/i, '').trim();
  const norm = s => clean(s).toLowerCase().replace(/[*?:()]/g, '').replace(/\s*\(optional\)\s*/g, ' ').trim();
  const JUNK_FORM = /(flag|report|complain|abuse|subscribe|newsletter|search|login|sign-?in|feedback)/i;
  const formMark = f => [f.id, typeof f.className === 'string' ? f.className : '', f.getAttribute('action'), f.getAttribute('name')].join(' ');
  const formShown = f => { const box = f.getBoundingClientRect(); return box.width > 80 && box.height > 80; };
  const formScore = f => {
    const n = f.querySelectorAll('input:not([type=hidden]), textarea, select').length;
    let s = Math.min(n, 12);
    if (formShown(f)) s += 40;
    if (f.querySelector('input[type="file"]')) s += 15;
    if (f.closest('.job__form, #jobForm, .job__form-wrapper, .jobs__form-wrap')) s += 25;
    if (f.querySelector('input[type="email"]')) s += 8;
    return s;
  };
  const dialogShown = el => {
    if (el.tagName === 'DIALOG' && !el.open) return false;
    const box = el.getBoundingClientRect();
    return box.width > 80 && box.height > 80;
  };
  const applyDialog = () => [...document.querySelectorAll('dialog, [role="dialog"], .artdeco-modal, .jobs-easy-apply-modal')].find(el => {
    if (!dialogShown(el)) return false;
    const text = el.innerText || '';
    const resumeAndLetter = /upload resume|загрузить резюме|прикрепить резюме/i.test(text)
      && /cover letter|сопроводительн|супровідн/i.test(text);
    const stepped = /\d+\s*\/\s*\d+\s*pages/i.test(text) && /apply to|easy apply/i.test(text);
    return resumeAndLetter || stepped;
  });
  const forms = [...document.forms].filter(f => !JUNK_FORM.test(formMark(f))).sort((a, b) => formScore(b) - formScore(a));
  const applyForm = document.querySelector('#apply_form, form.js-inbox-reply-form');
  const ttFrame = document.querySelector('turbo-frame#application_form');
  const ttForm = ttFrame && ttFrame.querySelector('#job-application-form, form[action*="/applications"]');
  const scope = applyDialog() || ttForm || document.querySelector('#job-application-form')
    || applyForm || (forms.length && formScore(forms[0]) >= 8 ? forms[0] : document.body);
  const visible = el => !!(el.offsetParent || el.getClientRects().length);
  const trap = el => {
    const blob = ((el.name || '') + ' ' + (typeof el.className === 'string' ? el.className : '')).toLowerCase();
    if (/hp_field|honeypot|honey-?pot|gotcha/.test(blob)) return true;
    const rect = el.getBoundingClientRect();
    return rect.width > 0 && rect.right < -200;
  };
  const OPTION_WORD = /^(yes|no|да|нет|так|ні|nie|tak|true|false|on|off)$/i;
  const choiceLabel = el => {
    if (el.id) {
      const l = document.querySelector('label[for="' + CSS.escape(el.id) + '"]');
      if (l) return clean(l.innerText || l.textContent || '');
    }
    const wrap = el.closest('label');
    return wrap ? clean(wrap.innerText || wrap.textContent || '') : '';
  };
  const textOf = node => clean((node && (node.innerText || node.textContent)) || '');
  const questionOf = el => {
    if (el.type !== 'radio' && el.type !== 'checkbox') return labelOf(el);
    const group = el.closest('[role="radiogroup"], [role="group"], fieldset');
    if (group) {
      const g = byIds(group.getAttribute('aria-labelledby')) || clean(group.getAttribute('aria-label'));
      if (g && !OPTION_WORD.test(g)) return g;
      const legend = group.querySelector('legend');
      if (legend) { const t = textOf(legend); if (t && !OPTION_WORD.test(t)) return t; }
    }
    let node = el;
    for (let depth = 0; depth < 6 && node && node !== scope && node !== document.body; depth++) {
      for (let sib = node.previousElementSibling; sib; sib = sib.previousElementSibling) {
        if (sib.querySelector('input, textarea, select, button')) continue;
        const t = textOf(sib);
        if (t.length >= 12 && t.length <= 400 && !OPTION_WORD.test(t) &&
            !/^(questions from the recruiter|message & contact details|job application|salary expectations)$/i.test(t)) return t;
      }
      node = node.parentElement;
    }
    return choiceLabel(el) || labelOf(el);
  };

  const byIds = ids => (ids || '').split(/\s+/).filter(Boolean)
    .map(id => { const n = document.getElementById(id); return n ? clean(n.innerText) : ''; }).filter(Boolean).join(' ');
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
  const labelOf = el => {
    const group = el.closest('[role="radiogroup"], [role="group"], fieldset');
    if (group && (el.type === 'radio' || el.type === 'checkbox')) {
      const g = byIds(group.getAttribute('aria-labelledby')) || clean(group.getAttribute('aria-label'));
      if (g) return polishLabel(g);
    }
    const own = byIds(el.getAttribute('aria-labelledby')) || clean(el.getAttribute('aria-label'));
    if (own) return polishLabel(own);
    if (el.id) {
      const l = document.querySelector('label[for="' + CSS.escape(el.id) + '"]');
      if (l) return polishLabel(l.innerText);
    }
    const wrap = el.closest('label');
    if (wrap) return polishLabel(wrap.innerText);
    const near = nearbyLabel(el);
    const root = el.getRootNode && el.getRootNode();
    const host = root && root.host;
    const hostText = host ? clean(host.getAttribute('label') || host.getAttribute('aria-label') || '') : '';
    return near ? polishLabel(near) : polishLabel(hostText || el.placeholder || el.name || '');
  };

  const mark = el => { try { el.style.outline = '2px solid #57c98a'; el.style.outlineOffset = '1px'; } catch (e) { /* ok */ } };
  const setValue = (el, value) => {
    const proto = el.tagName === 'TEXTAREA' ? HTMLTextAreaElement.prototype
      : el.tagName === 'SELECT' ? HTMLSelectElement.prototype
      : HTMLInputElement.prototype;
    Object.getOwnPropertyDescriptor(proto, 'value').set.call(el, value);
    el.dispatchEvent(new Event('input', { bubbles: true }));
    el.dispatchEvent(new Event('change', { bubbles: true }));
    el.dispatchEvent(new FocusEvent('blur', { bubbles: true }));
    mark(el);
  };

  /* 1. личные поля */
  const RULES = [
    ['full_name', ['name', 'fullname', 'full_name', 'full-name', 'fio'], /^(full ?name|your name|name|first and last name|имя и фамили|фио|повне ім)\b/i],
    ['first_name', ['firstname', 'first_name', 'fname', 'given-name'], /^(first( name)?|given name|имя)\b[\s*]*$/i],
    ['last_name', ['lastname', 'last_name', 'lname', 'family-name'], /^(last( name)?|surname|family name|фамилия|прізвище)\b[\s*]*$/i],
    ['email', ['email'], /e-?mail|електронн\w*\s+пошт|\bпошта\b/i],
    ['phone', ['phone', 'tel', 'phone_numbers', 'phonenumber'], /phone|номер телефон|телефон/i],
    ['telegram', ['tg', 'telegram'], /\b(telegram|телеграм)\b/i],
    ['headline', ['headline'], /^headline/i],
    ['address', ['address', 'street-address'], /^(address|street)/i],
    ['city', ['city', 'address-level2'], /city|town|город|місто|place of residence.*city/i],
    ['country', ['country', 'country-name'], /country|страна|країна|place of residence.*country/i],
    ['location', ['location'], /^(location|локация)\b[\s*]*$/i],
    ['available_from', ['available-from', 'available_from'], /available from|availability|start date/i],
    ['linkedin', ['linkedin', 'works'], /linkedin|ссылк|портфолио|github|behance/i],
    ['website', ['website', 'url'], /^(website|personal site|сайт)\b/i],
    ['summary', ['about', 'summary'], /расскажи|о себе|about you|about yourself|сопроводител|^summary$/i],
    ['salary_from', ['salary_from', 'rate_from', 'expected_rate_from'], /expected rate from|salary from|from \(/i],
    ['salary_to', ['salary_to', 'rate_to', 'expected_rate_to'], /expected rate to|salary to|to \(/i],
    ['salary_amount', ['salary', 'salaryexpectation', 'expected_salary', 'salary_expectation'], /salary|compensation|зарплат|wynagrodzen|expected rate(?! from| to)/i]
  ];
  const money = (label, el) => {
    const fields = data.fields || {};
    const raw = String(fields.salary_amount || '').replace(/[^\d.]/g, '');
    if (!raw) return '';
    let value = parseFloat(raw);
    const period = fields.salary_period || 'year';
    const blob = label + ' ' + (el.placeholder || '');
    if (/annual|yearly|per year|annum|в год/i.test(blob) && period === 'month') value *= 12;
    if (/monthly|per month|в месяц/i.test(blob) && period === 'year') value /= 12;
    const digits = String(Math.round(value));
    if (el.getAttribute('inputmode') === 'numeric') return digits;
    return /,\d{3}/.test(el.placeholder || '') ? digits.replace(/\B(?=(\d{3})+(?!\d))/g, ',') : digits;
  };
  const fieldKeys = el => {
    const raw = ((el.name || '') + ' ' + (el.id || '')).toLowerCase();
    const bracket = [...raw.matchAll(/\[([a-z0-9_]+)\]/g)].map(item => item[1]);
    return bracket.length ? bracket : raw.split(/[^a-z0-9_]+/).filter(Boolean);
  };
  const countryTrigger = tel => {
    let node = tel;
    for (let depth = 0; depth < 6 && node && node !== document.body; depth++) {
      for (let sib = node.previousElementSibling; sib; sib = sib.previousElementSibling) {
        if (sib.matches && sib.matches('button[aria-haspopup]')) return sib;
        const nested = sib.querySelector && sib.querySelector('button[aria-haspopup]');
        if (nested) return nested;
      }
      node = node.parentElement;
    }
    return null;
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
  const used = new Set();
  for (const el of deepControls(scope)) {
    const type = (el.type || 'text').toLowerCase();
    if (trap(el)) continue;
    if (['hidden', 'file', 'radio', 'checkbox', 'submit', 'button'].includes(type) || !visible(el)) continue;
    if (el.getAttribute('aria-hidden') === 'true' || el.closest('.phone-dropdown, .v-overlay')) continue;
    if (el.id && /-selectized$/i.test(el.id)) continue;
    if (type === 'tel' && (el.closest('.custom-phone-input, .phone-input-wrapper') || countryTrigger(el))) continue;
    const label = labelOf(el), key = (el.name || el.id || '').toLowerCase(), ac = (el.autocomplete || '').toLowerCase();
    // «mobile testing» — это вопрос анкеты, не телефон. Слово mobile в вопросе
    // не должно подставлять номер.
    if (/^(do you|have you|are you|did you|can you|please specify|чи |вкажіть|укажите)\b/i.test(label)
        || /please specify\b/i.test(label)) continue;
    if (applyDialog() && /^location \(city\)/i.test(label)) continue;
    if (applyDialog() && scope.querySelector('input[aria-label="Your title"], input[aria-label="School"]')
        && /^(your title|company|city|description|school|degree|major)/i.test(label)) continue;
    const keys = fieldKeys(el);
    const rule = RULES.find(([, names, re]) => names.some(item => keys.includes(item) || key === item || ac === item) || re.test(label));
    if (!rule) continue;
    let value = (data.fields || {})[rule[0]];
    if (rule[0] === 'salary_amount') value = money(label, el);
    if (rule[0] === 'salary_amount' && applyDialog() && type === 'text' && value && /currency|валют/i.test(label)) {
      const pay = data.fields || {};
      value = [value, pay.salary_currency || 'EUR', pay.salary_type || 'gross', 'per', pay.salary_period || 'year'].join(' ');
    }
    if (rule[0] === 'summary' && data.cover_letter && /расскажи|о себе|сопроводител|about you/i.test(label))
      value = data.cover_letter;
    if (rule[0] === 'linkedin' && /ссылк|портфолио|github|behance/i.test(label))
      value = (data.fields || {}).linkedin || value;
    if (rule[0] === 'phone') {
      const countrySel = [...scope.querySelectorAll('select')].find(sel => /phone country|country code/i.test(labelOf(sel)));
      if (countrySel) {
        const digits = String(value).replace(/\D/g, '');
        const codes = [...countrySel.options].map(opt => {
          const found = opt.text.match(/\(\+(\d+)\)/);
          return found ? found[1] : '';
        }).filter(Boolean).sort((a, b) => b.length - a.length);
        const code = codes.find(item => digits.startsWith(item)) || '';
        const opt = code && [...countrySel.options].find(item => item.text.includes('(+' + code + ')'));
        if (opt && countrySel.value !== opt.value) {
          setValue(countrySel, opt.value);
          report.filled.push(labelOf(countrySel));
        }
        value = code ? digits.slice(code.length) : digits;
      }
    }
    if (!value) continue;
    used.add(el);
    const already = clean(el.value);
    const storedInitials = already && already.length <= 4 && already === already.toUpperCase() && /[A-Z]/.test(already);
    if (already && already !== clean(el.placeholder) && !(storedInitials && clean(value).length > already.length)) {
      report.skipped.push(label + ' — ' + say('filled'));
      continue;
    }
    setValue(el, value);
    report.filled.push(label);
  }

  const CURRENCY = {
    EUR: /euro|\beur\b|€/i, USD: /dollar|\busd\b|\$/i, GBP: /pound|\bgbp\b|£/i,
    PLN: /zloty|złoty|\bpln\b|zł/i, CHF: /\bchf\b/i, NOK: /\bnok\b/i, CAD: /canadian|\bcad\b/i
  };
  const wantedCurrency = CURRENCY[(data.fields || {}).salary_currency || 'EUR'] || CURRENCY.EUR;
  const looksLikeCurrency = options => options.filter(opt => {
    const blob = ((opt.label || opt.text || '') + ' ' + (opt.value || '')).trim();
    return Object.values(CURRENCY).some(re => re.test(blob));
  }).length >= 2;
  for (const sel of scope.querySelectorAll('select')) {
    const options = [...sel.options].map(opt => ({ label: opt.text, value: opt.value, el: opt }));
    if (!looksLikeCurrency(options)) continue;
    const pick = options.find(opt => wantedCurrency.test(opt.label + ' ' + opt.value));
    if (!pick) continue;
    if (sel.value !== pick.value) setValue(sel, pick.value);
    report.filled.push(pick.label);
    used.add(sel);
  }
  for (const input of scope.querySelectorAll('input[role="combobox"]')) {
    if (/phone number country/i.test(input.getAttribute('aria-label') || '')) continue;
    const fiberKey = Object.keys(input).find(key => key.startsWith('__reactFiber'));
    let node = fiberKey && input[fiberKey];
    let props = null;
    for (let depth = 0; depth < 16 && node; depth++) {
      const next = node.memoizedProps || {};
      if (Array.isArray(next.options) && next.options.length > 5 && typeof next.onChange === 'function'
          && next.value && typeof next.value === 'object' && next.value.label) props = next;
      node = node.return;
    }
    if (!props || !looksLikeCurrency(props.options)) continue;
    const current = props.value.label + ' ' + props.value.value;
    if (wantedCurrency.test(current)) { report.filled.push(props.value.label); continue; }
    const pick = props.options.find(opt => wantedCurrency.test((opt.label || '') + ' ' + (opt.value || '')));
    if (!pick) continue;
    props.onChange(pick, { action: 'select-option', option: pick });
    report.filled.push(pick.label);
  }

  const APPLICATION_CONSENT = /(accept and consent|i consent|i agree).{0,120}(personal|information|data)|personal information.{0,60}(job|opportunit)|обработк\w+ персональн|згод[ауи]\w*.{0,50}персональн/i;
  const SKIP_CONSENT = /newsletter|marketing|interview|promotional|remember me|whatsapp|\bsms\b/i;
  for (const box of scope.querySelectorAll('input[type="checkbox"]')) {
    const label = labelOf(box);
    if (!APPLICATION_CONSENT.test(label) || SKIP_CONSENT.test(label)) continue;
    if (!box.checked) {
      const forLabel = box.id && document.querySelector('label[for="' + CSS.escape(box.id) + '"]');
      (box.closest('label') || forLabel || box).click();
    }
    report.filled.push(label);
  }

  let placeLocation = Promise.resolve();
  if (applyDialog()) {
    const byAria = name => scope.querySelector('input[aria-label="' + name + '"], textarea[aria-label="' + name + '"]');
    const choose = (sel, text) => {
      if (!sel || !text) return false;
      const opt = [...sel.options].find(item => item.text.trim() === text);
      if (!opt || sel.value === opt.value) return !!opt;
      setValue(sel, opt.value);
      return true;
    };
    const monthYear = (selects, when) => {
      const found = String(when || '').match(/([A-Za-z]+)\s+(\d{4})/);
      if (!found || selects.length < 2) return;
      choose(selects[0], found[1]);
      choose(selects[1], found[2]);
    };
    const job = (data.experience || [])[0];
    const title = byAria('Your title');
    if (title && job && !clean(title.value)) {
      setValue(title, job.title || '');
      const company = byAria('Company');
      if (company && !clean(company.value)) setValue(company, job.company || '');
      const selects = [...scope.querySelectorAll('select')];
      monthYear(selects.slice(0, 2), job.start);
      if (job.end) monthYear(selects.slice(2, 4), job.end);
      report.filled.push('Work experience');
    }
    const school = byAria('School');
    const edu = (data.education || [])[0];
    if (school && edu && !clean(school.value)) {
      setValue(school, edu.school || '');
      const degreeText = edu.degree || '';
      const comma = degreeText.indexOf(',');
      const degree = byAria('Degree');
      const major = byAria('Major / Field of study');
      if (degree && !clean(degree.value)) setValue(degree, comma > 0 && major ? degreeText.slice(0, comma).trim() : degreeText);
      if (major && comma > 0 && !clean(major.value)) setValue(major, degreeText.slice(comma + 1).trim());
      const years = String(edu.years || '').match(/(\d{4})\s*[-–]\s*(\d{4})/);
      const selects = [...scope.querySelectorAll('select')];
      if (years && selects.length >= 4) {
        choose(selects[1], years[1]);
        choose(selects[3], years[2]);
      }
      report.filled.push('Education');
    }
    const saved = re => (data.answers || []).some(item => re.test(item.question || ''));
    const radioChoice = (re, yes) => {
      if (saved(re)) return;
      const radios = [...scope.querySelectorAll('input[type="radio"]')].filter(el => re.test(el.getAttribute('aria-label') || ''));
      const want = yes ? 'Yes' : 'No';
      const el = radios.find(item => {
        let node = item;
        for (let depth = 0; depth < 5 && node; depth++) {
          if (clean(node.innerText) === want) return true;
          node = node.parentElement;
        }
        return false;
      });
      if (!el || el.checked) return;
      el.click();
      report.filled.push(want);
    };
    radioChoice(/non-compete/i, false);
    radioChoice(/financial interest/i, false);
    radioChoice(/personal or family relationships/i, false);
    const home = clean((data.fields || {}).country || '');
    const jobPlace = home && [...document.querySelectorAll('span, p')].find(el => {
      if (scope.contains(el)) return false;
      const text = clean(el.innerText);
      return text.length > 0 && text.length < 80 && /,/.test(text) && text.toLowerCase().includes(home.toLowerCase());
    });
    if (jobPlace) radioChoice(/reside in the country/i, true);
    const level = clean((data.fields || {}).english_level || '').toLowerCase();
    const english = [...scope.querySelectorAll('select')].find(el => /english language proficiency/i.test(labelOf(el)));
    if (english && !(english.value || '').trim() && level) {
      const want = level.startsWith('b1') ? /intermediate \(b1\)|\bb1\b/i
        : level.startsWith('a') ? /basic|\ba2\b/i
        : /upper-intermediate|\bb2\b/i;
      const opt = [...english.options].find(item => want.test(item.text));
      if (opt) { setValue(english, opt.value); report.filled.push('English'); }
    }
    const gender = [...scope.querySelectorAll('select')].find(el => /\bgender\b/i.test(labelOf(el)));
    if (gender && !(gender.value || '').trim()) {
      const opt = [...gender.options].find(item => /prefer not to say/i.test(item.text));
      if (opt) { setValue(gender, opt.value); report.filled.push('Gender'); }
    }
    const email = [...scope.querySelectorAll('select')].find(el => /e-?mail/i.test(labelOf(el)));
    const wantedEmail = clean((data.fields || {}).email || '').toLowerCase();
    if (email && wantedEmail) {
      const opt = [...email.options].find(item => clean(item.value).toLowerCase() === wantedEmail || clean(item.text).toLowerCase() === wantedEmail);
      if (opt && email.value !== opt.value) { setValue(email, opt.value); report.filled.push(labelOf(email)); }
      else if (!opt && email.value) report.skipped.push((labelOf(email) || 'Email') + ' — ' + email.value);
    }
    for (const box of scope.querySelectorAll('input[type="checkbox"]')) {
      let node = box;
      let question = '';
      for (let depth = 0; depth < 6 && node; depth++) {
        const prev = node.previousElementSibling;
        const text = prev ? clean(prev.innerText) : '';
        if (text.length > 40) { question = text; break; }
        node = node.parentElement;
      }
      if (!/job applications privacy notice/i.test(question) || /sms|whatsapp|communities|future career/i.test(question)) continue;
      if (!box.checked) box.click();
      report.filled.push('Privacy notice');
    }
    const cityInput = [...scope.querySelectorAll('input')].find(el => /enter city or location/i.test(el.placeholder || '') || /^location \(city\)/i.test(labelOf(el)));
    const placeWanted = clean((data.fields || {}).location || '');
    if (cityInput && placeWanted && !clean(cityInput.value)) {
      const city = placeWanted.split(',')[0].trim();
      const countryName = (placeWanted.split(',')[1] || '').trim();
      setValue(cityInput, city);
      placeLocation = new Promise(resolve => {
        setTimeout(() => {
          const opt = [...document.querySelectorAll('[role="option"]')].find(el => {
            const text = clean(el.innerText);
            return text.toLowerCase().startsWith(city.toLowerCase())
              && (!countryName || text.toLowerCase().includes(countryName.toLowerCase()));
          });
          if (opt) {
            for (const type of ['pointerdown', 'mousedown', 'pointerup', 'mouseup', 'click']) {
              opt.dispatchEvent(new MouseEvent(type, { bubbles: true, cancelable: true, view: window }));
            }
            report.filled.push(labelOf(cityInput) || 'Location');
          }
          resolve();
        }, 700);
      });
    }
  }

  /* сообщение на Djinni — это cover letter, не вопрос анкеты */
  if (data.cover_letter) {
    const msg = [...scope.querySelectorAll('textarea')].find(el => {
      const key = ((el.name || '') + ' ' + (el.id || '')).toLowerCase();
      const lab = labelOf(el);
      const blob = lab + ' ' + key + ' ' + (el.placeholder || '');
      return /\bmessage\b/.test(key) || /reply_descr/.test(key) || /cover letter|cover_letter|additional information|^additionally\b|додатково|сопроводительн|супровідн/i.test(blob);
    });
    if (msg) {
      const rich = msg.closest('.rich-text-component, .fr-box');
      const editor = rich && rich.querySelector('[contenteditable="true"]');
      const shown = editor ? clean(editor.innerText) : clean(msg.value);
      used.add(msg);
      if (shown) report.skipped.push((labelOf(msg) || 'Message') + ' — ' + say('filled'));
      else if (editor) {
        const html = data.cover_letter.split(/\n{2,}/).map(part => {
          const line = part.replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/\n/g, '<br>');
          return '<p>' + line + '</p>';
        }).join('');
        editor.innerHTML = html;
        editor.dispatchEvent(new InputEvent('input', { bubbles: true }));
        mark(editor);
        report.filled.push(labelOf(msg) || 'Cover letter');
      } else {
        setValue(msg, data.cover_letter);
        report.filled.push(labelOf(msg) || 'Message');
      }
    }
  }

  /* 2. ответы на вопросы анкеты — по тексту вопроса */
  const controls = [...scope.querySelectorAll('input, textarea, select')]
    .filter(el => !['hidden', 'submit', 'button', 'file'].includes((el.type || '').toLowerCase()) && !used.has(el) && !trap(el));
  for (const a of data.answers || []) {
    const want = norm(a.question).slice(0, 60);
    const hits = controls.filter(el => { const l = norm(questionOf(el)); return l && (l.startsWith(want) || want.startsWith(l.slice(0, 40))); });
    if (!hits.length) {
      const taken = [...used].find(el => {
        const l = norm(labelOf(el));
        return l && (l.startsWith(want) || want.startsWith(l.slice(0, 40)));
      });
      if (taken) { report.filled.push(a.question); continue; }
      report.skipped.push(a.question + ' — ' + say('nofield'));
      continue;
    }
    if (a.kind === 'boolean') {
      const yes = a.value === 'yes';
      const yesRe = /^(yes|true|да|так)$/i;
      const noRe = /^(no|false|нет|ні|nie)$/i;
      const option = hits.find(el => {
        if (el.type !== 'radio' && el.type !== 'checkbox') return false;
        const c = choiceLabel(el);
        const v = clean(el.value || '');
        if (yes) return yesRe.test(c) || (!c && /^(1|yes|true)$/i.test(v));
        return noRe.test(c) || (!c && /^(0|no|false)$/i.test(v));
      });
      if (!option) { report.skipped.push(a.question + ' — ' + say('noopt')); continue; }
      const forLabel = option.id && document.querySelector('label[for="' + CSS.escape(option.id) + '"]');
      if (!option.checked) (option.closest('label') || forLabel || option).click();
      mark(option.closest('[role="radiogroup"], fieldset') || option);
      report.filled.push(a.question + ' → ' + (yes ? 'YES' : 'NO'));
      continue;
    }
    const el = hits.find(x => x.tagName === 'TEXTAREA' || x.tagName === 'INPUT');
    if (!el) { report.skipped.push(a.question + ' — ' + say('notext')); continue; }
    const current = clean(el.value);
    const ours = new Set(['phone', 'email', 'linkedin', 'full_name', 'telegram', 'first_name', 'last_name',
      'location', 'available_from'].map(k => clean((data.fields || {})[k])).filter(Boolean));
    if (current && current !== clean(el.placeholder) && !ours.has(current)) {
      report.skipped.push(a.question + ' — ' + say('filled'));
      continue;
    }
    setValue(el, a.value);
    report.filled.push(a.question);
  }

  /* 3. файлы: CV и cover letter. Повторный Auto apply сначала снимает уже
     приложенный файл (кнопка Remove), затем кладёт свежий. */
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
  const fileKind = el => {
    const caption = [labelOf(el), fileCaption(el)].join(' ');
    const meta = [el.name, el.id, el.getAttribute('data-cy')].join(' ');
    const blob = caption + ' ' + meta;
    if (/cover letter|сопроводительн|супровідн/i.test(caption) || (/cover/i.test(blob) && !/cv|resume|резюме/i.test(caption))) return 'letter';
    if (/add your cv|upload.{0,16}(cv|resume)|attach.{0,12}(cv|resume)|resume|\bcv\b|curriculum|резюме/i.test(caption)) return 'cv';
    if (/photo|avatar|headshot/i.test(meta) && !/resume|\bcv\b|curriculum|резюме|add your cv/i.test(blob)) return 'photo';
    if (/js-cv-file-input|resume|\bcv\b|curriculum|резюме/i.test(blob)) return 'cv';
    if (/cover/i.test(blob)) return 'letter';
    return '';
  };
  let fileInputs = [...scope.querySelectorAll('input[type="file"]')];
  if (!fileInputs.length) {
    fileInputs = [...document.querySelectorAll('input[type="file"]')].filter(el =>
      /resume|cover letter|cv|резюме|сопроводительн|супровідн|add your cv/i.test(fileCaption(el) + ' ' + labelOf(el) + ' ' + (el.id || '')));
  }
  const attachmentOf = el => {
    if (!/\.filename$/.test(el.name || '') || !/choose file/i.test(el.placeholder || '')) return null;
    const contentName = el.name.replace(/\.filename$/, '.content');
    const content = scope.querySelector('input[name="' + CSS.escape(contentName) + '"]');
    if (!content) return null;
    const blob = labelOf(el);
    const kind = /cover/i.test(blob) ? 'letter' : (/photo|avatar/i.test(blob) ? 'photo' : 'cv');
    return { filename: el, contentName, kind, label: blob };
  };
  const attachments = [...scope.querySelectorAll('input[name$=".filename"]')].map(attachmentOf).filter(Boolean);
  const byKind = kind => fileInputs.find(el => fileKind(el) === kind)
    || (attachments.find(item => item.kind === kind) || {}).filename;
  const jobs = [];
  const btnLabel = item => clean(item.innerText || item.getAttribute('aria-label') || item.getAttribute('title') || '');
  const openUpload = re => {
    const btn = [...scope.querySelectorAll('button, label, [role="button"]')].find(item => re.test(btnLabel(item)));
    if (!btn) return null;
    const before = new Set(fileInputs);
    const orig = HTMLInputElement.prototype.click;
    let found = null;
    HTMLInputElement.prototype.click = function () {
      if ((this.type || '').toLowerCase() === 'file') { found = this; return; }
      return orig.apply(this, arguments);
    };
    try { btn.click(); }
    finally { HTMLInputElement.prototype.click = orig; }
    if (found) return found;
    const fresh = [...scope.querySelectorAll('input[type="file"]')].find(el => !before.has(el));
    return fresh || null;
  };
  const docUploadInput = kind => {
    const blocks = [...scope.querySelectorAll(
      '.jobs-document-upload, [class*="document-upload"], [class*="jobs-document"], section, fieldset'
    )];
    for (const block of blocks) {
      const head = clean((block.querySelector('h2, h3, h4, legend, label') || {}).innerText || '');
      const blob = head || clean((block.innerText || '').slice(0, 160));
      if (kind === 'letter') {
        if (!/cover letter|сопроводительн|супровідн/i.test(blob)) continue;
      } else if (kind === 'cv') {
        if (/cover letter|сопроводительн|супровідн/i.test(head)) continue;
        if (!/\bresume\b|\bcv\b|резюме/i.test(blob)) continue;
      } else continue;
      const input = block.querySelector('input[type="file"]');
      if (input) return input;
    }
    return null;
  };
  const applyFiles = fileInputs.filter(el => fileKind(el) !== 'photo');
  let cvInput = byKind('cv')
    || docUploadInput('cv')
    || (applyFiles.length === 1 ? applyFiles[0] : null)
    || (fileInputs.length === 1 && fileKind(fileInputs[0]) !== 'photo' ? fileInputs[0] : null);
  if (!cvInput && data.cv && data.cv.b64) {
    cvInput = openUpload(/add your cv|(upload|select|attach).{0,20}(resume|cv)|^(upload )?resume$/i);
  }
  if (data.cv && data.cv.b64) {
    if (!cvInput) report.skipped.push(say('nofile'));
    else jobs.push({ input: cvInput, packed: data.cv, label: 'CV' });
  }
  const resolveLetterInput = async () => {
    let letterInput = byKind('letter') || docUploadInput('letter');
    if (letterInput) return letterInput;
    letterInput = openUpload(/upload\s*cover\s*letter|^(upload )?cover letter$|сопроводительн|супровідн/i);
    if (letterInput) return letterInput;
    await sleep(350);
    fileInputs = [...scope.querySelectorAll('input[type="file"]')];
    return byKind('letter') || docUploadInput('letter');
  };
  const dropExisting = input => {
    const box = input.closest('section') || input.parentElement;
    if (!box) return false;
    const btn = [...box.querySelectorAll('button')].find(b => {
      const name = clean(b.getAttribute('aria-label') || b.getAttribute('title') || '');
      if (/^remove$/i.test(name) || /удал/i.test(name)) return true;
      return !clean(b.innerText) && !!b.querySelector('svg') && /change file/i.test(box.innerText || '');
    });
    if (!btn) return false;
    btn.click();
    return true;
  };
  const formValue = el => {
    const fiberKey = Object.keys(el).find(key => key.startsWith('__reactFiber'));
    let node = fiberKey && el[fiberKey];
    for (let depth = 0; depth < 12 && node; depth++) {
      const props = node.memoizedProps || {};
      if (typeof props.setValue === 'function' && props.controllerContentName) return props.setValue;
      node = node.return;
    }
    return null;
  };
  const putFile = (input, packed) => {
    if (/\.filename$/.test(input.name || '')) {
      const contentName = input.name.replace(/\.filename$/, '.content');
      const url = 'data:' + (packed.mime || 'application/pdf') + ';base64,' + packed.b64;
      const setValue = formValue(input);
      if (setValue) {
        setValue(contentName, url, { shouldValidate: true, shouldDirty: true });
        setValue(input.name, packed.filename, { shouldValidate: true, shouldDirty: true });
        Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, 'value').set.call(input, packed.filename);
        return;
      }
    }
    const bytes = Uint8Array.from(atob(packed.b64), c => c.charCodeAt(0));
    const dt = new DataTransfer();
    dt.items.add(new File([bytes], packed.filename, { type: packed.mime || 'application/pdf' }));
    input.files = dt.files;
    input.dispatchEvent(new Event('input', { bubbles: true }));
    input.dispatchEvent(new Event('change', { bubbles: true }));
  };

  const place = job => new Promise(resolve => {
    const removed = dropExisting(job.input);
    const apply = () => {
      const live = (job.input.name
        ? document.querySelector('input[type="file"][name="' + CSS.escape(job.input.name) + '"]')
        : null)
        || (job.input.id ? document.getElementById(job.input.id) : null)
        || job.input;
      putFile(live, job.packed);
      if (job.label === 'CV') report.file = job.packed.filename;
      report.filled.push(job.label + ': ' + job.packed.filename);
      if (job.label === 'CV' && /djinni\.co$/i.test(location.hostname) && !/pdf/i.test(job.packed.mime || job.packed.filename || '')) {
        report.skipped.push(say('pdf'));
      }
      resolve();
    };
    if (removed) setTimeout(apply, 400);
    else apply();
  });
  const placePhone = () => new Promise(resolve => {
    const raw = String((data.fields || {}).phone || '');
    const digits = raw.replace(/\D/g, '');
    const tel = [...scope.querySelectorAll('input[type="tel"]')].find(el =>
      visible(el) && (el.closest('.custom-phone-input, .phone-input-wrapper') || countryTrigger(el)));
    if (!tel || !digits) return resolve();
    const caption = labelOf(tel) || 'Phone';
    if (clean(tel.value)) { report.skipped.push(caption + ' — ' + say('filled')); return resolve(); }
    const host = tel.closest('.custom-phone-input, .phone-input-wrapper');
    const opener = (host && host.querySelector('.country-selector')) || countryTrigger(tel);
    const finish = code => {
      const national = code && digits.startsWith(code) ? digits.slice(code.length) : digits;
      setValue(tel, national);
      report.filled.push(caption);
      resolve();
    };
    if (!opener) return finish('');
    if (opener.getAttribute('aria-expanded') !== 'true') {
      const box = opener.getBoundingClientRect();
      const opts = { bubbles: true, cancelable: true, view: window, clientX: box.x + 8, clientY: box.y + 8 };
      opener.dispatchEvent(new PointerEvent('pointerdown', opts));
      opener.dispatchEvent(new MouseEvent('mousedown', opts));
      opener.dispatchEvent(new PointerEvent('pointerup', opts));
      opener.dispatchEvent(new MouseEvent('mouseup', opts));
      opener.click();
    }
    const pick = () => {
      const menu = document.querySelector('.phone-dropdown');
      const rows = [
        ...(menu ? menu.querySelectorAll('.phone-item') : []),
        ...document.querySelectorAll('[role="dialog"] [role="option"], [role="listbox"] [role="option"]')
      ];
      const codeOf = el => {
        const found = (el.innerText || '').match(/\(\+(\d+)\)/) || (el.innerText || '').match(/\+(\d+)/);
        return found ? found[1] : '';
      };
      const code = rows.map(codeOf).filter(Boolean).sort((a, b) => b.length - a.length)
        .find(item => digits.startsWith(item));
      const row = rows.find(el => codeOf(el) === code);
      if (row) row.click();
      else if (opener.getAttribute('aria-expanded') === 'true') opener.click();
      setTimeout(() => finish(code || ''), 60);
    };
    setTimeout(pick, 160);
  });

  const sleep = ms => new Promise(done => setTimeout(done, ms));
  const selectizeOf = input => {
    const host = input && (input.closest('.selectize-control') || input.parentElement);
    const sel = host && (host.querySelector('select') || (host.previousElementSibling && host.previousElementSibling.tagName === 'SELECT' ? host.previousElementSibling : null));
    return (sel && sel.selectize) || null;
  };
  const selectizeLabel = input => {
    const wrap = input.closest('.form-group, .control-group, .field, .row, label, div');
    return clean((wrap && wrap.innerText) || labelOf(input) || input.placeholder || '');
  };
  const optionTitle = opt => clean(opt.title || opt.text || opt.label || opt.name || '');
  const pickSelectize = async (labelRe, valueRe, multi) => {
    const input = [...document.querySelectorAll('input[id$="-selectized"]')].find(el => labelRe.test(selectizeLabel(el)));
    if (!input) return false;
    const api = selectizeOf(input);
    if (!api) return false;
    if (!multi && clean(api.getValue && String(api.getValue()))) {
      report.skipped.push((selectizeLabel(input).split('\n')[0] || 'select') + ' — ' + say('filled'));
      return true;
    }
    api.open();
    if (typeof api.onSearchChange === 'function' && valueRe.source) {
      const hint = (valueRe.source || '').replace(/^\^|\\b|\$$/g, '').split('|')[0].replace(/[^a-zA-ZąćęłńóśźżĄĆĘŁŃÓŚŹŻ ]/g, '');
      if (hint) {
        api.onSearchChange(hint);
        await sleep(900);
      }
    }
    await sleep(200);
    const hit = Object.values(api.options || {}).find(opt => valueRe.test(optionTitle(opt)));
    if (!hit) {
      api.close();
      report.skipped.push((selectizeLabel(input).split('\n')[0] || 'select') + ' — ' + say('noopt'));
      return false;
    }
    const key = String(hit.id != null ? hit.id : hit.value);
    if (multi && (api.items || []).map(String).includes(key)) {
      api.close();
      report.skipped.push(optionTitle(hit) + ' — ' + say('filled'));
      return true;
    }
    if (multi && typeof api.addItem === 'function') api.addItem(key, true);
    else api.setValue(key, true);
    api.close();
    report.filled.push(optionTitle(hit));
    return true;
  };
  const placeSelectize = async () => {
    const picks = data.picks || [];
    for (const pick of picks) {
      const labelRe = new RegExp(pick.label || '', 'i');
      const valueRe = new RegExp(pick.value || '', 'i');
      await pickSelectize(labelRe, valueRe, !!pick.multi);
    }
    for (const a of data.answers || []) {
      if (!a || a.kind === 'boolean') continue;
      const labelRe = new RegExp((a.question || '').slice(0, 48).replace(/[.*+?^${}()|[\]\\]/g, '\\$&'), 'i');
      if (![...document.querySelectorAll('input[id$="-selectized"]')].some(el => labelRe.test(selectizeLabel(el)))) continue;
      await pickSelectize(labelRe, new RegExp('^' + String(a.value || '').replace(/[.*+?^${}()|[\]\\]/g, '\\$&'), 'i'), /skills/i.test(a.question || ''));
    }
    const city = clean((data.fields || {}).city || '');
    if (city) await pickSelectize(/place of residence.*city|^city\b/i, new RegExp(city.replace(/[.*+?^${}()|[\]\\]/g, '\\$&'), 'i'), false);
  };
  const tickBoxes = () => {
    for (const el of scope.querySelectorAll('input[type="checkbox"]')) {
      if (!visible(el) || el.checked) continue;
      const q = questionOf(el) || choiceLabel(el) || labelOf(el);
      if (/notice period can be shortened/i.test(q)) {
        (el.closest('label') || el).click();
        report.filled.push(q);
      }
      if (/consent to the processing of the personal data|recruitment purposes/i.test(q) && !/marketing|newsletter|future/i.test(q)) {
        (el.closest('label') || el).click();
        report.filled.push('Recruitment consent');
      }
    }
  };

  return placePhone().then(() => placeLocation).then(() => placeSelectize()).then(async () => {
    tickBoxes();
    if (data.letter_file && data.letter_file.b64 && !jobs.some(job => job.label === 'Cover letter')) {
      const letterInput = await resolveLetterInput();
      if (!letterInput) {
        if (/cover letter|сопроводительн|супровідн/i.test(scope.innerText || '')) report.skipped.push(say('noletter'));
      } else {
        jobs.push({ input: letterInput, packed: data.letter_file, label: 'Cover letter' });
      }
    }
    for (const job of jobs) await place(job);
  }).then(() => {
    const groupsSeen = new Set();
    let first = null;
    for (const el of scope.querySelectorAll('input, textarea, select')) {
      const type = (el.type || '').toLowerCase();
      if (trap(el) || ['hidden', 'submit', 'button'].includes(type) || !el.required) continue;
      if (type === 'radio' || type === 'checkbox') {
        if (groupsSeen.has(el.name)) continue;
        groupsSeen.add(el.name);
        const any = [...scope.querySelectorAll('[name="' + CSS.escape(el.name) + '"]')].some(x => x.checked);
        if (!any) { report.missing.push(questionOf(el)); first = first || el; }
        continue;
      }
      const empty = type === 'file' ? !(el.files && el.files.length) : !clean(el.value);
      if (empty) { report.missing.push(labelOf(el)); first = first || el; }
    }
    if (first) try { first.scrollIntoView({ block: 'center', behavior: 'smooth' }); } catch (e) { /* ok */ }
    return report;
  });
}
