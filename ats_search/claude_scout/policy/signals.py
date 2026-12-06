"""Deterministic signal extraction with evidence spans.

Signals are hints, not verdicts: decide.py combines them, and anything the
rules cannot settle becomes `uncertain` (later: LLM judge with verified quotes).
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field


@dataclass
class Hit:
    kind: str
    quote: str
    value: str = ""


@dataclass
class Signals:
    hits: list[Hit] = field(default_factory=list)

    def add(self, kind: str, text: str, match: re.Match, value: str = "") -> None:
        self.hits.append(Hit(kind, sentence_at(text, match.start(), match.end()), value))

    def of(self, kind: str) -> list[Hit]:
        return [h for h in self.hits if h.kind == kind]

    def has(self, kind: str) -> bool:
        return any(h.kind == kind for h in self.hits)


_SENT_END = re.compile(r"[.!?;\n•·]")


def sentence_at(text: str, start: int, end: int, limit: int = 240) -> str:
    left = start
    while left > 0 and not _SENT_END.match(text[left - 1]):
        left -= 1
    right = end
    while right < len(text) and not _SENT_END.match(text[right]):
        right += 1
    quote = " ".join(text[left:right].split())
    if len(quote) > limit:
        mid = (start - left)
        quote = " ".join(text[max(left, left + mid - limit // 2): left + mid + limit // 2].split())
    return quote


def sentences(text: str) -> list[str]:
    return [" ".join(s.split()) for s in _SENT_END.split(text or "") if s.strip()]


I = re.I

CLOSED = re.compile(
    r"no longer accepting applications|not currently accepting applications|"
    r"applications? (?:are |is )?(?:now )?closed|this (?:job|position|role) (?:is )?no longer available|"
    r"position (?:has been )?(?:closed|filled)|вакансія неактивна|вакансия закрыта", I)

# --- role family / level (title) ---
QA_TITLE = re.compile(
    r"(?<![a-z])a?qa(?![a-z])|quality assurance|(?<![a-z])tester(?![a-z])|test engineer|test analyst|"
    r"test lead|test manager|software test|quality engineer|sdet|(?:software|game|qa|manual|mobile|web|api) testing|"
    r"тестувальник|тестировщик|"
    # AI quality roles : testing of AI products, not building or labelling them
    r"ai[\s\-]+(?:quality|validation|evaluation|test)\w*|llm[\s\-]+(?:quality|evaluation|test\w*)|(?:model|ai|llm) evaluation|conversational ai tester|chatbot (?:tester|qa)", I)
NOT_QA_TITLE = re.compile(
    r"qa\s*/\s*qc|qaqc|\belectrical\b|\bstructural\b|(?<![a-z])capa(?![a-z])|file review|moderation|drive test|(?<![a-z])ndt(?![a-z])|qa\s+qc(?![a-z])|calibration|supplier quality|chromatography|accreditation|document administrator|inventory control|compliance (?:quality assurance|plan tester)|quality control|inspector|welding|piping|construction|food safety|pharma|"
    r"penetration tester|pentest|locali[sz]ation|(?<![a-z])lqa(?![a-z])|linguist|product assurance|"
    r"\bmechanical\b|\bcivil\b|manufacturing quality|reliability testing|photonics|hardware|semiconductor|"
    r"safety testing|clinical|laboratory|\blab technician|electronics|flight test|drones?|avionics|hatching|"
    r"pharma|gmp|biotech|medical device|automotive|aerospace|post market|cosmetic|kosmetyk|auditor|audit|"
    r"security tester|clinical|animal|nutrition|food|construction|building|civil engineering|"
    r"(?<![a-z])(?:python|backend|frontend|full[\s\-]?stack|java|golang) developer|research (?:software )?engineer|research scientist|benchmarking|optical|sensing|test engineer\s*[-–]\s*ground|red[\s\-]team|offensive|ai trainer|data annotat|(?<![a-z])raters?(?![a-z])|data labell?ing", I)
from claude_scout.policy.role import ACTIVE as ROLE  # noqa: E402
if not ROLE.is_qa:  # another role: the title family comes from roles/<id>.json
    QA_TITLE, NOT_QA_TITLE = ROLE.title_keep, ROLE.title_drop
# Drug-manufacturing QA that names no software product ("QA Validation Lead ... aseptic operators", 2026-12-01).
PHARMA_BODY = re.compile(r"(?<![a-z])(?:aseptic|c?gmp|sterile (?:manufactur\w*|fill\w*)|clean ?room|batch records?|pharmaceutical)", I)
SOFTWARE_PRODUCT = re.compile(r"software|(?<![a-z])(?:web|mobile|api|saas|apps?)(?![a-z])", I)
SOFTWARE_CONTEXT = re.compile(
    r"software|(?<![a-z])apps?(?![a-z])|(?<![a-z])web(?![a-z])|mobile|(?<![a-z])api(?![a-z])|saas|(?<![a-z])gam(?:e|es|ing)(?![a-z])|"
    r"frontend|backend|"
    r"test cases?|test plans?|regression|exploratory|jira|testrail|zephyr|postman|(?<![a-z])sql(?![a-z])|"
    r"selenium|playwright|cypress|(?<![a-z])bugs?(?![a-z])|defect|agile|scrum|sprint|(?<![a-z])ios(?![a-z])|android|browser|"
    r"ui/ux|user interface", I)
QA_TITLE_SOFTWARE = re.compile(r"software|(?<![a-z])qa(?![a-z]).*(?:engineer|tester|lead|analyst)|game|mobile|web|manual|tester", I)
GENERIC_QUALITY = re.compile(r"quality (?:assurance|engineer|specialist|manager)|test engineer|qa[- ]manager|qa specialist", I)
FOREIGN_JD = {
    "german": re.compile(r"(?<![a-zäöü])(?:und|wir|sie|für|mit|ihre|deine|aufgaben|anforderungen|kenntnisse|erfahrung|bieten)(?![a-zäöü])", I),
    "french": re.compile(r"(?<![a-zéèà])(?:nous|vous|avec|pour|dans|missions?|profil|expérience|équipe|télétravail|poste)(?![a-zéèà])", I),
    "spanish": re.compile(r"(?<![a-záéíóñ])(?:nosotros|ofrecemos|requisitos|experiencia|equipo|trabajo|para|con|empresa)(?![a-záéíóñ])", I),
    "italian": re.compile(r"(?<![a-zàèì])(?:siamo|offriamo|requisiti|esperienza|lavoro|nostro|della|sono)(?![a-zàèì])", I),
    "dutch": re.compile(r"(?<![a-z])(?:wij|jij|bent|ervaring|werkzaamheden|bieden|functie|onze|een)(?![a-z])", I),
    "portuguese": re.compile(r"(?<![a-zãçé])(?:você|oferecemos|requisitos|experiência|equipe|trabalho|nossa|vaga)(?![a-zãçé])", I),
    "swedish": re.compile(r"(?<![a-zåäö])(?:och|att|vi|du|som|med|är|söker|erfarenhet|tjänsten|arbetar)(?![a-zåäö])", I),
}
ENGLISH_WORDS = re.compile(r"(?<![a-z])(?:the|and|you|with|our|will|experience|team|we|for)(?![a-z])", I)
STUB = re.compile(r"open application|talent pool|talent community|general application|future opportunit|spontaneous application|"
                  r"candidature spontan|speculative application", I)
JUNIOR = re.compile(
    r"(?<![a-z])(?:junior|jr\.?|trainee|intern(?:ship)?|entry[- ]level|graduate|associate|apprentice|sta[żz]|sta[żz]yst\w*|praktykant\w*)(?![a-z])|"
    r"стаж[её]р|джуніор|джуниор|початков", I)
MIDDLE = re.compile(r"(?<![a-z])(?:middle|mid)(?![a-z])(?!\s+east)|мідл|мидл", I)
SENIOR_PLUS = re.compile(r"(?<![a-z])(?:senior|sr\.?|lead|principal|staff|head|director|manager)(?![a-z])", I)
if not ROLE.is_qa and ROLE.senior_plus:  # for a manager role "manager" is the job, not a level
    SENIOR_PLUS = ROLE.senior_plus
ENTRY_IN_TEXT = re.compile(r"entry[- ]level|start (?:your|their) career|no (?:prior )?experience (?:is )?required|recent graduates?", I)

# --- automation ---
AUTOMATION_TITLE = re.compile(
    r"automation|automated|(?<![a-z])aqa(?![a-z])|(?<![a-z])sdet(?![a-z])|software (?:development )?engineer in test|automatyzuj\w*|"
    r"test automation|автоматиз", I)
PRODUCT_AUTOMATION = re.compile(r"\b(?:marketing|industrial|building|process|workflow|office|sales) automation\b|\bpower automate\b", re.I)
MANUAL = re.compile(r"manual|exploratory|ручн|мануальн", I)
AUTOMATION_TOOLS = r"(?:selenium|playwright|cypress|pytest|appium|webdriverio|robot framework|testng|junit|rest[- ]?assured|automation frameworks?|automated tests?|test automation)"
AUTOMATION_REQUIRED = re.compile(
    r"(?:must|required|requirement|strong|proven|solid|extensive|hands-on|\d\+?\s*years?)[^.\n]{0,80}" + AUTOMATION_TOOLS + r"|"
    + AUTOMATION_TOOLS + r"[^.\n]{0,60}(?:is a must|required|mandatory)", I)
# "4+ years in QA engineering, test automation, or software testing": automation is one way in, not a demand
AUTOMATION_ALTERNATIVE = re.compile(
    r"(?:software testing|(?<![a-z])qa(?: engineering)?(?![a-z])|quality (?:assurance|engineering)|manual testing)"
    r"[^.\n]{0,60}(?:,\s*or|(?<![a-z])or)\s+test automation|test automation\s*,?\s+or\s+(?:software testing|qa(?![a-z])|quality|manual)|"
    r"(?:software testing|(?<![a-z])qa(?: engineering)?(?![a-z]))\s*,\s*test automation\s*,|"
    r"not (?:only |just )?limited to automat", I)
NICE = re.compile(r"nice to have|is a plus|would be a plus|bonus|advantage|preferred|desirable|not required", I)

# --- language (R8) ---
FOREIGN_LANGS = (
    "polish|german|french|spanish|portuguese|italian|dutch|norwegian|swedish|danish|finnish|hebrew|"
    "greek|czech|slovak|hungarian|romanian|bulgarian|turkish|arabic|japanese|korean|chinese|mandarin|"
    "cantonese|vietnamese|hindi|serbian|croatian|estonian|latvian|lithuanian|icelandic|slovenian|albanian|macedonian|bosnian|flemish"
)
LANG_REQUIRED = re.compile(
    rf"(?:(?:fluent|native|fluency|proficien\w*|business[- ]level|professional|excellent|good|strong|working|full)"
    rf"[^.\n]{{0,40}}(?<![a-z])(?:{FOREIGN_LANGS})(?![a-z])(?!\s+republic)|"
    rf"(?<![a-z])(?:{FOREIGN_LANGS})(?![a-z])(?!\s+republic)[^.\n]{{0,40}}(?:required|is a must|mandatory|essential|needed|"
    rf"fluent|native|\b[bc][12]\b)|"
    rf"(?:team|we|office)[^.\n]{{0,30}}(?:speaks?|communicates? in|working language is)[^.\n]{{0,20}}"
    rf"(?<![a-z])(?:{FOREIGN_LANGS})(?![a-z]))", I)
POLISH_WORDS = re.compile(
    r"(?<![a-ząćęłńóśźż])(?:oraz|jest|się|dla|będziesz|wymagania|doświadczenie|znajomość|oferujemy|"
    r"zakres|obowiązków|praca|zespół|mile widziane|umowa|wynagrodzenie|szukamy|poszukujemy|rekrutacja|pracę|mamy|lub|zdaln\w+)(?![a-ząćęłńóśźż])", I)

# --- workplace ---
REMOTE = re.compile(r"(?<![a-z])(?:fully |100% |full )?remote(?![a-z])(?!\s+(?:interview|colleague|teammate|desktop|debugging|control|server|device))|work from (?:home|anywhere)|wfh|"
                    r"telecommut|distributed team|віддален|удал[её]нн|zdaln", I)
# A sentence that states the arrangement outright beats an ATS "remote" flag (Air Apps, 2026-11-30, KF-4).
ONSITE_EXPLICIT = re.compile(r"\b(?:this|the|it) (?:role |position |job )?is (?:a |an )?(?:fully |100% |strictly )?"
                             r"(?:on-?site|in-office|office-based) (?:position|role|job|opportunity)|"
                             r"remote (?:work )?is not (?:available|possible|an option)|(?<![a-z])no remote (?:work|option)|"
                             r"(?<![a-z])office only|\d+ (?:днів|дней|days(?: of)?) remote (?:на|в|per|a) (?:рік|год|year)|"
                             r"\d+ remote days (?:a|per) year|remote work:\s*no(?![a-z])|"
                             r"physical presence (?:at|in) the office is (?:required|mandatory)", I)
# A language named in the title is a requirement ("Tester with Slovenian Language").
TITLE_LANGUAGE = re.compile(rf"with (?:{FOREIGN_LANGS}) language|(?<![a-z])(?:{FOREIGN_LANGS})[- ](?:speak(?:ing|er)|language)", I)
HYBRID = re.compile(r"hybrid|гібрид|гибрид|hybrydow|частково (?:працювати )?віддален|частично (?:работать )?удал[её]н|"
                    r"part(?:ially|ly) remote", I)
ONSITE = re.compile(r"on-?site(?! interview)|in[- ]office|office[- ]based|stacjonarn|в офіс|в офис", I)
INTERNATIONAL = re.compile(
    r"remote[^.\n]{0,30}(?:worldwide|anywhere|globally|international)|work from anywhere(?!\s+culture)|anywhere in the world|"
    r"(?<![a-z])emea(?![a-z])|(?:remote|work)[^.\n]{0,40}(?:europe|european union|\beu\b)|"
    r"european time ?zones?|(?<![a-z])(?:cet|cest|eet|utc\s*\+\s*[0-3]|gmt\s*\+\s*[0-3])(?![a-z])|"
    r"fully distributed|from any country|location[- ]independent", I)

# --- location lock (R2/R3) ---
LOCK_PATTERNS = [
    ("reside", re.compile(r"location\s*:\s*([^\n(]{2,40}?)\s*\(\s*only\s*\)", I)),
    ("reside", re.compile(r"(?:must|should|need to|required to)\s+(?:currently\s+)?(?:reside|live|be (?:based|located)|be physically located)\s+(?:in|within)\s+([^.,;\n]{2,60})", I)),
    ("authorization", re.compile(r"(?:authori[sz]ed|authori[sz]ation|eligible|legally (?:able|allowed))\s+to\s+work\s+in\s+(?:the\s+)?([^.,;\n]{2,40})", I)),
    ("authorization", re.compile(r"(?:no|not able to|unable to|cannot|can't|do not|does not|will not)\s+(?:offer\s+|provide\s+)?(?:visa\s+)?sponsor", I)),
    ("citizenship", re.compile(r"(?:u\.?s\.? citizen(?:ship)?|green card|permanent resident of the (?:us|united states)|citizenship (?:is )?required)", I)),
    ("clearance", re.compile(r"security clearance|(?<![a-z])(?:ts/sci|secret clearance|public trust)(?![a-z])", I)),
    ("us_benefits", re.compile(r"401\s*\(?k\)?|(?<![a-z])w-?2(?![a-z])|medical, dental,? (?:and|&) vision|(?<![a-z])pto(?![a-z])[^.\n]{0,40}(?:us|federal)|"
                                r"(?<![a-z])(?:eeo|equal employment opportunity)[^.\n]{0,60}(?:u\.?s\.?|federal)", I)),
    ("us_hours", re.compile(r"(?:est|edt|pst|pdt|cst|cdt|mst|eastern|pacific|central|mountain)\s+(?:standard\s+)?(?:time|hours|time ?zone)|"
                           r"(?<![a-z])(?:us|u\.s\.|american) (?:working |business )?hours", I)),
    ("us_states", re.compile(r"(?:remote|eligible|hire|hiring)[^.\n]{0,40}(?:in the following|in these|select|approved)\s+states", I)),
    ("onsite_presence", re.compile(r"(?:test|testing|visit|travel to|be present at|work)[^.\n]{0,40}(?:on[- ]site|in person|in-person|our (?:lab|facility|studio|warehouse|stores?))", I)),
    ("relocation", re.compile(r"relocat(?:e|ion)\s+(?:to|is required|required)|must (?:be willing to )?relocate", I)),
]

OFFICE_WEEKLY = re.compile(
    r"(?:\b[1-5]\b|one|two|three|four|1-2|2-3|3-4)\s*(?:days?|times?)\s*(?:a|per|each|/)\s*week|"
    r"(?:weekly|every week)[^.\n]{0,30}(?:office|on-?site)|"
    r"(?:office|on-?site)[^.\n]{0,30}(?:weekly|every week|\d\s*days?\s*(?:a|per)\s*week)", I)
OFFICE_MONTHLY = re.compile(
    r"(?:once|1x|one|1)\s*(?:a|per|each|every|/)\s*(?:month|quarter|year)|"
    r"(?:a few times|few times|couple of times|twice)\s*(?:a|per|each|every|/)\s*(?:quarter|year)|"
    r"(?:monthly|quarterly|annual|yearly)\s+(?:visits?|trips?|offsites?|meet-?ups?|on-?site|gatherings?)|"
    r"occasional (?:travel|visits?|office)|team offsites?", I)

OFFICE_BIWEEKLY = re.compile(
    r"(?:twice|2x|two times|2 times)\s*(?:a|per|each|/)\s*month|every (?:two|2|other) weeks?|bi-?weekly|fortnight", I)


def extract(title: str, location: str, text: str, structured: dict | None = None) -> Signals:
    s = Signals()
    structured = structured or {}
    head = f"{title}\n{location}"
    body = text or ""
    full = f"{head}\n{body}"

    if structured.get("closed"):
        s.hits.append(Hit("closed", str(structured.get("closed_text") or "closed (structured)")))
    for m in CLOSED.finditer(full):
        s.add("closed", full, m)
        break

    if m := STUB.search(title):
        s.add("stub", title, m)
    if NOT_QA_TITLE.search(title):
        m = NOT_QA_TITLE.search(title)
        s.add("not_qa", title, m)
    if not QA_TITLE.search(title):
        s.hits.append(Hit("not_qa_title", title))

    if m := JUNIOR.search(title):
        if not SENIOR_PLUS.search(title):
            s.add("junior", title, m)
    if (m := MIDDLE.search(title)) and not SENIOR_PLUS.search(title):
        s.add("middle", title, m)
    if m := ENTRY_IN_TEXT.search(body):
        s.add("entry_text", body, m)
    if m := SENIOR_PLUS.search(title):
        s.add("senior_plus", title, m)

    if m := TITLE_LANGUAGE.search(title):
        s.hits.append(Hit("language_required", title))

    manual_title = bool(MANUAL.search(title))
    manual_text = bool(MANUAL.search(body))
    if ROLE.is_qa and (m := AUTOMATION_TITLE.search(PRODUCT_AUTOMATION.sub(" ", title))) and not manual_title:
        s.add("automation_title", title, m)
    for m in (AUTOMATION_REQUIRED.finditer(body) if ROLE.is_qa else ()):
        quote = sentence_at(body, m.start(), m.end())
        if not NICE.search(quote) and not AUTOMATION_ALTERNATIVE.search(quote):
            s.hits.append(Hit("automation_required", quote))
    if manual_title or manual_text:
        s.hits.append(Hit("manual_signal", "manual" if manual_title else "manual (text)"))

    sw_terms = {m.group(0).lower() for m in SOFTWARE_CONTEXT.finditer(f"{title}\n{body}")}
    generic = bool(re.search(r"quality assurance (?:manager|specialist|lead|engineer)|qa manager|quality engineer|"
                             r"quality assurance$|qa specialist|test manager", title, re.I))
    if not ROLE.is_qa:
        pass  # "not software QA" is a QA-only rule
    elif body.strip() and ((not QA_TITLE_SOFTWARE.search(title) and not sw_terms) or (generic and len(sw_terms) < 2)):
        s.hits.append(Hit("not_software_qa", title))
    elif len({m.group(0).lower() for m in PHARMA_BODY.finditer(body)}) >= 2 and not SOFTWARE_PRODUCT.search(f"{title}\n{body}"):
        s.hits.append(Hit("not_software_qa", title))
    words = max(1, len(re.findall(r"\w+", body)))
    en = len(ENGLISH_WORDS.findall(body))
    for lang, pattern in FOREIGN_JD.items():
        n = len(pattern.findall(body))
        if n >= 8 and n > en:
            s.hits.append(Hit("foreign_jd", f"job description mostly in {lang} ({n} {lang} vs {en} English function words)"))
            break
    polish = len(POLISH_WORDS.findall(body))
    if polish >= 6 and polish / words > 0.02:
        s.hits.append(Hit("polish_jd", f"{polish} Polish function words / {words} words"))
    for m in LANG_REQUIRED.finditer(full):
        quote = sentence_at(full, m.start(), m.end())
        if NICE.search(quote):
            continue
        s.hits.append(Hit("language_required", quote))

    wp = (structured.get("workplace") or "").lower()
    if wp in {"remote", "hybrid", "onsite"}:
        s.hits.append(Hit(f"wp_{wp}", f"structured workplace={wp}"))
    for kind, pattern in (("wp_remote", REMOTE), ("wp_hybrid", HYBRID), ("wp_onsite", ONSITE)):
        if m := pattern.search(full):
            s.add(kind, full, m)

    if m := ONSITE_EXPLICIT.search(full):
        s.add("onsite_explicit", full, m)

    for m in INTERNATIONAL.finditer(full):
        s.add("international", full, m)
        break

    for kind, pattern in LOCK_PATTERNS:
        for m in pattern.finditer(full):
            value = m.group(1).strip() if m.groups() else ""
            s.add(f"lock_{kind}", full, m, value)
    for m in OFFICE_WEEKLY.finditer(full):
        s.add("office_weekly", full, m)
    for m in OFFICE_BIWEEKLY.finditer(full):
        s.add("office_biweekly", full, m)
    for m in OFFICE_MONTHLY.finditer(full):
        s.add("office_monthly", full, m)
    return s
