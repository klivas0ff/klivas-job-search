"""Second screen of a vacancy (rules QA_vacancy_filter_rules v1.0). Target: permanent remote work from Warsaw.

Context first, keyword second: a sentence is judged together with the section it stands in, so "nice to have" never
turns into a requirement and a blocker in Benefits or the footer is not lost. Every RED carries its quote.
Verdicts: RED (proven blocker), LIKELY (probably locked to another country), YELLOW (not enough to decide),
GREEN (no blocker and the text lets the work be done from Poland).
"""

from __future__ import annotations

import re

from claude_scout.policy import geo

I = re.I
ASIA_SCRIPT = re.compile(r"[\u0e00-\u0e7f\u3040-\u30ff\u4e00-\u9fff\uac00-\ud7af\u0900-\u097f]")

# ---------------------------------------------------------------- sections
OPTIONAL_HEAD = re.compile(r"^\W*(?:nice[- ]to[- ]haves?|good[- ]to[- ]haves?|preferred(?: qualifications| skills| experience)?|desirable|desired|bonus(?: points| skills)?|pluses?|(?:it(?:'|’)s |will be |would be )?(?:a |an )?(?:big |huge |great )?(?:plus|advantage)(?: if.*)?|what will make you stand out|extra points|extra credit|(?:additional |other )preferred(?: skills| qualifications)?|(?:the )?points that make you stand out|(?:ways|how) to stand out|it will be (?:considered )?(?:as )?(?:a )?plus|ideally,? you|even better if|(?:it(?:\'|’)?s |would be )?(?:great|nice) if|advantageous|mile widziane|dodatkowym atutem|dodatkowe atuty|будет (?:плюсом|преимуществом)|буде (?:плюсом|перевагою))(?![a-z]).{0,40}$", I)
PLAIN_HEAD = re.compile(r"^\W*(?:requirements?|required|must[- ]haves?|qualifications|what (?:you(?:'|’)?ll|you will|we(?:'|’)?re|we are|you) .{0,40}|responsibilities|your (?:role|tasks|responsibilities|profile)|about .{0,40}|benefits|we offer|what we offer|skills(?: and experience)?|experience|perks|the role|job description|key duties)\W*$", I)
OPTIONAL = re.compile(r"nice[- ]to[- ]have|good[- ]to[- ]have|\bpreferred\b|\bpreferably\b|desirable|beneficial|advantage(?:ous)?\b|\bbonus\b|\boptional\b|not (?:strictly )?required|not (?:a )?mandatory|not essential|(?:is|be|as|considered) (?:a |an )?(?:strong |big |huge |definite )?plus\b|\(plus\)|a plus\b|willing(?:ness)? to (?:learn|grow|develop)|(?:eager|keen|desire|interest(?:ed)?) (?:to|in) learn|would be (?:great|nice)|we(?:'|’)?ll (?:support|help|teach)|you(?:'|’)?ll (?:learn|grow)|grow your automation|(?:help you )?grow your skills", I)


def lines_with_mode(text: str):
    """(sentence, optional_section) for every sentence; a bullet keeps the mode of the header above it."""
    optional = False
    for raw in re.split(r"[\n\r]+|•|●|▪|◦|✔️|✅", text):
        line = " ".join(raw.split()).strip(" -*·\t")
        if not line:
            continue
        if len(line) <= 70 and OPTIONAL_HEAD.match(line):
            optional = True
            continue
        if len(line) <= 70 and PLAIN_HEAD.match(line):
            optional = False
            continue
        for s in re.split(r"(?<=[.!?;])\s+(?=[A-Z0-9(])", line):
            yield s, optional


# ---------------------------------------------------------------- geography
POLAND = re.compile(r"\bpoland\b|\bpolska\b|\bwarsaw\b|\bwarszawa\b|\bkrak[oó]w\b|\bwroc[lł]aw\b|\bgda[nń]sk\b|\bpozna[nń]\b|\b[lł][oó]d[zź]\b|\bkatowice\b|, PL\b", I)
EUROPE = re.compile(r"\beurope(?:an union)?\b|\bEU\b|\bEEA\b|\bEMEA\b|\bCEE\b|central (?:and eastern )?europe", re.I)
EUROPE_RX = re.compile(r"(?i:\beurope\b|\beuropean union\b|\bemea\b|\bcee\b|central and eastern europe)|\bEU\b|\bEEA\b")
ANYWHERE = re.compile(r"(?:work|working|candidates?|hire|hiring|apply)[^.]{0,60}\b(?:from )?anywhere(?!\s+(?:with)?in\s+(?!the world\b))(?: in the world)?\b|\bany location\b|\bfrom any (?:country|location)\b|\bremote[- ]?(?:\(|-|–|,)? ?(?:worldwide|anywhere|global)\b|\bworldwide remote\b", I)
EXCEPT_PL = re.compile(r"(?:except|excluding|outside of)[^.]{0,80}\bpoland\b", I)
LOCKS = [
    # Nuvolar, 2026-12-04: "work fully remotely from anywhere in Spain" is a lock, not "anywhere"
    ("GEO_EXPLICIT_DENY", re.compile(r"(?i:\bfrom anywhere (?:with)?in )(?:the )?(?P<where>[A-Z][A-Za-z .,&/]{1,60})")),
    ("GEO_EXPLICIT_DENY", re.compile(r"\b(?:work(?:ing)? remotely|remote(?:ly)?(?: work| working| role| position| opportunity)?(?: is)?(?: available)?|fully remote)\s+(?:with)?(?:in|from|within|across)\s+(?:the )?(?P<where>[A-Z][A-Za-z .,&/]{1,60})", 0)),
    ("GEO_RESIDENCY", re.compile(r"(?i:\b(?:must|required to|need(?:s)? to|should)\s+(?:be (?:based|located|resident)|reside|live|relocate)\s+(?:in|within|to)\s+)(?:the )?(?P<where>[A-Z][A-Za-z .,&/]{1,60})")),
    ("GEO_RESIDENCY", re.compile(r"(?i:\b(?:candidates?|applicants?)\s+(?:must\s+)?(?:be\s+)?(?:currently\s+)?(?:based|located|residing|resident)\s+(?:in|within)\s+)(?:the )?(?P<where>[A-Z][A-Za-z .,&/]{1,60})")),
    ("GEO_RESIDENCY", re.compile(r"(?i:\baccommodation in\s+)(?P<where>[A-Z][A-Za-z .]{2,40})")),
    ("GEO_RESIDENCY", re.compile(r"(?i:\b(?:you(?:'|’)?re |you are )?(?:currently )?(?:located|based|residing) in\s+)(?:the )?(?P<where>[A-Z][A-Za-z .,&/]{1,60})(?i:\s+(?:is required|only))")),
    ("GEO_WORK_AUTH", re.compile(r"(?i:\b(?:right to work|(?:legally )?(?:authori[sz]ed|eligible|permitted) to work|work (?:authori[sz]ation|permit)(?: required)?)\s+(?:in|for)\s+)(?:the )?(?P<where>[A-Z][A-Za-z .,&/]{1,60})")),
    ("GEO_EXPLICIT_DENY", re.compile(r"(?P<where>\b(?:US|U\.S\.|USA|United States|Canada|UK|United Kingdom|India|Philippines|Singapore|Australia|Germany|Netherlands|Spain|Romania|Portugal|Israel|Turkey|Brazil|Mexico|LATAM|APAC)\b)(?i:[- ](?:based )?(?:candidates |residents |applicants )?only\b)")),
    # "THIS POSITION IS FOR <country> BASED ONLY", often all capitals
    ("GEO_RESIDENCY", re.compile(r"(?i:\b(?:position|role|job) is (?:for|open to) )(?:(?i:the) )?(?P<where>[A-Za-z][A-Za-z .]{1,40}?)(?i:[- ]based(?: candidates| residents)? only\b)")),
    ("GEO_CLOSED_LIST", re.compile(r"(?i:\b(?:remote only in|only (?:hire|hiring|consider\w*) (?:candidates )?(?:in|from)|(?:eligible|approved) (?:states|locations)|(?:available|open) (?:only )?in the following states|residents of the following states)\b)(?P<where>.{2,120})")),
]
OUT_WORDS = re.compile(r"united states|\bUSA?\b|\bU\.S\.|canad|united kingdom|\bUK\b|india\b|philippines|singapore|australia|new zealand|turkey|t[uü]rkiye|istanbul|israel|emirates|\bUAE\b|dubai|brazil|mexico|argentina|colombia|latam|apac|\bDC\b|\bFL\b|\bGA\b|\bMD\b|\bTX\b|\bVA\b|germany|netherlands|spain|portugal|romania|france|italy|sweden|norway|denmark|finland|ireland|switzerland|austria|belgium|bulgaria|greece|cyprus|malta|serbia|hungary|czech|lithuania|latvia|estonia|ukraine", I)
NON_PL_PLACE = re.compile(r"[A-Za-z]{3,}")
OFFICE_WORD = re.compile(r"\bhybrid\b|\bon[- ]?site\b|\bin[- ]office\b|office[- ]based|(?:position|role|job) is based (?:at|in) (?:our|the) [\w .-]{0,40}?office\b|(?:\d|one|two|three|four|five)\s*(?:-\s*\d\s*)?days?\s*(?:a|per|each)\s*week\s*(?:in|at|from)?\s*(?:the |our )?office|days? (?:in|at) (?:the|our) office|return to office|\bfield[- ]based\b", I)
OFFICE_SOFT = re.compile(r"hybrid (?:projects?|power|plants?|energy|solutions?|systems?|approach|environments?|infrastructure|team|test|framework)|optional|if you (?:want|like|prefer)|office available|available (?:for|if)|hybrid (?:delivery|methodolog|cloud|app)|or remote|remote or|coffee chat|off-?site|retreat", I)
REMOTE_FULL = re.compile(r"\b(?:fully|100%|completely) remote\b|\bremote[- ]first\b|\bwork from home\b|\bfully distributed\b", I)

# ---------------------------------------------------------------- automation
TOOLS = r"selenium|webdriver(?:io)?|cypress|playwright|puppeteer|testcafe|nightwatch|\bUFT\b|\bQTP\b|ranorex|testcomplete|katalon|robot framework|appium|espresso|xcuitest|uiautomator|detox|maestro|rest[- ]?assured|karate|pytest|supertest|testng|selenide"
AUTO_NOUN = r"(?:test(?:ing)? automation|automation(?: testing| tests?| scripts?| frameworks?| suites?| experience| engineering)?\b|automated (?:tests?|testing|test (?:scripts?|cases|suites?)|regression|checks)|" + TOOLS + r")"
AUTO_BUILD = re.compile(r"\bwrit(?:e|ing) automation\b(?! engineers?| teams?)|\bautomation\b[^.]{0,30}\bskills and experience\b|\b(?:build|building|develop(?:ing)?|writ(?:e|ing)|creat(?:e|ing)|design(?:ing)?|implement(?:ing)?|maintain(?:ing)?|architect(?:ing)?|refactor(?:ing)?|extend(?:ing)?|own(?:ing)?|automat(?:e|ing))\b[^.]{0,70}?(?:automated (?:tests?|test|regression|checks|suites?)|(?:test )?automation (?:framework|scripts?|suites?|code|solutions?|infrastructure|coverage)|test automation\b|(?:api|ui|e2e|end[- ]to[- ]end|regression) (?:tests? )?(?:automation|scripts)|automate (?:test|regression))|\bautomat(?:e|ing) (?:the )?(?:(?:manual|existing|regression) )?(?:test cases|tests)\b|\bwrit(?:e|ing) (?:[\w-]+ )?tests\b[^.]{0,110}?\b(?:" + TOOLS + r")\b", I)
AUTO_REQUIRE = re.compile(r"(?:\b\d+\s*\+?\s*(?:years?|yrs?)|\bhands[- ]?on\b|\bproven\b|\bstrong\b|\bsolid\b|\bextensive\b|\bpractical\b|\bcommercial\b|\bexperience(?:d)?\b|\bproficien\w+|\bexpertise\b|\bdeep knowledge\b|\bmust\b|\brequired\b)[^.]{0,110}?" + AUTO_NOUN + r"|manual and automat(?:ion|ed) (?:testing|experience)", I)
# GFT Mobile QA, 2026-12-03: required automation written only in Polish
AUTO_PL = re.compile(r"do[sś]wiadczeni\w*[^.]{0,40}\bautomatyzac\w+(?: test\w*)?|(?:tworzenie|rozwijanie|pisanie)[^.]{0,50}test[oó]w automatycznych|automatyzacj\w+ test[oó]w aplikacji", I)
PL_OPTIONAL = re.compile(r"mile widzian|dodatkowym atutem|b[eę]dzie atutem|\bplusem\b|плюсом|перевагою|преимуществом|желательно|бажано", I)
# Boosters, 2026-12-04: required automation written only in Ukrainian or Russian
AUTO_CYR = re.compile(r"(?i:\b(?:розробляти|розроблення|писати|написання|створювати|створення|підтримувати|розширювати|разрабатывать|разработка|писать|написание|создавать|поддерживать|расширять)\b[^.\n]{0,80}\b(?:автоматизован\w+ тест\w*|автотест\w*|автоматизированн\w+ тест\w*))")
AUTO_COORD = re.compile(r"^(?:you(?:'|’)?ll |you will )?(?:collaborat\w+|work(?:ing)? (?:closely )?with|partner\w*|oversee\w*|coordinat\w+|support\w*|review\w*|identify\w*|help\w* identify|run(?:ning)?|execut\w+|monitor\w*|analy[sz]\w+ (?:the )?results)\b", I)
# "automation" that is not a demand on the candidate's own test automation
AUTO_OTHER = re.compile(r"(?<!test )\b(?:AI(?:/ML)?|intelligent|marketing|creative|process|workflow|office|business)[- ]automation\b|\bautomation and testing tooling\b|\bautomation opportunit\w+|\bQA and automation tasks\b", I)
AUTO_FAMILIAR = re.compile(r"^\W*(?:you (?:are|have) )?(?:a )?(?:basic|some|general|familiar\w*|understanding|knowledge|awareness|exposure)\b", I)
AUTO_FAMILIAR_MORE = re.compile(r"hands[- ]?on|strong|\d+\s*\+?\s*(?:years|yrs)|\band\b[^.]{0,20}\b(?:experience|building|developing|writing)\b", I)
AUTO_EXPOSURE = re.compile(r"\b(?:exposure|familiar\w*|awareness|understanding)\b[^.;,]{0,25}?" + AUTO_NOUN, I)
AUTO_TEAMWORK = re.compile(r"^[^.]{0,60}?\b(?:collaborat\w+|work(?:ing)? (?:closely )?with|partner\w*|coordinat\w+)\b[^.]{0,80}?\b(?:automation(?: engineers?| teams?)?\b(?= to identify| engineers?| teams?)|SDETs?\b)|^automation collaboration\b|\broute\w* them to developers\b|\bcontribut\w+ ideas\b", I)
AUTO_ALTERNATIVE = re.compile(
    r"\b(?:testing|QA|quality (?:assurance|engineering))\b[^.;()]{0,60}?(?:,\s*|\bor\s+)(?:(?:test(?:ing)?|QA) automation)\b[^.;]{0,100}?\bor (?:a )?(?:related|similar|equivalent)"
    r"|\b(?:testing|QA|quality (?:assurance|engineering))\s+or\s+(?:test(?:ing)?|QA) automation\b"
    r"|\b(?:postman|swagger|insomnia)\b[^.;]{0,60}?\bor existing automated tests\b"
    r"|\bAI\b[^.;]{0,160}?\bor test automation support\b", I)
AUTO_LIGHT = re.compile(
    r"\bwhere (?:needed|applicable|required|relevant)\b|\bif (?:required|needed)\b"
    r"|\bbuilding, implementing,? or guiding\b|\bwhether through\b[^.]{0,120}?\bcollaboration\b"
    r"|\bcollaborat\w+ with developers to (?:establish|maintain)\b"
    r"|\b(?:execut|run)\w* and maintain\w*\b[^.]{0,110}?\busing existing\b", I)
AUTO_EXISTING = re.compile(r"\b(?:maintain|support|execut|run|monitor)\w*\b[^.]{0,50}?\bexisting\b[^.]{0,30}?\bautomat", I)
AUTO_MAKES = re.compile(r"\b(?:extend|build|develop|creat|writ|design|refactor|migrat|enhanc|expand|improv)(?:e|es|ing|s)?\b", I)
AUTO_ADDS = re.compile(r"\b(?:build|develop|creat|enhanc|extend|expand|refactor)(?:e|es|ing|s)?\b", I)
OPTIONAL_DETAIL = re.compile(r"\bpreferably (?:in|with|using) [\w+#./]+|\((?!(?:preferred|desired|optional|nice))[^()]{1,30}?\b(?:is )?preferred\)", I)
RANK = {"A0": 0, "A1": 1, "A2": 2, "A4": 3, "A3": 4, "A5": 5, "A6": 6}


AUTO_NEGATED = re.compile(r"testing automations?,? (?:workflow|power)|power automate|(?:industrial|building|marine|process|retail) automation|automation (?:experience )?(?:is )?not (?:required|needed|necessary)|no automation|manual (?:or|and/or) automat|without automation", I)
AUTO_WEAK = re.compile(r"\b(?:basic|familiar\w*|exposure|awareness|understanding|knowledge of|interest)\b", I)
AUTO_RUN = re.compile(r"\b(?:run|execute|monitor|support|troubleshoot)\w*\b[^.]{0,60}(?:existing )?automated", I)
AUTO_TITLE = re.compile(r"\bSDET\b|software development engineer in test|\bautomation (?:qa|test|engineer|lead|tester)|(?:qa|test|quality) automation|\bAQA\b|automation[- ]first", I)
ONE_YEAR = re.compile(r"\b(?:1|one)\s*\+?\s*(?:year|yr)\b", I)

# ---------------------------------------------------------------- language, domain, level
LANGS = r"german|deutsch|polish(?! skills? (?:is|are) (?:a )?plus)|french|dutch|spanish|italian|portuguese|swedish|norwegian|danish|finnish|hebrew|japanese|romanian|czech|hungarian|greek|lithuanian|turkish|arabic|mandarin|korean|thai"
LANG_REQ = re.compile(r"(?:fluen\w+|native|proficien\w+|\bC[12]\b|\bB2\b|business[- ]level|excellent|very good|strong)[^.]{0,50}\b(" + LANGS + r")\b|\b(" + LANGS + r")\b[^.]{0,30}(?:\bC[12]\b|\bB2\b|fluen\w+|native|required|mandatory|is a must)", I)
LANG_REQ_DE = re.compile(r"(?:sehr gute?[nrs]?|gute[nrs]?|flie(?:ß|ss)end\w*|verhandlungssicher\w*)\s+(?:[\wäöüß]+\s+){0,3}?(deutsch)(?:kenntnisse|-|\b)", I)
OPTIONAL_DE = re.compile(r"wünschenswert|von vorteil|idealerweise|ein plus", I)
POLISH_NAILS = re.compile(r"polish(?:ing)? (?:the|our|your|up)", I)
NOT_SOFTWARE = re.compile(r"\bQHSE\b|\bHSE\b|\bOSHA\b|calipers?\b|physical inspections?|\bGMP\b|\bGxP\b|ISO\s*13485|\bIVD\b|\bFDA\b|clinical quality|dental billing|\bZMV\b|\bAML\b[^.]{0,60}(?:control|testing|operations)|internal controls testing|supplier (?:quality|audits?)|manufacturing (?:quality|line|process)|food safety|ISO\s*(?:9001\s*,\s*)?22000|pharmaceutical|batch records?|welding|machining|HVAC|site inspections?|medical records|electronic schematics|mechanical drawings|assembled (?:products|modules)|petroleum|gas networks?|propulsion|wind tunnel|test instrumentation", I)
SOFTWARE = re.compile(r"software|web (?:app|application)|mobile app|\bAPI\b|test cases?|regression|\bJira\b|\bSQL\b|front[- ]?end|back[- ]?end|\bUI\b", I)
JUNIOR = re.compile(r"\bjunior\b|\bintern(?:ship)?\b|\btrainee\b|\bstage\b|stagiair|werkstudent|praktikant|est[aá]gio|\bgraduate\b|entry[- ]level|\bapprentice", I)
LOW_YEARS = re.compile(r"\b(?:1\s*[-–]\s*3|2\s*[-–]\s*4|0\s*[-–]\s*2|1\s*[-–]\s*2)\s*years?|\b(?:associate|middle|medior|mid[- ]level)\b(?![- ]east)", I)


def _outside(where: str) -> bool:
    """A named place that does not take Poland in."""
    return bool(OUT_WORDS.search(where)) and not POLAND.search(where) and not EUROPE_RX.search(where)


def _clause(s: str, optional: bool) -> str:
    """Automation category of one clause that mentions automation."""
    # "strong programming skills, preferably in Python, and experience building ...": only the language is optional
    if optional or OPTIONAL.search(OPTIONAL_DETAIL.sub(" ", s)):
        return "A1"
    if AUTO_FAMILIAR.search(s) and not AUTO_FAMILIAR_MORE.search(s):
        return "A4"
    if AUTO_TEAMWORK.search(s) or AUTO_ALTERNATIVE.search(s):
        return "A2"
    if (AUTO_LIGHT.search(s) and not re.search(r"\bintegrat", s, I) and not AUTO_ADDS.search(s.replace("building, implementing", ""))) or (AUTO_EXISTING.search(s) and not AUTO_MAKES.search(s)):
        return "A3"
    if AUTO_COORD.search(s) and not re.search(r"\b(?:and|then)\s+(?:build|develop|write|implement|maintain)\b", s, I):
        return "A3" if AUTO_RUN.search(s) else "A2"
    if AUTO_BUILD.search(s):
        return "A6"
    if AUTO_REQUIRE.search(s):
        if AUTO_EXPOSURE.search(s):
            return "A4"
        return "A4" if AUTO_WEAK.search(s) and not re.search(r"hands[- ]?on|proven|strong|extensive|\d+\s*\+?\s*(?:years|yrs)", s, I) else "A5"
    return "A2"


def automation(title: str, text: str) -> tuple[str, str]:
    """(category A0..A6 of rules section 5.1, the quote that decided it)."""
    if AUTO_TITLE.search(title or ""):
        return "A6", title
    category, quote = "A0", ""
    sentences = list(lines_with_mode(text))
    for s, optional in sentences:
        for part in s.split(";"):
            clean = AUTO_OTHER.sub(" ", part)
            if not re.search(AUTO_NOUN + r"|automate", clean, I) or AUTO_NEGATED.search(part):
                continue
            found = _clause(clean, optional)
            if RANK[found] > RANK[category]:
                category, quote = found, s
    for s, optional in sentences:
        if category not in ("A5", "A6") and not optional and (AUTO_PL.search(s) or AUTO_CYR.search(s)) and not PL_OPTIONAL.search(s):
            category, quote = "A6", s
    return category, quote


def screen(title: str, place: str, text: str, workplace: str = "") -> dict:
    reasons: list[tuple[str, str]] = []
    notes: list[tuple[str, str]] = []
    place = place or ""
    whole = f"{title}\n{place}\n{text}"
    sentences = list(lines_with_mode(text))

    if len(ASIA_SCRIPT.findall(text)) >= 15:
        m = ASIA_SCRIPT.search(text)
        reasons.append(("GEO_EXPLICIT_DENY", "posting written for an Asian market: " + text[m.start():m.start() + 80]))

    allowed_quote = ""
    for s, _ in sentences:
        if EXCEPT_PL.search(s):
            reasons.append(("GEO_EXPLICIT_DENY", s))
        # Pearl, 2026-12-03: "candidates from around the world ... startups in the US and EU" says nothing about the job
        if not allowed_quote and not re.search(r"\bstartups\b|\bour clients\b|\bfounders\b", s, I) and (ANYWHERE.search(s) or (POLAND.search(s) and re.search(r"remote|based|located|candidates|hiring|anywhere", s, I))
                                  or (EUROPE_RX.search(s) and re.search(r"remote|anywhere|candidates|hir(?:e|ing) |work from|based", s, I))):
            allowed_quote = s
        for code, rx in LOCKS:
            m = rx.search(s)
            if m and _outside(m.group("where")[:120]) and not ANYWHERE.search(s):
                reasons.append((code, s))
    place_pl = bool(POLAND.search(place))
    place_eu = bool(EUROPE_RX.search(place) or re.search(r"worldwide|anywhere|global", place, I))
    remote_full = bool(REMOTE_FULL.search(text) or workplace == "remote" or re.search(r"\bremote\b", place, I))

    office_quote = ""
    for s, _ in sentences:
        if OFFICE_WORD.search(s) and not OFFICE_SOFT.search(s):
            office_quote = s
            break
    office = bool(office_quote) or workplace in ("hybrid", "onsite") or bool(re.search(r"hybrid|on[- ]?site", place, I))
    foreign_place = bool(place and not place_pl and not place_eu and NON_PL_PLACE.search(re.sub(r"(?i)\b(?:remote|hybrid|on-?site|job|office)\b", "", place)))
    if office and foreign_place and not (allowed_quote and POLAND.search(allowed_quote)):
        reasons.append(("OFFICE_REQUIRED", f"{place}; {office_quote or workplace}"))
    poland = None
    if place_pl or (allowed_quote and (POLAND.search(allowed_quote) or ANYWHERE.search(allowed_quote))):
        poland = True
    elif allowed_quote or place_eu:
        poland = True
    likely = foreign_place and poland is None and remote_full and not office

    category, auto_quote = automation(title, text)
    if category in ("A5", "A6"):
        reasons.append(("AUTO_CODING_REQUIRED" if category == "A6" else "AUTO_HANDS_ON_REQUIRED", auto_quote))
        if ONE_YEAR.search(auto_quote):
            notes.append(("AUTO_ONE_YEAR", auto_quote))
    elif category == "A3":
        notes.append(("AUTO_SUPPORT_UNCLEAR", auto_quote))

    for s, optional in sentences:
        m = LANG_REQ.search(s) or (None if OPTIONAL_DE.search(s) else LANG_REQ_DE.search(s))
        if m and not optional and not OPTIONAL.search(s) and not POLISH_NAILS.search(s) and "english" not in (next((g for g in m.groups() if g), "")).lower():
            reasons.append(("LANGUAGE_REQUIRED", s))
            break
    domain = NOT_SOFTWARE.search(whole)
    if domain and len(SOFTWARE.findall(whole)) < 4:
        reasons.append(("DOMAIN_MISMATCH", text[max(0, domain.start() - 60): domain.end() + 60].replace("\n", " ")))
    if JUNIOR.search(title):
        reasons.append(("LEVEL_JUNIOR", title))
    elif m := LOW_YEARS.search(whole):
        notes.append(("OVERQUALIFIED", whole[max(0, m.start() - 40): m.end() + 40].replace("\n", " ")))

    if reasons:
        verdict = "RED"
    elif len(text) < 200:
        verdict, notes = "YELLOW", notes + [("NO_FULL_TEXT", "")]
    elif likely:
        verdict, notes = "LIKELY", notes + [("GEO_LIKELY_RESTRICTED", place)]
    elif poland and not (office and not place_pl) and category not in ("A3",):
        verdict = "GREEN"
    else:
        verdict = "YELLOW"
        if poland is None:
            notes.append(("GEO_UNKNOWN", place))
        if office:
            notes.append(("OFFICE_UNKNOWN" if not office_quote else "OFFICE_REQUIRED_CHECK", office_quote or workplace))
    return {"verdict": verdict, "poland": poland, "office": office, "automation": category,
            "reasons": [(c, q[:260]) for c, q in reasons], "notes": [(c, q[:200]) for c, q in notes],
            "allowed": allowed_quote[:200]}
