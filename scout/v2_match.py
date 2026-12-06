import re

from scout.qa_match import is_qa_title


_PLAY = (
    "playtest",
    "crowdtest",
    "crowd testing",
    "crowdtesting",
    "user testing",
    "beta tester",
)
_REMOTE = re.compile(r"remote|удал[её]н|віддален|work from home|anywhere|telecommut", re.I)
_HYBRID = re.compile(r"hybrid|гибрид|гібрид", re.I)
_ONSITE = re.compile(r"on-?site|in[- ]office|в офисе|офіс", re.I)
_STRONG = re.compile(r"(?<![a-z])qa(?![a-z])|quality assurance|sdet|quality engineer", re.I)
_DROP = re.compile(
    r"automation|automated|автоматизац|automatyzac|"
    r"(?<![a-z])junior(?![a-z])|(?<![a-z])jr\.?(?![a-z])|(?<![a-z])associate(?![a-z])|джуниор|джуніор|"
    r"(?<![a-z])aqa(?![a-z])|"
    r"(?<![a-z])trainee|(?<![a-z])intern(?:ship)?(?![a-z])|стаж[её]р|"
    r"locali[sz]ation|локализац|локалізац|(?<![a-z])lqa(?![a-z])|"
    r"(?<![a-z])speak(?:ing|er)(?![a-z])|"
    r"(?<![a-z])(?:japanese|japonais|korean|vietnamese|indonesian|mandarin|cantonese)(?![a-z])|"
    r"[\u3040-\u30ff\u4e00-\u9fff\uac00-\ud7af\u0600-\u06ff]",
    re.I,
)


_INDUSTRIAL = re.compile(
    r"qa\s*/\s*qc|qaqc|quality control|\binspector\b|welding|piping|\bmep\b|"
    r"turbomach|automotive|\bcivil\b|construction|fit-out|\bhse\b|"
    r"food safety|\bfood\b|part\s*147|deployment pool|\bmechanical\b|"
    r"\barabic\s+test\b|"
    r"\bpa\s*/\s*qa\b|\bproduct assurance\b|\bpenetration tester\b|\bпентест",
    re.I,
)
_TESTER = re.compile(
    r"quality assurance|\bmanual qa\b|\bqa engineer\b|\bsoftware test\b|"
    r"\btest engineer\b|\btester\b|\bsdet\b|\bqa lead\b|\bqa analyst\b|"
    r"\btest manager\b|\bqa specialist\b|\bsoftware qa\b|\bqa testing\b|"
    r"\btest lead\b|\btesting lead\b|\buat\b|quality engineering|"
    r"software\W.{0,24}test|team lead\s*[-–]\s*qa",
    re.I,
)


def _qa_title_match(title):
    text = title or ""
    if _INDUSTRIAL.search(text):
        return False
    return bool(_TESTER.search(text))


def is_software_tester(title):
    from scout.role_filter import is_qa_mode, is_role_title

    text = title or ""
    if not is_qa_mode():
        return is_role_title(text)
    if dropped(text):
        return False
    return _qa_title_match(text)


_LANGS = (
    "gujarati|malayalam|kannada|marathi|tamil|telugu|hindi|bengali|tagalog|filipino|"
    "arabic|czech|danish|dutch|finnish|norwegian|polish|portuguese|turkish|hungarian|"
    "italian|german|french|spanish|swedish|romanian|ukrainian|russian"
)
_LANGUAGE_ROLE = re.compile(
    rf"linguistic|linguist|language qa|multilingual|multi-lingual|multilanguage|"
    rf"\b(?:{_LANGS})\b.{{0,20}}\b(?:video ?game |game |games |online )?tester\b|"
    rf"\b(?:qa|game) tester\b[^a-z]{{0,8}}(?:-|\()[^a-z]{{0,6}}\b(?:{_LANGS})\b",
    re.I,
)
_ENTRY_LEVEL = re.compile(
    r"entry[\s-]*level|(?<![a-z])graduate(?![a-z])|(?<![a-z])junior(?![a-z])|"
    r"(?<![a-z])jr\.?(?![a-z])|(?<![a-z])associate(?![a-z])|(?<![a-z])trainee|(?<![a-z])intern(?:ship)?(?![a-z])|"
    r"стаж[её]р|джуниор|джуніор|початков",
    re.I,
)
_MIDDLE_LEVEL = re.compile(r"(?<![a-z])middle(?!\s+east\b)|(?<![a-z])mid(?![a-z])|мидл", re.I)
_SENIOR_LEVEL = re.compile(r"senior|(?<![a-z])sr\.?(?![a-z])|\blead\b|principal|staff|\bdirector\b|\bhead\b", re.I)


def _plain(title):
    text = re.sub(r"<[^>]+>", " ", title or "")
    return text.replace("&gt;", " ").replace("&lt;", " ").replace("&amp;", "&")


def language_role(title):
    return bool(_LANGUAGE_ROLE.search(_plain(title)))


def _allowed_levels():
    try:
        from scout.role_pack import load_settings

        levels = load_settings().get("levels") or ["senior", "lead"]
        return {str(x).lower() for x in levels}
    except Exception:
        return {"senior", "lead"}


def detect_level(title):
    text = _plain(title)
    if re.search(r"\bhead\b|\bdirector\b|\bvp\b|principal|staff", text, re.I):
        return "head"
    if re.search(r"\blead\b|team lead|tech lead", text, re.I):
        return "lead"
    if _SENIOR_LEVEL.search(text):
        return "senior"
    if _MIDDLE_LEVEL.search(text):
        return "mid"
    if _ENTRY_LEVEL.search(text):
        return "junior"
    return ""


def level_out(title, allowed=None):
    """True = отсечь, если уровень вакансии не входит в выбранные levels."""
    allowed = {str(x).lower() for x in (allowed or _allowed_levels())}
    if not allowed:
        allowed = {"senior", "lead"}
    text = _plain(title)
    level = detect_level(text)
    if level:
        return level not in allowed
    if "junior" not in allowed and _ENTRY_LEVEL.search(text):
        return True
    return False


def dropped(title):
    text = _plain(title)
    if language_role(text) or level_out(text):
        return True
    try:
        from scout.role_filter import is_qa_mode
        from scout.role_pack import load_settings

        role_id = (load_settings().get("role_id") or "qa").lower()
        if not is_qa_mode(role_id):
            return False
    except Exception:
        role_id = "qa"
    drop_re = _DROP
    if role_id in {"qa_automation", "aqa", "sdet"}:
        drop_re = re.compile(
            r"(?<![a-z])junior(?![a-z])|(?<![a-z])jr\.?(?![a-z])|(?<![a-z])associate(?![a-z])|джуниор|джуніор|"
            r"(?<![a-z])trainee|(?<![a-z])intern(?:ship)?(?![a-z])|стаж[её]р|"
            r"locali[sz]ation|локализац|локалізац|(?<![a-z])lqa(?![a-z])|"
            r"(?<![a-z])speak(?:ing|er)(?![a-z])|"
            r"(?<![a-z])(?:japanese|japonais|korean|vietnamese|indonesian|mandarin|cantonese)(?![a-z])|"
            r"[\u3040-\u30ff\u4e00-\u9fff\uac00-\ud7af\u0600-\u06ff]",
            re.I,
        )
    if _SENIOR_LEVEL.search(text):
        text = re.sub(r"(?<![a-z])associates?(?![a-z])", " ", text, flags=re.I)
    return bool(drop_re.search(text))


def workplace(*parts):
    from scout.workplace_infer import infer

    return infer(*parts)


def job_kind(title, role):
    if dropped(title):
        return "other"
    lowered = (title or "").lower()
    play = any(phrase in lowered for phrase in _PLAY)
    qa = is_qa_title(title or "", role)
    if play and not _STRONG.search(lowered):
        return "playtest"
    if qa:
        try:
            from scout.role_filter import job_kind_label

            return job_kind_label()
        except Exception:
            return "qa"
    return "other"


def line_hits(html, role, limit=12):
    text = re.sub(r"<script[\s\S]*?</script>", " ", html or "", flags=re.I)
    text = re.sub(r"<style[\s\S]*?</style>", " ", text, flags=re.I)
    text = re.sub(r"<[^>]+>", "\n", text)
    found = []
    seen = set()
    for raw in text.splitlines():
        line = " ".join(raw.split())
        if len(line) < 4 or len(line) > 140:
            continue
        kind = job_kind(line, role)
        if kind == "other" or line.lower() in seen:
            continue
        seen.add(line.lower())
        found.append({"title": line, "kind": kind})
        if len(found) >= limit:
            break
    return found
