"""Строки, которые видит человек, на трёх языках: en / uk / ru.

Плагин всегда говорит на одном языке — том, что выбран в нём. Веб-интерфейс пока
русский (ui='ru'). Новый язык = ещё одна колонка в каждой строке каталога.
"""
import re
UI_LANGS = ('en', 'uk', 'ru')

# ключ: (english, українська, русский)
CATALOG = {
    'unit.yrs': ('yrs', 'років', 'лет'),
    # --- подписи отсекающих условий ---
    'lbl.years': ('Experience', 'Досвід', 'Требуемый стаж'),
    'lbl.onsite': ('Work format', 'Формат роботи', 'Формат работы'),
    'lbl.remote_ok': ('Remote', 'Віддалено', 'Удалённо'),
    'lbl.relocation': ('Relocation', 'Релокація', 'Релокация'),
    'lbl.permit': ('Work permit', 'Дозвіл на роботу', 'Разрешение на работу'),
    'lbl.language': ('English', 'Англійська', 'Английский'),
    'lbl.degree': ('Education', 'Освіта', 'Образование'),
    'lbl.salary': ('Salary', 'Зарплата', 'Зарплата'),
    'lbl.timezone': ('Time zone', 'Часовий пояс', 'Часовой пояс'),
    'lbl.travel': ('Business travel', 'Відрядження', 'Командировки'),
    'lbl.photo': ('CV requirements', 'Вимоги до CV', 'Требования к CV'),
    'lbl.location_fixed': ('Location', 'Локація', 'Локация'),
    'lbl.military': ('Military registration', 'Військовий облік', 'Воинский учёт'),
    'lbl.form_q': ('Application question', 'Питання анкети', 'Вопрос анкеты'),
    'lbl.role': ('Role', 'Роль', 'Роль'),
    # --- явная отметка пользователя ---
    'claim.ok': ('you marked it: yes', 'за твоєю позначкою — так', 'по твоей отметке — есть'),
    'claim.no': ('you marked it: no', 'за твоєю позначкою — ні', 'по твоей отметке — нет'),
    'claim.partial': ('you marked it: partly', 'за твоєю позначкою — частково', 'по твоей отметке — частично'),
    # --- английский ---
    'lang.src_apply': ('set in Apply details', 'вказано в «Даних для відгуку»', 'указан в «Данных для отклика»'),
    'lang.src_cv': ('CV says “{text}”', 'у CV: «{text}»', 'в CV: «{text}»'),
    'lang.no_level': ('level not stated in the job', 'рівень у вакансії не вказано', 'уровень в вакансии не указан'),
    'lang.no_mine': ('your English level is missing in the CV and Apply details',
                     'твого рівня англійської немає ні в CV, ні в «Даних для відгуку»',
                     'уровня английского нет ни в CV, ни в «Данных для отклика»'),
    'lang.ok': ('{need} needed, you have {have} ({source})', 'потрібен {need}, у тебе {have} ({source})',
                'нужен {need}, у тебя {have} ({source})'),
    'lang.check': ('{need} needed, you have {have} — set your exact level',
                   'потрібен {need}, у тебе {have} — вкажи точний рівень',
                   'нужен {need}, у тебя {have} — укажи точный уровень'),
    'lang.fail': ('{need} needed, you have {have}', 'потрібен {need}, у тебе {have}', 'нужен {need}, у тебя {have}'),
    # --- стаж ---
    'years.unknown': ('could not read the years', 'не розпізнав, скільки років', 'сколько лет нужно — не распознал'),
    'years.total': ('{need}+ needed, you have {have}+ years', 'потрібно {need}+, у тебе {have}+ років',
                    'нужно {need}+, у тебя {have}+ лет'),
    'years.skill': ('{need}+ needed: {parts}', 'потрібно {need}+: {parts}', 'нужно {need}+: {parts}'),
    'years.unmarked': ('{label} — not marked at any company', '{label} — не позначено в жодній компанії',
                       '{label} — не отмечен ни в одной компании'),
    # --- зарплата ---
    'salary.unknown': ('could not read the amount', 'не розпізнав суму', 'сумму не распознал'),
    'salary.need_mine': ('set your expected salary in Apply details', 'вкажи очікувану зарплату в «Даних для відгуку»',
                         'укажи ожидаемую зарплату в «Данных для отклика»'),
    'salary.currency': ('job pays in {cur}, yours is in {mine} — compare yourself, no FX conversion',
                        'у вакансії {cur}, у тебе {mine} — курс не підставляю, порівняй сам',
                        'в вакансии {cur}, у тебя {mine} — курс не подставляю, сравни сам'),
    'salary.ok': ('your {amount} {cur} {per} fits', 'твої {amount} {cur} {per} вкладаються',
                  'твои {amount} {cur} {per} укладываются'),
    'salary.fail': ('your {amount} {cur} {per} is above the {top} cap', 'твої {amount} {cur} {per} вище стелі {top}',
                    'твои {amount} {cur} {per} выше потолка {top}'),
    'per.month': ('a month', 'на місяць', 'в месяц'),
    'per.year': ('a year', 'на рік', 'в год'),
}

CATALOG.update({
    # --- офис и локация ---
    'fmt.hybrid': ('hybrid', 'гібрид', 'гибрид'),
    'fmt.office': ('on-site', 'офіс', 'офис'),
    'office.unknown': ('{fmt} — check where the office is', '{fmt} — уточни, де офіс', '{fmt} — уточни, где офис'),
    'office.ok': ('{fmt}, office in your country', '{fmt}, офіс у твоїй країні', '{fmt}, офис в твоей стране'),
    'office.away': ('{fmt} with an office in {where}, you are in {mine} — relocation or an agreement needed',
                    '{fmt} з офісом: {where}, а ти в {mine} — потрібен переїзд або домовленість',
                    '{fmt} с офисом: {where}, а ты в {mine} — нужен переезд или договорённость'),
    'loc.unknown': ('could not read the country', 'не розпізнав країну', 'страну из условия не распознал'),
    'loc.need_mine': ('set your country in Apply details', 'вкажи країну в «Даних для відгуку»',
                      'укажи страну в «Данных для отклика»'),
    'loc.ok': ('you are in {mine} — fits', 'ти в {mine} — підходить', 'ты в {mine} — подходит'),
    'loc.fail': ('they consider {want} only, you are in {mine}', 'розглядають лише {want}, а ти в {mine}',
                 'рассматривают: {want}, а ты в {mine}'),
    'loc.other': ('another region', 'інший регіон', 'другой регион'),
    'remote.ok': ('remote is fine', 'можна віддалено', 'удалённо можно'),
    'degree.equiv': ('equivalent experience counts — you have {years}+ years',
                     'зараховують еквівалентний досвід — у тебе {years}+ років',
                     'засчитывают эквивалентный опыт — у тебя {years}+ лет'),
    'degree.have': ('you have: {degrees}', 'у тебе: {degrees}', 'у тебя: {degrees}'),
    'degree.none': ('no education in the CV', 'освіти в CV немає', 'образования в CV нет'),
    'why.permit': ('confirm your right to work — I never guess it', 'підтверди право на роботу — я його не вгадую',
                   'подтверди право на работу — его я не угадываю'),
    'why.relocation': ('decide if you are ready to relocate', 'виріши, чи готовий до переїзду', 'реши, готов ли к переезду'),
    'why.timezone': ('check the time-zone overlap', 'перевір перетин за часом', 'проверь пересечение по времени'),
    'why.travel': ('check if travel is fine for you', 'перевір, чи ок відрядження', 'проверь, ок ли командировки'),
    'why.military': ('about military registration — check yourself', 'стосується військового обліку — перевір сам',
                     'касается воинского учёта — проверь сам'),
    'why.photo': ('check the CV requirements', 'перевір вимоги до CV', 'проверь требования к CV'),
    'why.generic': ('check this condition', 'перевір цю умову', 'проверь это условие'),
    # --- вопросы анкеты ---
    'form.letter_ok': ('cover letter is written', 'cover letter написаний', 'cover letter написан'),
    'form.letter_todo': ('cover letter is not written yet', 'cover letter ще не написаний', 'cover letter ещё не написан'),
    'form.answer_yesno': ('answer: {value}', 'відповідь: {value}', 'ответ: {value}'),
    'form.answer_text': ('answered', 'відповідь є', 'ответ есть'),
    'form.suggest': ('suggest {value} — you are in {mine}', 'пропоную {value} — ти в {mine}', 'предлагаю {value} — ты в {mine}'),
    'form.need': ('needs an answer', 'потрібна відповідь', 'нужно ответить'),
    # --- роль ---
    'role.fail': ('this is a {family} role, you are {mine}', 'це роль {family}, а ти {mine}', 'это роль {family}, а ты {mine}'),
    'fam.qa': ('QA', 'QA', 'QA'),
    'fam.dev': ('software developer', 'розробника', 'разработчика'),
    'fam.devops': ('DevOps', 'DevOps', 'DevOps'),
    'fam.data': ('data', 'даних', 'данных'),
    'fam.design': ('design', 'дизайнера', 'дизайнера'),
    'fam.product': ('product / project management', 'продакт- чи проджект-менеджера', 'продакт- или проджект-менеджера'),
    'fam.support': ('support', 'підтримки', 'поддержки'),
    'fam.sales': ('sales / marketing', 'продажів / маркетингу', 'продаж / маркетинга'),
    # --- автозаполнение ---
    'auto.src_letter': ('cover letter from the toolkit', 'cover letter з інструмента', 'cover letter из инструмента'),
    'auto.src_answer': ('your answer for this job', 'твоя відповідь для цієї вакансії', 'ответ по вакансии'),
    'auto.src_salary': ('Apply details: salary', '«Дані для відгуку»: зарплата', 'настройки: зарплата'),
    'auto.src_notice': ('Apply details: notice period', '«Дані для відгуку»: notice period', 'настройки: notice period'),
    'auto.src_place': ('Apply details: location', '«Дані для відгуку»: локація', 'настройки: локация'),
    'auto.src_available': ('Apply details: available from', '«Дані для відгуку»: available from',
                           'настройки: available from'),
    'auto.src_country': ('from your country — check it', 'з твоєї країни — перевір', 'из твоей страны в профиле — проверь'),
    'auto.no_letter': ('cover letter is not written yet', 'cover letter ще не написаний', 'cover letter ещё не написан'),
    'auto.partial': ('marked “partly” — choose yourself', 'позначено «частково» — обери сам',
                     'отмечено «частично» — выбери сам'),
    'auto.no_yesno': ('no answer: mark YES or NO in the toolkit', 'немає відповіді: познач YES або NO в інструменті',
                      'нет ответа: отметь «Есть» или «Нет» в инструменте'),
    'auto.no_translation': ('answer is not in English yet', 'відповідь ще не англійською', 'ответ по-русски, перевода нет'),
    'auto.no_answer': ('no answer', 'немає відповіді', 'нет ответа'),
    'auto.warn_cur': ('asked in {asked}, yours is {mine} — not converted', 'питають у {asked}, у тебе {mine} — не перераховував',
                      'в вопросе {asked}, у тебя {mine} — сумму не пересчитывал'),
    'auto.warn_gross': ('they ask gross, you set net', 'питають gross, у тебе вказано net', 'спрашивают gross, у тебя указан net'),
    'auto.warn_net': ('they ask net, you set gross', 'питають net, у тебе вказано gross', 'спрашивают net, у тебя указан gross'),
    # --- язык вакансии ---
    'vl.en': ('English', 'англійська', 'английский'),
    'vl.uk': ('Ukrainian', 'українська', 'украинский'),
    'vl.ru': ('Russian', 'російська', 'русский'),
    'vl.en_mix': ('English terms', 'англійські терміни', 'английские термины'),
})

CATALOG.update({
    'err.not_saved': ('Save the job first — your answers and CV live in it.',
                      'Спершу збережи вакансію — відповіді й CV живуть у ній.',
                      'Вакансия не сохранена — сначала сохрани её: ответы и CV живут в ней.'),
    'err.short_text': ('Only {chars} characters and no form questions on this page — it does not look like a job posting.',
                       'На сторінці лише {chars} символів і жодного питання анкети — це не схоже на вакансію.',
                       'Со страницы снято всего {chars} символов и ни одного вопроса формы — похоже, это не вакансия.'),
    'err.too_little': ('Not enough text to score.', 'Замало тексту для оцінки.', 'Мало текста для оценки.'),
})


def ui_lang(value):
    return value if value in UI_LANGS else 'ru'


def t(key, ui='ru', **kw):
    """Строка на нужном языке; неизвестный ключ возвращается как есть, чтобы было видно пропуск."""
    row = CATALOG.get(key)
    if not row:
        return key
    text = row[UI_LANGS.index(ui_lang(ui))]
    return text.format(**kw) if kw else text


def label(code, ui='ru'):
    family = 'years' if code.startswith('years') else code.rstrip('0123456789')
    return t('lbl.' + family, ui) if ('lbl.' + family) in CATALOG else code


def localize_value(value, ui='ru'):
    """«Java — 5+ yrs» из разбора вакансии -> единицы на языке интерфейса."""
    return re.sub(r'(\d\+?) yrs\b', lambda m: m.group(1) + ' ' + t('unit.yrs', ui), value or '')
