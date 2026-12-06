import re

from scout.hiring import _HIRE


_SEEKER = re.compile(
    r"looking for (?:new )?opportunities|open to work|#opentowork|"
    r"my (?:talented )?friend|help (?:her|him|them) land|"
    r"reach out to (?:her|him)|land her next|land his next|"
    r"i(?:'m| am|’m) looking for (?:a |an )?(?:new )?(?:role|job|position)|"
    r"ищу работу|шукаю роботу|в поиске работы|в поисках работы|"
    r"досвід у qa буде плюсом|опыт в qa будет плюсом|"
    r"qa experience (?:is|will be) (?:a |an )?plus|"
    r"experience in qa is (?:a plus|not required|optional)",
    re.I,
)
_QA_TITLE = re.compile(
    r"\bqa\s*(?:/|\||-)\s*qa\s+manual\b|"
    r"\b(?:manual\s+)?qa\s+(?:engineer|analyst|tester|specialist|lead)\b|"
    r"\bqa\s+manual\b|"
    r"\blead\s+qa\b|"
    r"\bmanual\s+qa\b|"
    r"\bsenior\s+qa\b|"
    r"\b(?:ищем|шукаємо)\s+(?:senior\s+|lead\s+|middle\s+)?qa\b|"
    r"\bqa[-\s]?инженер\w*|"
    r"\bfull[-\s]?stack\s+qa\b|"
    r"\bquality assurance\s+(?:engineer|analyst|tester|specialist|lead)\b|"
    r"\b(?:software |game |manual |qa )tester\b|"
    r"тестировщик\w*|тестувальник\w*|"
    r"#manualqa|#qaengineer|#qatester|#qualityassurance|(?<![a-z0-9])#qa\b",
    re.I,
)
_STORY = re.compile(
    r"меня зовут|my name is|"
    r"моего клиента|моя клиентка|мой кандидат|my client|"
    r"кандидат претендовал|"
    r"собеседовал[аио]|interviewed my|"
    r"дала (?:ему|ей) оффер|дал (?:ему|ей) оффер|got (?:him|her) an offer|"
    r"\bя\s+(?:работал|работала|был|была)\b|"
    r"последние .{0,40}?(?:год|года|лет)\s+работал|"
    r"i(?:'m| am) an? (?:senior |manual |lead )?qa\b|"
    r"i worked as",
    re.I,
)
_OTHER_TITLE = re.compile(
    r"delivery manager|project\s*&\s*delivery|product manager|"
    r"technical product manager|red-team|benchmark specialist|"
    r"\bdeveloper\b|software engineer|data scientist|devops engineer|"
    r"quality manager|head of department|director qa operations",
    re.I,
)


def classify(text):
    body = text or ""
    if _SEEKER.search(body):
        return "seeker"
    if _STORY.search(body) and not _HIRE.search(body):
        return "not-vacancy"
    qa = _QA_TITLE.search(body)
    other = _OTHER_TITLE.search(body)
    if other and not qa:
        return "not-qa-role"
    if not qa:
        return "not-qa-role"
    if _HIRE.search(body) or len(body) < 500:
        return ""
    return "not-qa-role"


def check():
    failed = []
    cases = (
        ("seeker", "My talented friend is currently looking for new opportunities in Germany. Full-time roles in Software Quality. If your team has any open positions, help her land her next role."),
        ("not-qa-role", "Hypemasters is looking for a Project & Delivery Manager to join our remote team. Strong understanding of QA processes. Fully remote."),
        ("not-qa-role", "We are hiring Senior Product Manager and Senior Technical Product Manager (QA/UAT, Elasticsearch). All roles are remote."),
        ("not-qa-role", "NOW HIRING | AI BENCHMARK & RED-TEAMING SPECIALIST. Experience in red-teaming or technical QA. Remote."),
        ("", "QA Analyst/QA Manual with Trade lifecycle. Remote Poland. Remote Ukraine."),
        ("", "We're recruiting for a QA Specialist to join the Quality team at MedPharm in Guildford."),
        ("", "We're hiring a Manual QA Engineer, fully remote."),
        ("", "#hiring a new Senior QA ERP-USA-remote in United States."),
        ("", "We're currently looking for a Senior QA Engineer, fully remote."),
        ("", "#hiring #manualqa"),
        ("not-qa-role", "WE'RE HIRING: SENIOR QUALITY MANAGER at the Lembah Beringin Plant. Quality Assurance (QA) and Quality Control."),
        ("not-vacancy", "¡Hola! Меня зовут Игорь, я QA Engineer, 9 лет в тестировании. Последние два года работал в Xsolla. Я был там единственным тестировщиком."),
        ("not-vacancy", "Пока одна компания пять раз собеседовала моего клиента, другая дала ему оффер. Кандидат претендовал на QA Lead."),
        ("", "Меня зовут Анна. Ищем QA Engineer, fully remote."),
        ("", "QA-инженеры, кто хочет на Кипр? Ищем senior full-stack QA, релокация в Лимассол."),
        ("", "Мы в поиске QA Engineer, remote."),
        ("", "Ищу к себе в команду тестировщика, remote."),
        ("", "Хотим к себе Manual QA, hybrid Warsaw."),
        ("", "Ми в пошуку тестувальника, віддалено."),
    )
    for expected, text in cases:
        got = classify(text)
        if got != expected:
            failed.append({"expected": expected, "got": got, "text": text[:80]})
    return failed
