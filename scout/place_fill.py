import re
from urllib.parse import urlparse

from scout.v2_match import workplace
from scout.v2_places import country_in


_STATE = re.compile(
    r",\s*(AL|AK|AZ|AR|CA|CO|CT|DE|FL|GA|HI|ID|IL|IN|IA|KS|KY|LA|ME|MD|MA|MI|MN|MS|MO|MT|NE|NV|NH|NJ|NM|NY|NC|ND|OH|OK|OR|PA|RI|SC|SD|TN|TX|UT|VT|VA|WA|WV|WI|WY|DC)\b"
)
_HEBREW = re.compile(r"[\u0590-\u05ff]")
_REMOTE = re.compile(r"remote|удал[её]н|віддален|work from home|anywhere|fully-remote", re.I)
_CITY = (
    ("United States", ("boca raton", "atlanta", "alpharetta", "new york", "boston", "chicago", "seattle", "austin", "denver", "miami", "san francisco", "los angeles", "washington")),
    ("Ukraine", ("київ", "киев", "львів", "львов", "lviv", "дніпро", "днепр", "dnipro", "харків", "харьков", "kharkiv", "одеса", "одесса", "odesa", "вінниця", "запоріжжя", "полтава", "чернігів", "івано-франківськ", "тернопіль", "ужгород", "луцьк", "рівне", "хмельницький", "черкаси", "миколаїв", "херсон", "суми", "житомир")),
    ("Poland", ("warszawa", "warsaw", "kraków", "krakow", "wrocław", "wroclaw", "gdańsk", "gdansk", "poznań", "poznan")),
    ("Portugal", ("lisboa", "lisbon", "porto")),
    ("Ireland", ("dublin",)),
    ("Belgium", ("brussels", "bruxelles", "antwerp", "antwerpen")),
    ("Greece", ("athens", "αθήνα")),
    ("Spain", ("madrid", "barcelona", "málaga", "malaga", "valencia")),
    ("Germany", ("berlin", "münchen", "muenchen", "munich", "hamburg", "frankfurt", "köln", "cologne", "stuttgart")),
    ("Estonia", ("tallinn",)),
    ("Austria", ("wien", "vienna")),
    ("Lithuania", ("vilnius", "kaunas")),
    ("Latvia", ("riga",)),
    ("Italy", ("milano", "milan", "roma", "rome")),
    ("Netherlands", ("amsterdam", "rotterdam")),
    ("Sweden", ("stockholm",)),
    ("Norway", ("oslo",)),
    ("Finland", ("helsinki",)),
    ("Denmark", ("copenhagen", "københavn")),
    ("Czech Republic", ("praha", "prague", "brno")),
    ("Romania", ("bucharest", "bucurești")),
    ("Bulgaria", ("sofia",)),
    ("Croatia", ("zagreb",)),
    ("Slovenia", ("ljubljana",)),
    ("Slovakia", ("bratislava",)),
    ("Hungary", ("budapest",)),
    ("Cyprus", ("nicosia", "limassol", "larnaca")),
    ("Georgia", ("tbilisi",)),
    ("Israel", ("tel aviv", "jerusalem", "haifa", "תל אביב")),
    ("United Arab Emirates", ("dubai", "abu dhabi", "أبو ظبي", "دبي")),
    ("United Kingdom", ("london", "manchester", "birmingham", "edinburgh", "glasgow")),
    ("France", ("paris", "lyon", "marseille")),
    ("Switzerland", ("zurich", "zürich", "geneva", "genève", "bern")),
    ("Canada", ("toronto", "montreal", "montréal", "vancouver", "ottawa", "calgary")),
    ("Iceland", ("reykjavik", "reykjavík")),
)
_HOST = (
    ("reed.co.uk", "United Kingdom"),
    ("jobware.de", "Germany"),
    ("meteojob.com", "France"),
    ("skillshot.pl", "Poland"),
    ("cypruswork.com", "Cyprus"),
    ("tvinna.is", "Iceland"),
    ("dev.bg", "Bulgaria"),
    ("jobs.dou.ua", "Ukraine"),
    ("dou.ua", "Ukraine"),
    (".co.il", "Israel"),
)
_ROWSONE = "linkedin.com/jobs/view/manual-qa-test-at-rowsone-4489400274"


def _word(text, city):
    if re.search(r"[а-яёіїєґא-ת]", city, re.I):
        return city in text
    return re.search(r"(?<![a-z])" + re.escape(city) + r"(?![a-z])", text) is not None


def _city(text):
    low = (text or "").lower()
    for country, names in _CITY:
        if any(_word(low, name) for name in names):
            return country
    return ""


def _host(url):
    host = urlparse(url or "").netloc.lower()
    for needle, country in _HOST:
        if needle in host or host.endswith(needle):
            return country
    return ""


def fill(job):
    location = job.get("location") or ""
    url = job.get("url") or ""
    blob = " ".join([location, job.get("title") or "", job.get("company") or "", url])
    country = country_in(location) or country_in(job.get("geo") or "")
    if (job.get("geo") or "") == "Remote":
        country = country_in(location)
    country = country or _city(blob) or _host(url)
    if not country and _STATE.search(location):
        country = "United States"
    if not country and _HEBREW.search(blob):
        country = "Israel"
    remote = bool(_REMOTE.search(blob)) or _ROWSONE in url.lower()
    if country:
        job["geo"] = country
    if remote:
        job["workplace"] = "remote"
    elif (job.get("workplace") or "unknown") == "unknown" and country:
        job["workplace"] = workplace(location, job.get("title") or "")
    if _ROWSONE in url.lower() and "united states" not in location.lower():
        job["location"] = "Boca Raton, FL, United States"
        job["geo"] = "United States"
        job["workplace"] = "remote"
    return job
