import re


_ROLE = re.compile(
    r"(?<![a-zа-яё])qa(?![a-zа-яё])|quality assurance|(?<![a-zа-яё])tester(?![a-zа-яё])|"
    r"тестировщик|тестувальник|тестировщика",
    re.I,
)
_SEEK = re.compile(
    r"looking for (?:a |an )?(?:new )?(?:qa |tester )?(?:role|job|position|opportunity|work)\b|"
    r"looking for (?:my )?next\b|"
    r"open to work|#opentowork|"
    r"seeking (?:a |an )?(?:new )?(?:role|job|position|opportunity)|"
    r"in search of (?:a |an )?(?:new )?(?:role|job|position)|"
    r"(?:qa|tester).{0,40}looking for (?:a |an )?(?:role|job|work|position|opportunity)|"
    r"i(?:'m| am|’m) looking for (?:a |an )?(?:role|job|position|opportunity)|"
    r"ищу работу|в поиске работы|в поисках работы|шукаю роботу|"
    r"ищу (?:позицию|роль|вакансию)|"
    r"(?:qa|тестировщик|тестувальник)\s+в поиске|"
    r"(?:qa|тестировщик).{0,20}ищет работу|"
    r"открыт[аы]? к (?:новым )?предложениям|"
    r"рассматриваю (?:предложения|вакансии)|"
    r"hire me|available for (?:new )?opportunities|actively looking",
    re.I,
)
_HIRE = re.compile(
    r"w(?:e're|e’re|e are|ere) (?:hiring|looking)|"
    r"looking for (?:a |an )?(?:senior |middle |strong |manual )*(?:qa\b|quality assurance|tester)|"
    r"looking to hire|"
    r"join (?:our|the|my) team|"
    r"now hiring|"
    r"hiring (?:a |an )?(?:senior |middle |manual )*(?:qa\b|tester)|"
    r"open (?:role|position|vacancy)|"
    r"(?<!not )(?<!not a )\bvacancy\b|ваканси[яию]|ищем|шукаємо|требуется|потрібен|"
    r"в поиске (?:qa\b|тестировщик)|в пошуку (?:qa\b|тестировщик)|"
    r"мы в поиске|ми в пошуку|"
    r"хотим к себе|хотим в команду|хотим себе|"
    r"ищу к себе|"
    r"бер[её]м в команду|берем в команду|беремо в команду|"
    r"пополняем команду|расширяем команду|усиливаем команду|посилюємо команду|"
    r"нуж(?:ен|на|но)\s+(?:senior\s+|middle\s+|manual\s+)?(?:qa\b|тестировщик)|"
    r"потріб(?:ен|на|но)|"
    r"приглашаем|запрошуємо|долучайся|присоединяйся|"
    r"хочемо до себе|хочемо в команду|"
    r"цел(?:имся|им).{0,40}(?:qa\b|тестировщик|тестувальник|в команду|до команди)|"
    r"to join our team|looking to (?:hire|add)|"
    r"we want (?:a |an )?(?:senior |manual )*(?:qa\b|tester)|"
    r"our team is growing|"
    r"apply (?:now|here)|send (?:your )?(?:cv|resume)|#hiring|"
    r"ищу (?:в команду |к себе )?(?:senior |middle |strong |manual )*(?:qa\b|тестировщик\w*)|"
    r"шукаю (?:в команду |до команди )?(?:senior |middle |manual )*(?:qa\b|тестувальник\w*)",
    re.I,
)
QUERIES = (
    '"we\'re hiring" QA tester',
    '"we are looking for" "QA engineer"',
    '"looking for a" "manual QA"',
    '"join our team" "QA engineer"',
    '"now hiring" "quality assurance"',
    '"ищем" QA "в команду"',
    '"ищем тестировщика"',
    '"вакансия" "QA"',
    '"в поиске QA"',
    "#hiring QA engineer",
)
CASES = (
    ("hire", "We're hiring a Senior QA Engineer to join our team"),
    ("hire", "Looking for a Manual QA to join our team"),
    ("hire", "We are looking for a QA engineer"),
    ("hire", "Now hiring: QA Tester, remote"),
    ("hire", "Ищем QA инженера в команду"),
    ("hire", "Ищем тестировщика, middle"),
    ("hire", "В поиске QA Engineer, remote"),
    ("hire", "Вакансия QA Engineer"),
    ("hire", "I'm hiring a QA for our product"),
    ("hire", "Ищу QA в команду"),
    ("hire", "Шукаємо QA Engineer"),
    ("hire", "Мы в поиске QA Engineer, remote"),
    ("hire", "Ищу к себе в команду тестировщика"),
    ("hire", "Хотим к себе Manual QA"),
    ("hire", "Ми в пошуку тестувальника"),
    ("seek", "Шукаю роботу, QA"),
    ("seek", "QA looking for a new role"),
    ("seek", "Looking for a QA role"),
    ("seek", "I'm looking for a QA role"),
    ("seek", "Open to work. QA Engineer with 6 years"),
    ("seek", "Ищу работу QA"),
    ("seek", "QA в поиске работы"),
    ("seek", "В поиске работы, QA"),
    ("seek", "Looking for my next QA opportunity"),
    ("seek", "Тестировщик ищет работу"),
    ("seek", "QA is looking for work"),
    ("skip", "The QA market is tough this month"),
    ("skip", "How I became a QA"),
    ("hire", "Ищу тестировщиков (QA Engineers) в команду"),
    ("seek", "Нахожусь в поиске работы, QA Engineer"),
)


_CLOSED = re.compile(r"ваканси[яи]\s+на\s+стопе|на\s+стопе|no longer hiring|no longer accepting|position (?:has been )?closed|роль закрыта", re.I)
_JUNIOR = re.compile(
    r"entry[\s-]*level|(?<![a-zа-яё])(?:junior|jr\.?|associate|freshers?|trainee|intern|graduate|стаж[её]р|джуниор)(?![a-zа-яё])|"
    r"(?<![a-z])middle(?!\s+east\b)|(?<![a-z])mid(?![a-z])|мидл",
    re.I,
)
_SENIOR = re.compile(r"(?<![a-zа-яё])(?:senior|lead|principal|staff)(?![a-zа-яё])|сеньор|ведущ", re.I)
_AUTO_HEAD = re.compile(
    r"automation|automaton|автоматизац|(?<![a-z])aqa(?![a-z])|playwright|selenium|cypress",
    re.I,
)
_MANUAL_HEAD = re.compile(r"manual|ручн", re.I)
_ONLY_RU = re.compile(
    r"только\s+рф|строго\s+рф|только из россии|кандидатов только из россии|"
    r"территори[ия]\s+рф|проживающих на территории рф",
    re.I,
)


def _body(text):
    return re.split(r"\bComments\b|## Comments", text or "", maxsplit=1)[0]


def verdict(text):
    body = _body(text)
    if not _ROLE.search(body):
        return "skip"
    if _SEEK.search(body):
        return "seek"
    if _HIRE.search(body):
        return "hire"
    return "skip"


def level_block(text):
    body = _body(text)
    return bool(_JUNIOR.search(body) and not _SENIOR.search(body))


def auto_block(text):
    head = _body(text)[:280]
    return bool(_AUTO_HEAD.search(head) and not _MANUAL_HEAD.search(head))


def accept_post(text):
    if verdict(text) != "hire":
        return False
    body = _body(text)
    if _CLOSED.search(body):
        return False
    if _ONLY_RU.search(body):
        return False
    head = body[:280]
    if _AUTO_HEAD.search(head) and not _MANUAL_HEAD.search(head):
        return False
    if _JUNIOR.search(body) and not _SENIOR.search(body):
        return False
    return True


def check():
    failed = []
    for expected, text in CASES:
        got = verdict(text)
        if got != expected:
            failed.append({"expected": expected, "got": got, "text": text})
    if accept_post("HIRING: ENTRY-LEVEL QA ENGINEERS (2023-2025 GRADUATES)"):
        failed.append({"expected": False, "text": "entry-level"})
    if accept_post("We are hiring a Jr Software Tester in Kochi"):
        failed.append({"expected": False, "text": "jr"})
    if not accept_post("We're hiring a Senior QA Engineer to join our team"):
        failed.append({"expected": True, "text": "senior"})
    if accept_post("Ищем Middle QA в команду"):
        failed.append({"expected": False, "text": "middle"})
    if not accept_post("We're hiring a Middle/Senior QA Engineer"):
        failed.append({"expected": True, "text": "middle-senior"})
    if not accept_post("We're hiring a QA Engineer in the Middle East"):
        failed.append({"expected": True, "text": "middle-east"})
    if accept_post("Hiring: QA Lead – API / Playwright"):
        failed.append({"expected": False, "text": "playwright-title"})
    if not accept_post("We're hiring a Manual QA. Playwright is a plus."):
        failed.append({"expected": True, "text": "playwright-plus"})
    if not accept_post("Were Hiring: Application Tester (QA Tester). Work Location: Remote"):
        failed.append({"expected": True, "text": "were-hiring"})
    return failed
