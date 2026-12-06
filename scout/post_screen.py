import re


_REMOTE = re.compile(
    r"\bremote\b|work from home|\bwfh\b|удал[её]нн\w*|віддален\w*",
    re.I,
)
_HARDWARE = re.compile(
    r"hardware\s+(?:qa|test)|qa\s+lab engineer|\bpcb\b|\basic\b|firmware test",
    re.I,
)
_LQA = re.compile(
    r"\blqa\b|locali[sz]ation (?:qa|tester|test)|linguistic|language qa|game locali[sz]",
    re.I,
)
_LATAM = re.compile(
    r"\blatam\b|latin america|am[eé]rica latina|"
    r"\b(mexico|m[eé]xico|argentina|colombia|chile|peru|per[uú]|uruguay|paraguay|"
    r"ecuador|bolivia|venezuela|costa rica|panama|guatemala|honduras|nicaragua|"
    r"el salvador|dominican republic)\b",
    re.I,
)
_LANG = re.compile(
    r"\b(spanish|espa[nñ]ol|portuguese|portugu[eê]s|brazilian portuguese|"
    r"mandarin|cantonese|chinese|deutsch|fran[cç]ais|french|german|"
    r"italian|italiano|polish|dutch|swedish|norwegian|finnish|danish|"
    r"arabic|hebrew|turkish|korean|japanese)\b",
    re.I,
)
_MUST = re.compile(
    r"must[\s-]*have|required|requirement|fluent|native|proficient|proficiency|"
    r"advanced|upper[\s-]*intermediate|\bb2\b|\bc1\b|\bc2\b|"
    r"свободн|носител|обязател|знание|speaking|speaker",
    re.I,
)
_SOFT = re.compile(
    r"nice to have|a plus|an advantage|plus if|will be a plus|"
    r"будет плюсом|приветствуется|бажано|not required|optional|is a plus",
    re.I,
)


_ONSITE = re.compile(
    r"\bon-?site\b|\bin[- ]office\b|в офисе|в офісі|(?<![а-яёіїєґ])офис(?![а-яёіїєґ])|(?<![а-яёіїєґ])офіс",
    re.I,
)
_HYBRID = re.compile(r"\bhybrid\b|гибрид|гібрид", re.I)
_WANTED_OFFICE = re.compile(
    r"poland|польш|warsaw|warszawa|варшав|krak[oó]w|краков|wroc[lł]aw|вроцлав|"
    r"ukraine|украин|україн|kyiv|kiev|київ|киев|lviv|львів|"
    r"cyprus|кипр|кіпр|limassol|лимассол|лимасол|nicosia|"
    r"malta|мальт|"
    r"sweden|швеци|stockholm|norway|норвег|oslo|denmark|дани|copenhagen|копенгаг|"
    r"finland|финлянд|helsinki|хельсинк|iceland|исланд|"
    r"canada|канад|toronto|vancouver|montreal|"
    r"germany|герман|berlin|берлин|netherlands|амстердам|amsterdam|"
    r"france|париж|paris|spain|испан|madrid|мадрид|portugal|лисбон|lisbon|"
    r"ireland|dublin|дублин|switzerland|швейцар|zurich|austria|вена|vienna|"
    r"czech|праг|prague|romania|бухарест|greece|афин|estonia|таллин|"
    r"latvia|рига|lithuania|вильнюс|belgium|brussels|luxembourg|"
    r"georgia|тбилиси|finland",
    re.I,
)
_US_OFFICE = re.compile(
    r"\b(plano|austin|boston|kenner|chicago|dallas|houston|seattle|miami|atlanta|denver|phoenix|"
    r"new york|san francisco|los angeles|tampa|orlando|raleigh|charlotte|nashville|"
    r"philadelphia|pittsburgh|baltimore|detroit|minneapolis)\b|"
    r"\bon-?site\s+(?:in\s+)?[A-Z]{2}\b|"
    r",\s*(?:TX|FL|MA|LA|NY|CA|IL|WA|GA|CO|AZ|NC|OH|PA|VA|MD|NJ|MI|MN|TN|MO|WI|AL|SC|OK|CT|UT|NV)\b",
    re.I,
)


def is_remote(text):
    return bool(_REMOTE.search(text or ""))


def unwanted_office(text):
    body = text or ""
    onsite = _ONSITE.search(body)
    hybrid = _HYBRID.search(body)
    if _US_OFFICE.search(body) and (onsite or hybrid):
        return "onsite-us"
    if onsite and not _WANTED_OFFICE.search(body):
        return "onsite"
    return ""


def hardware_role(text):
    return bool(_HARDWARE.search(text or ""))


def localization_role(text):
    return bool(_LQA.search(text or ""))


def latam_place(text):
    return bool(_LATAM.search(text or ""))


def language_must(text):
    body = text or ""
    for match in _LANG.finditer(body):
        window = body[max(0, match.start() - 50):min(len(body), match.end() + 30)]
        if _SOFT.search(window) and not _MUST.search(window):
            continue
        if _MUST.search(window):
            return match.group(0)
    near = re.compile(
        r"\b(spanish|portuguese|french|german|chinese|mandarin|polish|arabic)\b\s+(?:qa\b|tester)|"
        r"(?:qa\b|tester|engineer|analyst|specialist)\s*[—–\-]\s*(spanish|portuguese|french|german|chinese|mandarin|polish|arabic)|"
        r"(?:qa\b|tester)\s+experts?.{0,24}\b(portuguese|spanish|french|german|chinese|polish)\b|"
        r"\b(?:qa|tester|engineer|analyst|specialist)\s+with\s+(french|german|spanish|portuguese|polish|italian|dutch|arabic|chinese|mandarin)\b",
        re.I,
    )
    for match in near.finditer(body):
        window = body[max(0, match.start() - 40):match.end() + 40]
        if _SOFT.search(window) and not _MUST.search(window):
            continue
        return "role-language"
    return ""


def check():
    failed = []
    if not language_must("Must have fluent French and English"):
        failed.append("french-must")
    if not language_must("We're hiring: QA Engineer with French (remote)"):
        failed.append("with-french")
    if not language_must("Must-have: fluent French"):
        failed.append("fluent-french")
    if not language_must("WE'RE HIRING: Audiobook QA Experts — Portuguese"):
        failed.append("portuguese-qa")
    if language_must("German is a plus. Manual QA, remote"):
        failed.append("german-plus")
    if language_must("QA Engineer based in France, remote, English"):
        failed.append("france-place")
    if language_must("Strong communication. Manual QA in Germany"):
        failed.append("germany")
    if not hardware_role("Hardware QA engineer for the device lab"):
        failed.append("hardware")
    if hardware_role("Manual QA for the mobile app, remote, test on a real device"):
        failed.append("mobile")
    if hardware_role("Senior QA Engineer. Curious about the hardware and software together."):
        failed.append("hardware-and-software")
    if not latam_place("QA Engineer, LATAM, remote"):
        failed.append("latam")
    if latam_place("QA Engineer, Canada, remote"):
        failed.append("canada")
    if not localization_role("Thai Games LQA Tester, remote"):
        failed.append("lqa")
    if not is_remote("Manual QA, fully remote, Cyprus"):
        failed.append("remote")
    if is_remote("Manual QA, on-site, Warsaw"):
        failed.append("onsite")
    if unwanted_office("Manual QA, on-site, Warsaw"):
        failed.append("warsaw-office")
    if unwanted_office("QA Engineer Lead, On-site TX, Plano") != "onsite-us":
        failed.append("texas")
    if unwanted_office("Senior QA, Hybrid, Austin, TX") != "onsite-us":
        failed.append("austin")
    if unwanted_office("Manual QA, fully remote"):
        failed.append("remote-office")
    return failed
