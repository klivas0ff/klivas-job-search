import re
from urllib.parse import urlparse


HOST_COUNTRY = {
    "uk": "United Kingdom",
    "gb": "United Kingdom",
    "ca": "Canada",
    "de": "Germany",
    "pt": "Portugal",
    "pl": "Poland",
    "nl": "Netherlands",
    "es": "Spain",
    "ie": "Ireland",
    "be": "Belgium",
    "ro": "Romania",
    "fr": "France",
    "ch": "Switzerland",
    "it": "Italy",
    "ae": "United Arab Emirates",
    "il": "Israel",
    "se": "Sweden",
    "at": "Austria",
    "dk": "Denmark",
    "gr": "Greece",
    "lt": "Lithuania",
    "fi": "Finland",
    "ua": "Ukraine",
    "no": "Norway",
    "cy": "Cyprus",
    "lu": "Luxembourg",
    "ee": "Estonia",
    "lv": "Latvia",
    "bg": "Bulgaria",
    "mt": "Malta",
    "rs": "Serbia",
    "si": "Slovenia",
    "mk": "North Macedonia",
    "md": "Moldova",
    "cz": "Czech Republic",
    "sk": "Slovakia",
    "hr": "Croatia",
    "hu": "Hungary",
    "ge": "Georgia",
    "us": "United States",
}
DROP_HOSTS = {
    "in", "pk", "bd", "np", "lk", "vn", "id", "ph", "br", "uy", "pe", "cn", "tw",
    "th", "eg", "ma", "mu", "au", "sg", "do", "ng", "ke", "za", "gh",
}
_OUTSIDE = re.compile(
    r"\b(india|pakistan|bangladesh|nepal|sri lanka|nigeria|kenya|south africa|egypt|morocco|"
    r"vietnam|hanoi|ha noi|ho chi minh|saigon|philippines|manila|indonesia|jakarta|"
    r"brazil|china|thailand|bangkok|australia|singapore|japan|tokyo|osaka|"
    r"korea|seoul|malaysia|petaling|kuala lumpur|"
    r"kochi|kerala|mumbai|bengaluru|bangalore|hyderabad|chennai|noida|gurugram|gurgaon)\b",
    re.I,
)
_COUNTRY = (
    ("United Arab Emirates", ("united arab emirates", "uae", "dubai", "abu dhabi")),
    ("Qatar", ("qatar", "doha")),
    ("Bahrain", ("bahrain", "manama")),
    ("Kuwait", ("kuwait",)),
    ("Oman", ("oman", "muscat")),
    ("Saudi Arabia", ("saudi arabia", "riyadh", "jeddah")),
    ("United Kingdom", ("united kingdom", "great britain", "england", "scotland", "wales")),
    ("United States", ("united states", "usa")),
    ("Czech Republic", ("czech republic", "czechia")),
    ("Netherlands", ("netherlands", "holland")),
    ("Switzerland", ("switzerland",)),
    ("Germany", ("germany", "deutschland")),
    ("Cyprus", ("cyprus",)),
    ("Israel", ("israel",)),
    ("Ukraine", ("ukraine",)),
    ("Georgia", ("georgia",)),
    ("Poland", ("poland",)),
    ("Portugal", ("portugal",)),
    ("Spain", ("spain",)),
    ("Ireland", ("ireland",)),
    ("Belgium", ("belgium",)),
    ("Romania", ("romania",)),
    ("France", ("france",)),
    ("Italy", ("italy",)),
    ("Sweden", ("sweden",)),
    ("Austria", ("austria",)),
    ("Denmark", ("denmark",)),
    ("Greece", ("greece",)),
    ("Lithuania", ("lithuania",)),
    ("Finland", ("finland",)),
    ("Norway", ("norway",)),
    ("Luxembourg", ("luxembourg",)),
    ("Estonia", ("estonia",)),
    ("Latvia", ("latvia",)),
    ("Bulgaria", ("bulgaria",)),
    ("Malta", ("malta",)),
    ("Serbia", ("serbia",)),
    ("Slovenia", ("slovenia",)),
    ("Canada", ("canada",)),
    ("Moldova", ("moldova",)),
    ("Slovakia", ("slovakia",)),
    ("Croatia", ("croatia",)),
    ("Hungary", ("hungary",)),
)


def host_label(url):
    host = urlparse(url or "").netloc.lower()
    if host.startswith("www."):
        return "www"
    label = host.split(".")[0]
    return label


def host_country(url):
    return HOST_COUNTRY.get(host_label(url), "")


def country_in(text):
    low = (text or "").lower()
    for name, aliases in _COUNTRY:
        if any(re.search(r"(?<![a-z])" + re.escape(alias) + r"(?![a-z])", low) for alias in aliases):
            return name
    return ""


def outside_region(url, location=""):
    if host_label(url) in DROP_HOSTS:
        return True
    return bool(_OUTSIDE.search(f"{location or ''} {url or ''}"))


def place_from_title(title):
    text = re.sub(r"\s+", " ", title or "").strip()
    text = re.sub(r"\s*\|.*$", "", text)
    parts = re.split(r"\s+[—–]\s+", text)
    if len(parts) < 2:
        return ""
    return parts[-1].strip(" -")
