/* Лёгкая проверка каждой страницы: похоже ли это на вакансию.
   Всё считается локально, в самой странице. Наружу не уходит ничего: только признак
   «вакансия / не вакансия» и адрес страницы — в фон расширения, а оттуда на твой же
   localhost, чтобы узнать, не сохранена ли она уже. */
(() => {
  if (/^(localhost|127\.0\.0\.1)$/.test(location.hostname) && location.port === '8765') return;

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
    'ключевые задачи', 'твои задачи', 'ваши задачи', 'чем будете заниматься', 'wymagania'];

  const ROLE_H1 = /\b(qa|quality|tester|testing|engineer|sdet|developer|manager|designer|analyst|lead)\b/i;
  const APPLY_CUE = /\b(apply|apply now|application form|submit application|подать заявку|откликнуться)\b/i;

  const hasApplyCue = () => [...document.querySelectorAll('a, button')].slice(0, 400)
    .some(el => APPLY_CUE.test((el.innerText || el.getAttribute('aria-label') || '').trim()));

  const notionJob = (h1, body) => {
    if (!/(^|\.)notion\.(site|so)$/i.test(location.hostname)) return false;
    return ROLE_H1.test(h1) && /application form|job description|looking for|what will you do/i.test(body);
  };

  const looksLikeJob = () => {
    for (const n of document.querySelectorAll('script[type="application/ld+json"]')) {
      if (/"@type"\s*:\s*\[?\s*"JobPosting/i.test(n.textContent || '')) return true;
    }
    if (JOB_URL.test(location.hostname + location.pathname)) return true;
    const h1 = ((document.querySelector('h1') || {}).innerText || '');
    const og = ((document.querySelector('meta[property="og:title"]') || {}).content || '');
    const apply = hasApplyCue();
    if ((ROLE_H1.test(h1) || ROLE_H1.test(og)) && apply) return true;
    const body = document.body ? document.body.textContent.slice(0, 60000).toLowerCase() : '';
    if (notionJob(h1, body)) return true;
    const hits = HEADS.filter(w => body.includes(w)).length;
    return hits >= 2 && apply;
  };

  let last = '';
  const report = force => {
    if (!force && location.href === last) return;
    last = location.href;
    try { chrome.runtime.sendMessage({ type: 'detect', job: looksLikeJob(), url: location.href }); } catch (e) { /* расширение перезагрузили */ }
  };
  report(true);
  setTimeout(() => report(true), 2500);   // SPA дорисовывают вакансию после загрузки
  setInterval(() => report(false), 2000); // LinkedIn и Workable меняют адрес без перезагрузки
})();
