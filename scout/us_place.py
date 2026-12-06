import re


_US_NAME = re.compile(
    r"\bUnited States\b|\bUSA\b|\bU\.S\.A\.?\b|(?<![A-Za-z])U\.S\.(?![A-Za-z])|"
    r"\bUS[- ]based\b|\bU\.?S\.?[- ]based\b|\bbased in the (?:US|U\.S\.A?\.?|United States)\b|"
    r"\bmust (?:be )?(?:located|based|reside) in the (?:US|U\.S\.A?\.?|United States)\b|"
    r"\bremote (?:within|in|across) the (?:US|U\.S\.A?\.?|United States)\b|"
    r"\bUS[- ]only\b|\bU\.?S\.?[- ]only\b|\bonly (?:open to |hiring )?(?:candidates? )?(?:in|from) the (?:US|U\.S\.A?\.?|United States)\b|"
    r"\bwe hire across the U\.?S\b|\bcandidates? based in (?:the )?(?:US|U\.S\.A?\.?|United States)\b|"
    r"\bUnited States \(Remote\)|\bUSA \(Remote\)|\(Remote[, ]+USA\)|\(Remote[, ]+United States\)|"
    r"\bRemote \(USA\)|\bRemote \(US\)|\bRemote - US\b|\bRemote - USA\b|\bRemote US\b|\bUS Remote\b|"
    r"\bfull[- ]time,?\s+(?:salaried,?\s+)?US[- ]based remote\b|"
    r"united[-_ ]states(?:[-_ ]remote)?|(?<![a-z])remote[-_ ]usa(?![a-z])|(?<![a-z])usa[-_ ]remote(?![a-z])",
    re.I,
)
_US_URL_PATH = re.compile(
    r"/(?:remote[-_]?usa|united[-_]?states|usa)(?:/|$)|"
    r"/(?:new[-_]?york(?:[-_]?ny)?|boston(?:[-_]?ma)?|chicago(?:[-_]?il)?|"
    r"dallas(?:[-_]?tx)?|houston(?:[-_]?tx)?|austin(?:[-_]?tx)?|"
    r"seattle(?:[-_]?wa)?|denver(?:[-_]?co)?|atlanta(?:[-_]?ga)?|"
    r"los[-_]?angeles(?:[-_]?ca)?|san[-_]?francisco(?:[-_]?ca)?|"
    r"louisville(?:[-_]?ky)?|miami(?:[-_]?fl)?|philadelphia(?:[-_]?pa)?)(?:/|$)",
    re.I,
)
_US_CITY_MULTI = re.compile(
    r"\b(?:Boston|Dallas|Chicago|Louisville|Houston|Seattle|Denver|Atlanta|"
    r"Philadelphia|Phoenix|San Diego|San Jose|Jacksonville|Columbus|Charlotte|"
    r"Indianapolis|San Francisco|Los Angeles|New York)\b",
    re.I,
)
_US_STATE = re.compile(
    r"(?:^|[\s,·|])(AL|AK|AZ|AR|CA|CO|CT|DC|DE|FL|GA|HI|IA|ID|IL|IN|KS|KY|LA|MA|MD|ME|MI|MN|MO|MS|MT|"
    r"NC|ND|NE|NH|NJ|NM|NV|NY|OH|OK|OR|PA|RI|SC|SD|TN|TX|UT|VA|VT|WA|WI|WV|WY)\b"
    r"(?:\s*,\s*(?:USA|U\.S\.A?\.?|United States)\b|\s*$|\s*[·|])"
)
_US_CITY_STATE = re.compile(
    r"\b(?:Washington,\s*DC|New York(?: City)?,?\s*NY|Los Angeles,\s*CA|San Francisco,\s*CA|"
    r"Chicago,\s*IL|Austin,\s*TX|Seattle,\s*WA|Boston,\s*MA|Denver,\s*CO|Atlanta,\s*GA|"
    r"Dallas,\s*TX|Houston,\s*TX|Miami,\s*FL|Tysons Corner,\s*VA|Arlington,\s*VA|"
    r"McLean,\s*VA|Quantico,\s*VA|Deerfield,\s*IL|Charlotte,\s*NC|Norfolk,\s*VA|"
    r"Malibu,\s*CA|Plano,\s*TX|Culver City,\s*CA|San Mateo,\s*CA|Alpharetta,\s*GA|"
    r"Peachtree Corners,\s*GA|Baton Rouge,\s*LA|Boca Raton,\s*FL|Orlando,\s*FL|"
    r"Tampa,\s*FL|Raleigh,\s*NC|Nashville,\s*TN|Philadelphia,\s*PA|Pittsburgh,\s*PA|"
    r"Baltimore,\s*MD|Detroit,\s*MI|Minneapolis,\s*MN|Indianapolis,\s*IN|Sunnyvale,\s*CA|"
    r"Austin,\s*Texas|Denver,\s*CO|Seattle,\s*WA)\b",
    re.I,
)
_NON_US = re.compile(
    r"\b(United Kingdom|UK|Poland|Germany|Canada|Ireland|Israel|Ukraine|Cyprus|Malta|"
    r"Netherlands|France|Spain|Portugal|Sweden|Norway|Denmark|Finland|Switzerland|"
    r"Austria|Belgium|Italy|Romania|Czech|Hungary|Lithuania|Latvia|Estonia|UAE|"
    r"United Arab Emirates|Warsaw|Warszawa|Krak[oó]w|London|Dublin|Toronto|Montreal|"
    r"Yokneam|Tel Aviv)\b",
    re.I,
)
_GEO_EXACT = {"united states", "usa", "us", "u.s.", "u.s.a.", "u.s.a"}


def us_place(*parts):
    text = " ".join(str(part or "") for part in parts).strip()
    if not text:
        return ""
    low = text.lower().strip()
    if low in _GEO_EXACT:
        return text.strip()[:120] or "United States"
    if _US_URL_PATH.search(text.replace("https://", "/").replace("http://", "/")):
        return "United States"
    hit = _US_NAME.search(text)
    if hit:
        return hit.group(0)[:120]
    if _NON_US.search(text) and not _US_NAME.search(text) and not re.search(r"\bUSA\b|\bUnited States\b", text, re.I):
        city = _US_CITY_STATE.search(text)
        if not city and not re.search(r"\bRemote \(USA\)|\bRemote \(US\)|\bUS Remote\b", text, re.I):
            return ""
    hit = _US_CITY_STATE.search(text)
    if hit:
        return hit.group(0)[:120]
    cities = _US_CITY_MULTI.findall(text)
    if len({c.lower() for c in cities}) >= 2:
        return "United States"
    hit = _US_STATE.search(text)
    if hit and re.search(r"\bUSA\b|\bUnited States\b|\bU\.S\.", text, re.I):
        return hit.group(0).strip()[:120]
    return ""


def check():
    failed = []
    cases = (
        ("United States", True),
        ("This is a full-time, salaried, US-based remote position.", True),
        (("Moore", "United States", "remote"), True),
        ("Austin, TX", True),
        (("Warsaw, Poland", "remote"), False),
        (("United Kingdom", "remote"), False),
        ("Software QA Engineer\nMoore\nUnited States\nWe're hiring", True),
    )
    for sample, want in cases:
        parts = sample if isinstance(sample, tuple) else (sample,)
        got = bool(us_place(*parts))
        if got != want:
            failed.append(str(sample)[:60])
    return failed
