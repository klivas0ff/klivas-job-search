/* Все строки плагина на трёх языках. Плагин всегда говорит на одном — выбранном. */
const STRINGS = {
  en: {
    home_title: 'You are in Job Search Toolkit', home_sub: 'No scoring here — scores appear on job pages. Jobs saved: {n}.',
    home_badges: 'Badge “1” — a job on this page, “✓” — already saved.',
    open_normal: 'Open a job posting in a regular tab.', read_fail: 'Couldn’t read this page.',
    nojob_title: 'No job on this page', nojob_sub: 'Open a job posting and I’ll score it against your CV.',
    idle_title: 'Let’s score it', idle_sub: '',
    compat_title: 'Compatibility score', intel_title: 'Job analysis', b_compare: 'Compare',
    weak_title: 'Not enough to score', weak_sub: 'The posting has no clear requirements to compare yet.',
    nodesc_title: 'No description on this tab', nodesc_sub: 'The score comes from the job description — open the Overview tab.',
    band: ['Weak match', 'Below average', 'Average', 'Good', 'Excellent'],
    must: '{n}% of must-haves in your CV', missing: 'missing in CV: {n}', all_must: 'all must-haves are in your CV',
    stored: 'from the saved description', skills: 'skills match {n}%',
    cap_fail: 'a condition rules you out', cap_open: 'resolve {n} open item(s) to unlock the full score', cap_minor: 'check {n} item(s) below to unlock the full score',
    compare: 'Compare with', cv_base: 'Base CV', cv_tailored: 'CV for this job', plus1: 'This job has its own tailored CV',
    saved: '✓ already saved', saved_url: 'This link is already saved', saved_role: 'Same company and role are already saved',
    similar: 'Same company, already saved:', edit: 'Edit company and role', company: 'Company', role: 'Role',
    dup_applied: 'Already applied', dup_saved: 'Already saved',
    dup_saved_line: 'This is the saved vacancy: {company} — {role}',
    dup_role: 'Same company and a similar role: {company} — {role}',
    dup_text: 'The description matches a saved vacancy: {company} — {role}',
    dup_company: 'This company is already in your list: {company} — {role}',
    dup_more: 'and {n} more', dup_via: 'Sent via {via}', dup_open: 'Open the saved one',
    dup_ack: 'Got it — hide this notice',
    link_title: 'Pick a saved vacancy if this page is its application',
    link_hint: '',
    link_example: 'example',
    link_ph: 'Company or role', link_empty: 'Nothing matches',
    conds: 'Job conditions', p_fail: 'ruled out: {n}', p_todo: 'to answer: {n}', p_check: 'to check: {n}', p_ok: 'all passed',
    passed: 'You pass: {list}', details: 'details', answers: 'application answers', not_in_cv: 'Not in your CV',
    b_check: 'Check my chances', b_improve: 'Improve my CV', b_save: 'Save & improve CV', b_autofill: 'Auto apply',
    b_update: 'Update saved job', b_addq: 'Add application questions', b_retry: 'Try again', b_back: 'Back',
    b_tool: 'Open toolkit', b_answer: 'Answer in the toolkit', b_done: 'Done',
    b_file: 'CV preview', b_letter: 'Cover letter', file_will: 'The form will get this file:',
    refresh_tip: 'The score refreshes every 10 seconds',
    form_later: 'This page has an application form — autofill appears once the job is saved.',
    questions: 'application questions: {n}', down: 'Toolkit is not responding at {base}',
    stale: 'The server runs an old version — restart it.', start: 'Start the server:', restart: 'Stop it (Ctrl+C) and start again:',
    af_prep: 'Preparing application data…', af_missing: 'Apply details are missing: {list}.',
    af_fill: 'Fill them in the toolkit: “Apply details” on the left.', af_fail: 'Couldn’t fill the form.',
    af_todo: 'Fill in yourself', af_check: 'Check', af_done: 'Filled',
    af_note: 'Filled fields are outlined in green. Review the form and submit it yourself — the extension never presses Submit.'
  },
  uk: {
    home_title: 'Ти в Job Search Toolkit', home_sub: 'Тут плагін не оцінює — оцінка з’являється на сторінках вакансій. Вакансій збережено: {n}.',
    home_badges: 'Значок «1» — на сторінці є вакансія, «✓» — вона вже збережена.',
    open_normal: 'Відкрий вакансію у звичайній вкладці.', read_fail: 'Не вдалося прочитати сторінку.',
    nojob_title: 'На цій сторінці немає вакансії', nojob_sub: 'Відкрий вакансію — і я оціню, наскільки вона збігається з твоїм CV.',
    idle_title: 'Давай оцінимо', idle_sub: '',
    compat_title: 'Оцінка сумісності', intel_title: 'Розбір вакансії', b_compare: 'Порівняймо',
    weak_title: 'Замало даних для оцінки', weak_sub: 'У вакансії немає чітких вимог для порівняння.',
    nodesc_title: 'На цій вкладці немає опису', nodesc_sub: 'Оцінка рахується за описом вакансії — відкрий вкладку Overview.',
    band: ['Слабкий збіг', 'Нижче середнього', 'Середній', 'Добрий', 'Дуже високий'],
    must: '{n}% обов’язкових вимог є в CV', missing: 'у CV бракує: {n}', all_must: 'усі обов’язкові вимоги є в CV',
    stored: 'за збереженим описом', skills: 'збіг навичок {n}%',
    cap_fail: 'умова тебе відсікає', cap_open: 'виріши відкриті пункти ({n}) — і побачиш повну оцінку', cap_minor: 'перевір пункти нижче ({n}) — і побачиш повну оцінку',
    compare: 'Порівняти з', cv_base: 'Базове CV', cv_tailored: 'CV під цю вакансію', plus1: 'Під цю вакансію є своє CV',
    saved: '✓ вже збережено', saved_url: 'Це посилання вже збережене', saved_role: 'Та сама компанія й роль уже збережені',
    similar: 'У цій компанії вже є:', edit: 'Виправити компанію й посаду', company: 'Компанія', role: 'Посада',
    dup_applied: 'Вже відгукувався', dup_saved: 'Вже додана',
    dup_saved_line: 'У системі це: {company} — {role}',
    dup_role: 'Та сама компанія і схожа роль: {company} — {role}',
    dup_text: 'Опис збігається зі збереженою: {company} — {role}',
    dup_company: 'У цій компанії вже є: {company} — {role}',
    dup_more: 'і ще {n}', dup_via: 'Відгук через {via}', dup_open: 'Відкрити збережену',
    dup_ack: 'Зрозуміло — більше не показувати',
    link_title: 'Обери збережену вакансію, якщо це її анкета',
    link_hint: '',
    link_example: 'приклад',
    link_ph: 'Компанія або роль', link_empty: 'Нічого не знайшлось',
    conds: 'Умови вакансії', p_fail: 'не проходиш: {n}', p_todo: 'відповісти: {n}', p_check: 'перевірити: {n}', p_ok: 'усе проходиш',
    passed: 'Проходиш: {list}', details: 'детальніше', answers: 'відповіді анкети', not_in_cv: 'Немає в CV',
    b_check: 'Перевірити мої шанси', b_improve: 'Покращити CV', b_save: 'Зберегти й покращити CV', b_autofill: 'Auto apply',
    b_update: 'Оновити вакансію', b_addq: 'Додати питання анкети', b_retry: 'Спробувати ще', b_back: 'Назад',
    b_tool: 'Відкрити інструмент', b_answer: 'Відповісти в інструменті', b_done: 'Готово',
    b_file: 'CV preview', b_letter: 'Cover letter', file_will: 'В анкету піде цей файл:',
    refresh_tip: 'Оцінка оновлюється кожні 10 секунд',
    form_later: 'На сторінці є анкета — автозаповнення з’явиться після збереження вакансії.',
    questions: 'питань анкети: {n}', down: 'Інструмент не відповідає на {base}',
    stale: 'Сервер працює на старій версії — перезапусти його.', start: 'Запусти сервер:', restart: 'Зупини (Ctrl+C) і запусти знову:',
    af_prep: 'Готую дані для анкети…', af_missing: 'Не заповнені дані для відгуку: {list}.',
    af_fill: 'Заповни їх в інструменті: кнопка «Дані для відгуку» зліва.', af_fail: 'Не вдалося заповнити форму.',
    af_todo: 'Заповни сам', af_check: 'Перевір', af_done: 'Заповнено',
    af_note: 'Заповнене обведено зеленим. Перевір форму й надішли її сам — плагін не натискає Submit.'
  },
  ru: {
    home_title: 'Ты в Job Search Toolkit', home_sub: 'Здесь плагин не оценивает — оценка появляется на страницах вакансий. Вакансий в системе: {n}.',
    home_badges: 'Значок «1» — на странице есть вакансия, «✓» — она уже сохранена.',
    open_normal: 'Открой вакансию в обычной вкладке.', read_fail: 'Не получилось прочитать страницу.',
    nojob_title: 'На этой странице нет вакансии', nojob_sub: 'Открой вакансию — и я оценю, насколько она совпадает с твоим CV.',
    idle_title: 'Давай оценим', idle_sub: '',
    compat_title: 'Оценка совместимости', intel_title: 'Разбор вакансии', b_compare: 'Сравним',
    weak_title: 'Мало данных для оценки', weak_sub: 'В вакансии нет чётких требований для сравнения.',
    nodesc_title: 'На этой вкладке нет описания', nodesc_sub: 'Оценка считается по описанию вакансии — открой вкладку Overview.',
    band: ['Слабое совпадение', 'Ниже среднего', 'Среднее', 'Хорошее', 'Очень высокое'],
    must: '{n}% обязательных требований есть в CV', missing: 'в CV не хватает: {n}', all_must: 'все обязательные требования есть в CV',
    stored: 'по сохранённому описанию', skills: 'совпадение навыков {n}%',
    cap_fail: 'условие тебя отсекает', cap_open: 'реши открытые пункты ({n}) — и увидишь полную оценку', cap_minor: 'проверь пункты ниже ({n}) — и увидишь полную оценку',
    compare: 'Сравнить с', cv_base: 'Базовое CV', cv_tailored: 'CV под эту вакансию', plus1: 'Под эту вакансию есть своё CV',
    saved: '✓ уже в системе', saved_url: 'Эта ссылка уже сохранена', saved_role: 'Та же компания и роль уже сохранены',
    similar: 'В этой компании уже есть:', edit: 'Исправить компанию и должность', company: 'Компания', role: 'Должность',
    dup_applied: 'Уже откликался', dup_saved: 'Уже добавлена',
    dup_saved_line: 'В системе это: {company} — {role}',
    dup_role: 'Та же компания и похожая роль: {company} — {role}',
    dup_text: 'Описание совпадает с сохранённой: {company} — {role}',
    dup_company: 'В этой компании уже есть: {company} — {role}',
    dup_more: 'и ещё {n}', dup_via: 'Отклик через {via}', dup_open: 'Открыть сохранённую',
    dup_ack: 'Понятно — больше не показывать',
    link_title: 'Выбери сохранённую вакансию, если это её анкета',
    link_hint: '',
    link_example: 'пример',
    link_ph: 'Компания или роль', link_empty: 'Ничего не нашлось',
    conds: 'Условия вакансии', p_fail: 'не проходишь: {n}', p_todo: 'ответить: {n}', p_check: 'проверить: {n}', p_ok: 'всё проходишь',
    passed: 'Проходишь: {list}', details: 'подробнее', answers: 'ответы анкеты', not_in_cv: 'Нет в CV',
    b_check: 'Проверить мои шансы', b_improve: 'Улучшить CV', b_save: 'Сохранить и улучшить CV', b_autofill: 'Auto apply',
    b_update: 'Обновить вакансию', b_addq: 'Добавить вопросы анкеты', b_retry: 'Попробовать снова', b_back: 'Назад',
    b_tool: 'Открыть инструмент', b_answer: 'Ответить в инструменте', b_done: 'Готово',
    b_file: 'CV preview', b_letter: 'Cover letter', file_will: 'В анкету уйдёт этот файл:',
    refresh_tip: 'Оценка обновляется каждые 10 секунд',
    form_later: 'На странице есть анкета — автозаполнение появится после сохранения вакансии.',
    questions: 'вопросов анкеты: {n}', down: 'Инструмент не отвечает на {base}',
    stale: 'Сервер работает на старой версии — перезапусти его.', start: 'Запусти сервер:', restart: 'Останови (Ctrl+C) и запусти заново:',
    af_prep: 'Готовлю данные для анкеты…', af_missing: 'Не заполнены данные для отклика: {list}.',
    af_fill: 'Заполни их в инструменте: кнопка «Данные для отклика» слева.', af_fail: 'Не получилось заполнить форму.',
    af_todo: 'Заполни сам', af_check: 'Проверь', af_done: 'Заполнено',
    af_note: 'Заполненное обведено зелёным. Проверь форму и отправь её сам — плагин кнопку Submit не нажимает.'
  }
};
// экран оценки: шкала, выбор CV, подсказки у условий
Object.assign(STRINGS.en, {
  inferred: 'requirements taken from the whole description',
  scored_with: 'Scored with', cv_basic: 'Basic CV', cv_version: 'Version {n}', latest: 'latest',
  cvs_title: '{n} tailored version(s) for this job', vs: 'vs {name}',
  band_sub: ['Big gaps or a deal-breaker — see below.', 'You can improve it — close the gaps below.',
             'Getting close — a few fixes and you’re there.', 'Strong fit — polish and apply.', 'Top fit — apply with confidence.'],
  h_fail: 'A condition rules you out. Skills alone: {p}%.', h_open: 'Resolve {n} open item(s) → up to {p}%.',
  h_minor: 'Check {n} item(s) → up to {p}%.', resolve: 'Resolve in the toolkit →'
});
Object.assign(STRINGS.uk, {
  inferred: 'вимоги взято з усього опису',
  scored_with: 'Оцінено за', cv_basic: 'Базове CV', cv_version: 'Версія {n}', latest: 'остання',
  cvs_title: 'версій CV під цю вакансію: {n}', vs: 'порівняно з «{name}»',
  band_sub: ['Великі прогалини або умова, що відсікає, — дивись нижче.', 'Можна покращити — закрий прогалини нижче.',
             'Уже близько — ще кілька правок.', 'Сильний збіг — відшліфуй і відгукуйся.', 'Чудовий збіг — сміливо відгукуйся.'],
  h_fail: 'Умова тебе відсікає. Лише за навичками: {p}%.', h_open: 'Виріши відкриті пункти ({n}) → до {p}%.',
  h_minor: 'Перевір пункти ({n}) → до {p}%.', resolve: 'Вирішити в інструменті →'
});
Object.assign(STRINGS.ru, {
  inferred: 'требования взяты из всего описания',
  scored_with: 'Оценено по', cv_basic: 'Базовое CV', cv_version: 'Версия {n}', latest: 'последняя',
  cvs_title: 'версий CV под эту вакансию: {n}', vs: 'по сравнению с «{name}»',
  band_sub: ['Большие пробелы или отсекающее условие — смотри ниже.', 'Можно улучшить — закрой пробелы ниже.',
             'Уже близко — ещё несколько правок.', 'Сильное совпадение — отшлифуй и откликайся.', 'Отличное совпадение — смело откликайся.'],
  h_fail: 'Условие тебя отсекает. Только по навыкам: {p}%.', h_open: 'Реши открытые пункты ({n}) → до {p}%.',
  h_minor: 'Проверь пункты ({n}) → до {p}%.', resolve: 'Решить в инструменте →'
});

let UI = 'en';
const T = (key, vars) => {
  const pack = STRINGS[UI] || STRINGS.en;
  const raw = Object.prototype.hasOwnProperty.call(pack, key)
    ? pack[key]
    : (Object.prototype.hasOwnProperty.call(STRINGS.en, key) ? STRINGS.en[key] : key);
  return typeof raw === 'string' ? raw.replace(/\{(\w+)\}/g, (_, k) => (vars && vars[k] != null ? vars[k] : '')) : raw;
};
async function loadUi() {
  try { const v = (await chrome.storage.local.get('ui')).ui; if (STRINGS[v]) return (UI = v); } catch (e) { /* по умолчанию */ }
  const nav = (navigator.language || 'en').slice(0, 2);
  UI = nav === 'uk' ? 'uk' : nav === 'ru' ? 'ru' : 'en';
  return UI;
}
