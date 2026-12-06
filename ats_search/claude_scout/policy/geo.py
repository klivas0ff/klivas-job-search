"""Geography rule R6."""

from __future__ import annotations

import re

POLAND = "Poland"

# R6: whole European continent + Ukraine, Israel, Cyprus, Malta (+ islands as places).
ALLOWED = {
    "Poland", "Norway", "Israel", "Germany", "Netherlands", "Portugal", "Spain", "Czech Republic",
    "Romania", "Ireland", "United Kingdom", "Sweden", "Denmark", "Finland", "Switzerland", "Austria",
    "Belgium", "France", "Cyprus", "Ukraine", "Estonia", "Latvia", "Lithuania", "Italy", "Greece",
    "Malta", "Luxembourg", "Bulgaria", "Croatia", "Slovenia", "Slovakia", "Hungary", "Serbia",
    "Bosnia and Herzegovina", "Montenegro", "North Macedonia", "Albania", "Kosovo", "Moldova",
    "Iceland", "Liechtenstein", "Monaco", "Andorra", "San Marino",
}
# R6 open question: undecided -> uncertain.
OPEN = {"Turkey", "Armenia", "Azerbaijan", "Georgia", "United Arab Emirates", "Belarus", "Russia"}
NORTH_AMERICA = {"United States", "Canada"}

_ALIASES: list[tuple[str, tuple[str, ...]]] = [
    ("United States", ("united states", "usa", "u.s.", "u.s.a", "us-based", "us based", "new york", "san francisco",
                       "california", "texas", "austin", "boston", "seattle", "chicago", "florida", "nyc",
                       "denver", "atlanta", "washington, dc", "remote - us", "remote, us", "(us)")),
    ("Canada", ("canada", "toronto", "vancouver", "montreal", "ontario", "british columbia", "quebec")),
    ("United Kingdom", ("united kingdom", "uk", "england", "scotland", "wales", "london", "manchester",
                        "gibraltar", "isle of man", "jersey", "guernsey")),
    ("Spain", ("spain", "españa", "madrid", "barcelona", "valencia", "malaga", "málaga", "canary islands",
               "canarias", "tenerife", "gran canaria", "las palmas", "balearic", "mallorca", "majorca", "palma", "ibiza")),
    ("Portugal", ("portugal", "lisbon", "lisboa", "porto", "madeira", "funchal", "azores")),
    ("Poland", ("poland", "polska", "польща", "польша", "варшава", "краків", "краков", "вроцлав", "warsaw", "warszawa", "krakow", "kraków", "cracow", "krakowski", "wroclaw", "wrocław",
                "gdansk", "gdańsk", "gdynia", "sopot", "tricity", "trójmiasto", "poznan", "poznań", "lodz", "łódź",
                "katowice", "lublin", "szczecin", "bydgoszcz", "rzeszów", "rzeszow", "białystok", "bialystok", "gliwice",
                "toruń", "torun", "olsztyn", "mazowieckie", "małopolskie", "malopolskie", "śląskie", "slaskie",
                "dolnośląskie", "dolnoslaskie", "pomorskie", "wielkopolskie", "łódzkie", "lodzkie", "lubelskie",
                "podkarpackie", "zachodniopomorskie", "kujawsko-pomorskie", "warmińsko-mazurskie", "podlaskie",
                "świętokrzyskie", "opolskie", "lubuskie")),
    ("Denmark", ("denmark", "copenhagen", "faroe islands")),
    ("Germany", ("germany", "deutschland", "berlin", "munich", "münchen", "hamburg", "frankfurt", "cologne")),
    ("Netherlands", ("netherlands", "holland", "amsterdam", "rotterdam", "utrecht", "eindhoven")),
    ("Czech Republic", ("czech republic", "czechia", "prague", "praha", "brno")),
    ("Israel", ("israel", "tel aviv", "jerusalem", "haifa", "herzliya")),
    ("Cyprus", ("cyprus", "limassol", "nicosia", "larnaca", "paphos")),
    ("Malta", ("malta", "valletta", "sliema", "st julian", "san giljan")),
    ("Ukraine", ("ukraine", "kyiv", "kiev", "lviv", "kharkiv", "odesa", "dnipro", "україна", "украина", "київ", "києві", "киев",
                 "львів", "львові", "львов", "харків", "харьков", "дніпро", "днепр", "одеса", "одесса", "вінниця", "запоріжжя",
                 "івано-франківськ", "тернопіль", "чернівці", "ужгород", "луцьк", "рівне", "полтава", "черкаси",
                 "хмельницький", "чернігів", "житомир", "суми", "миколаїв", "кропивницький")),
    ("Norway", ("norway", "oslo", "bergen", "trondheim")),
    ("Sweden", ("sweden", "stockholm", "gothenburg", "malmö", "malmo")),
    ("Finland", ("finland", "helsinki", "espoo", "tampere")),
    ("Ireland", ("ireland", "dublin", "cork")),
    ("France", ("france", "paris", "lyon", "toulouse", "nantes")),
    ("Italy", ("italy", "rome", "milan", "milano", "turin", "sicily", "sardinia")),
    ("Switzerland", ("switzerland", "zurich", "zürich", "geneva", "basel", "lausanne")),
    ("Austria", ("austria", "vienna", "wien", "graz")),
    ("Belgium", ("belgium", "brussels", "antwerp", "ghent")),
    ("Greece", ("greece", "athens", "thessaloniki")),
    ("Romania", ("romania", "bucharest", "cluj")),
    ("Bulgaria", ("bulgaria", "sofia", "plovdiv")),
    ("Hungary", ("hungary", "budapest")),
    ("Serbia", ("serbia", "belgrade", "novi sad")),
    ("Croatia", ("croatia", "zagreb", "split")),
    ("Slovenia", ("slovenia", "ljubljana")),
    ("Slovakia", ("slovakia", "bratislava")),
    ("Estonia", ("estonia", "tallinn")),
    ("Latvia", ("latvia", "riga")),
    ("Lithuania", ("lithuania", "vilnius", "kaunas")),
    ("Luxembourg", ("luxembourg",)),
    ("Iceland", ("iceland", "reykjavik")),
    ("Moldova", ("moldova", "chisinau")),
    ("Bosnia and Herzegovina", ("bosnia", "sarajevo")),
    ("Montenegro", ("montenegro", "podgorica")),
    ("North Macedonia", ("north macedonia", "skopje")),
    ("Albania", ("albania", "tirana")),
    ("Kosovo", ("kosovo", "pristina")),
    ("Turkey", ("turkey", "türkiye", "istanbul", "ankara")),
    ("Georgia", ("tbilisi", "georgia (country)", "sakartvelo")),
    ("Armenia", ("armenia", "yerevan")),
    ("Azerbaijan", ("azerbaijan", "baku")),
    ("United Arab Emirates", ("united arab emirates", "uae", "dubai", "abu dhabi")),
    ("Belarus", ("belarus", "minsk")),
    ("Russia", ("russia", "moscow", "saint petersburg")),
    ("India", ("india", "bangalore", "bengaluru", "hyderabad", "pune", "mumbai", "chennai", "noida", "gurgaon", "gurugram")),
    ("Other", ("saudi arabia", "oman", "muscat", "qatar", "doha", "bahrain", "kuwait", "costa rica", "heredia",
               "philippines", "pakistan", "vietnam", "indonesia", "singapore", "australia", "brazil", "mexico",
               "argentina", "colombia", "japan", "china", "malaysia", "nigeria", "egypt", "south africa", "latam",
               "latin america", "apac",
               "tunisia", "tunis", "morocco", "algeria", "kenya", "ghana", "mauritius", "ebene", "jordan", "amman", "lebanon",
               "iraq", "thailand", "bangkok", "south korea", "korea", "seoul", "pangyo", "seongnam", "taiwan", "hong kong",
               "shanghai", "beijing", "nepal", "kathmandu", "bangladesh", "sri lanka", "cambodia", "myanmar", "manila",
               "makati", "cebu", "kuala lumpur", "puchong", "iskandar puteri", "ho chi minh", "hanoi", "sydney", "melbourne",
               "brisbane", "new zealand", "jamaica", "peru", "chile", "ecuador", "uruguay", "guatemala", "panama",
               "dominican republic", "recife", "bogota", "medellin", "sao paulo", "são paulo", "rio de janeiro", "brasilia")),
]

_PATTERNS = [
    (name, re.compile(r"(?<![a-zа-яіїєґ])(?:" + "|".join(re.escape(a) for a in aliases) + r")(?![a-zа-яіїєґ])", re.I))
    for name, aliases in _ALIASES
]


ISO2 = {"PL": "Poland", "DE": "Germany", "FR": "France", "IE": "Ireland", "ES": "Spain", "PT": "Portugal", "IT": "Italy",
        "NL": "Netherlands", "BE": "Belgium", "AT": "Austria", "CH": "Switzerland", "SE": "Sweden", "NO": "Norway",
        "DK": "Denmark", "FI": "Finland", "CZ": "Czech Republic", "RO": "Romania", "GB": "United Kingdom", "UK": "United Kingdom",
        "CY": "Cyprus", "MT": "Malta", "IL": "Israel", "UA": "Ukraine", "GR": "Greece", "HU": "Hungary", "BG": "Bulgaria",
        "RS": "Serbia", "HR": "Croatia", "SI": "Slovenia", "SK": "Slovakia", "EE": "Estonia", "LV": "Latvia", "LT": "Lithuania",
        "LU": "Luxembourg", "IS": "Iceland", "CR": "Other", "IN": "India", "BR": "Other", "MX": "Other", "SG": "Other", "AU": "Other",
        "US": "United States", "CA": "Canada",
        **{code: "Other" for code in ("KR", "JP", "CN", "PH", "TH", "VN", "NP", "MY", "PK", "TN", "MU", "TW", "HK", "NZ", "LK", "BD")}}
_ISO2 = re.compile(r",\s*([A-Z]{2})\s*$")
_US_STATE = re.compile(r",\s*(?:AL|AK|AZ|AR|CA|CO|CT|DE|FL|GA|HI|ID|IL|IN|IA|KS|KY|LA|ME|MD|MA|MI|MN|MS|MO|MT|NE|NV|NH|NJ|NM|NY|NC|ND|OH|OK|OR|PA|RI|SC|SD|TN|TX|UT|VT|VA|WA|WV|WI|WY|DC)\b(?!\s*,?\s*(?:spain|italy|canada))")


def countries_in(text: str) -> list[str]:
    """Countries mentioned, in order of first appearance."""
    found: list[tuple[int, str]] = []
    for name, pattern in _PATTERNS:
        m = pattern.search(text or "")
        if m:
            found.append((m.start(), name))
    if not found and (m := _ISO2.search(text or "")):
        name = ISO2.get(m.group(1).upper())
        if name:
            found.append((m.start(), name))
    if not any(n == "United States" for _, n in found) and (m := _US_STATE.search(text or "")):
        found.append((m.start(), "United States"))
    return [name for _, name in sorted(found)]


def status(country: str) -> str:
    if country in ALLOWED:
        return "allowed"
    if country in OPEN:
        return "open"
    if country in NORTH_AMERICA:
        return "north_america"
    return "outside"
