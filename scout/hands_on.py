import re


_HANDS = re.compile(r"hands[\s-]*on", re.I)
_NEXT = re.compile(
    r"manual|exploratory|functional|ручн|тестирован|"
    r"automat|автоматизац|playwright|selenium|cypress|pytest|appium|webdriver|javascript",
    re.I,
)
_MANUAL_WORD = {"manual", "exploratory", "functional", "ручн", "тестирован"}
_STRONG = re.compile(r"\bstrong\b", re.I)
_STRONG_SKILL = re.compile(
    r"automat|автоматизац|playwright|selenium|cypress|pytest|appium|webdriver|"
    r"python\s+programming|\bpandas\b|\bjupyter\b",
    re.I,
)


def sentences(text):
    chunks = re.split(r"\n+|(?<=[.!?])\s+|(?<=[.!?])(?=[A-ZА-Я])|[•●▪◦]", text or "")
    return [chunk.strip() for chunk in chunks if chunk.strip()]


def _strong_tied(sentence):
    for match in _STRONG.finditer(sentence):
        window = sentence[match.end():match.end() + 160]
        found = _STRONG_SKILL.search(window)
        if not found:
            continue
        gap = window[:found.start()]
        if re.search(r"manual|exploratory|ручн", gap, re.I):
            continue
        return True
    return False


def _tied(sentence):
    if re.search(r"hands[\s-]*on\s+testing\b", sentence, re.I):
        return False
    if re.search(r"manual testing|ручн\w*\s+тестир", sentence, re.I):
        return False
    if re.search(
        r"hands[\s-]*on\s+experience\s+(?:using|with)\s+(?:AI\b|Claude|Cursor|ChatGPT|MCP)",
        sentence,
        re.I,
    ):
        return False
    for match in _HANDS.finditer(sentence):
        window = sentence[match.end():match.end() + 110]
        if re.search(r"\b(?:AI tools?|Claude|Cursor|ChatGPT|MCP)\b", window, re.I):
            continue
        found = _NEXT.search(window)
        if not found:
            continue
        word = found.group(0).lower()
        if word in _MANUAL_WORD or word.startswith("ручн") or word.startswith("тестирован"):
            continue
        if word.startswith("automat") or word.startswith("автоматизац") or word in {"playwright", "selenium", "cypress", "pytest", "appium", "webdriver", "javascript"}:
            return True
    return False


def hands_on_automation(text):
    for sentence in sentences(text):
        if _tied(sentence) or _strong_tied(sentence):
            return sentence
    return ""


def hands_on_html(html):
    parts = re.findall(r"<(?:li|p)\b[^>]*>(.*?)</(?:li|p)>", html or "", flags=re.I | re.S)
    if not parts:
        return hands_on_automation(html)
    for part in parts:
        plain = re.sub(r"<[^>]+>", " ", part)
        plain = re.sub(r"\s+", " ", plain)
        hit = hands_on_automation(plain)
        if hit:
            return hit
    return ""


def check():
    failed = []
    drop = (
        "Strong proficiency in Python, with hands-on experience in test automation frameworks such as PyTest or similar",
        "Hands-on experience with Playwright and Selenium",
        "We need hands-on automation on the web client.",
        "hands-on JavaScript for the test framework",
        "Must have hands-on Cypress experience",
        "6+ years of hands-on quality engineering, including scaling automation frameworks across several projects.",
        "hands-on experience designing, developing, and maintaining automated test frameworks.",
        "Hands-on experience with frontend test automation, ideally with Cypress and Playwright",
        "Strong Python programming skills, ideally with practical experience using Pandas and Jupyter Notebook for data analysis, processing, and validation.",
        "Strong experience with Playwright and Selenium.",
        "Strong proficiency in Python.\nHands-on experience in test automation frameworks such as PyTest.",
    )
    keep = (
        "Hands-on experience in manual and exploratory testing.\nAutomation with Selenium is a plus.",
        "Hands-on experience in manual testing. The team also uses Playwright.",
        "Hands-on onboarding for a manual QA role.",
        "You will get hands-on experience with the product. Knowledge of SQL is welcome.",
        "Automation is a plus. We want hands-on exploratory testing.",
        "Hands-on experience in manual testing.Automation with Selenium is a plus.",
        "The role will be approximately 50% test automation and 50% hands-on exploratory and manual testing.",
        "combining hands on testing with the technical depth of test automation and reliable delivery",
        "Strong attention to detail and strong communication skills.",
        "Strong experience in manual testing. Python is a plus.",
        "strong manual testing skills, and hands-on experience with JavaScript, TypeScript, and Playwright",
        "Hands-on experience using AI tools in your daily work (Claude Code, Cursor, ChatGPT, etc.) to generate test cases, test data and automated tests, and to analyze bugs",
        "Willingness to work in an AI-first process, where agents handle much of the routine work and QA guides and reviews them",
    )
    for text in drop:
        if not hands_on_automation(text):
            failed.append({"expected": "drop", "text": text})
    for text in keep:
        hit = hands_on_automation(text)
        if hit:
            failed.append({"expected": "keep", "text": text, "hit": hit})
    return failed
