import re


_PROFILE = re.compile(r"/posts/([a-z0-9-]+?)_", re.I)
_OUTSIDE = re.compile(
    r"\b(pakistan|punjab|rawalpindi|lahore|islamabad|karachi|"
    r"india|indian|bengaluru|bangalore|pune|mumbai|noida|hyderabad|gurugram|delhi|"
    r"bangladesh|dhaka|vietnam|hanoi|philippines|indonesia|"
    r"turkey|türkiye|istanbul|ankara|izmir|"
    r"egypt|cairo|nigeria|kenya|south africa|"
    r"malaysia|thailand|bangkok|japan|tokyo)\b|"
    r"пакистан|пенджаб|индия|індія|турц|египет|єгипет|нігері",
    re.I,
)
_VERIFIED = {
    "rabbiya-khan-0b4a60242": "Rawalpindi, Punjab, Pakistan",
}


def profile_key(url):
    found = _PROFILE.search(url or "")
    return found.group(1).lower() if found else ""


def outside_author(url, text=""):
    place = _VERIFIED.get(profile_key(url), "")
    if not place and not text:
        return ""
    blob = f"{place} {text or ''}"
    found = _OUTSIDE.search(blob)
    return found.group(0) if found else ""


def check():
    failed = []
    url = "https://www.linkedin.com/posts/rabbiya-khan-0b4a60242_mariam-fatima-is-hiring-career-opportunity-share-7527989896582688768-dNCi"
    if not outside_author(url, "Work Mode: Remote"):
        failed.append("rabbiya")
    if outside_author("https://www.linkedin.com/posts/someone_qa-share-1-abc", "Remote, Warsaw"):
        failed.append("warsaw")
    return failed
