import re

POLICY_VERSION = "cursor-policy-4"

QA_TITLE = re.compile(r"\b(qa|sdet|quality assurance|quality engineer|test engineer|manual tester)\b", re.I)
POLISH_LETTERS = set("ąęćłńóśźżĄĘĆŁŃÓŚŹŻ")
JUNIOR = re.compile(r"\b(junior|jr\.?|trainee|intern|internship|entry[- ]level|associate|стажёр|стажер)\b", re.I)
JUNIOR_ROLE = re.compile(r"\b(this is an? (junior|intern|trainee)|junior position|entry[- ]level (role|position)|looking for an? (junior|intern|trainee))\b", re.I)
SENIOR_MARK = re.compile(r"\b(senior|sr\.?|lead|principal|staff|director|head)\b", re.I)
MIDDLE = re.compile(r"\b(middle|mid)\b", re.I)
AUTOMATION_TITLE = re.compile(r"\b(aqa|sdet|automation engineer|qa automation|test automation engineer)\b", re.I)
HANDS_ON = re.compile(r"\b(hands-on automation|automation is required|required hands-on)\b", re.I)
NOT_QA = re.compile(r"\b(penetration tester|pentest|lqa|localization qa|linguistic|localization tester)\b", re.I)
CLOSED = re.compile(r"no longer accepting|not currently accepting|position has been filled", re.I)
WEEKLY_OFFICE = re.compile(r"\b(\d+\s*days?\s*(a|per)\s*week|one day per week|once a week|weekly office|per week in the office)\b", re.I)
BETWEEN_VISIT = re.compile(r"\b(twice a month|every two weeks|every 2 weeks|bi-?weekly|fortnightly|every three weeks)\b", re.I)
MONTHLY_VISIT = re.compile(r"\b(once a month|monthly|quarterly|a few times a year|per quarter|\d+\s*days?\s*(a|per)\s*month)\b", re.I)
RELOCATION = re.compile(r"\b(must relocate|relocation required|relocate to)\b", re.I)
INTERNATIONAL = re.compile(
    r"\b(remote worldwide|work from anywhere|anywhere in the world|any country|emea|europe|european union|poland-based)\b",
    re.I,
)
US_CA = re.compile(r"\b(united states|u\.s\.a\.|usa|canada|california|new york|texas|washington|401\(k\))\b", re.I)
LIVE_THERE = re.compile(r"\b(must (live|reside|be based|be located)|candidates must be located|only candidates (in|from|based))\b", re.I)
VISA = re.compile(r"\b(visa sponsorship|work authorization|citizenship required|security clearance)\b", re.I)
US_HOURS = re.compile(r"\b(core hours|us business hours|est core|pst core|pt core)\b", re.I)
EUROPE_TZ = re.compile(r"\b(european time ?zone|europe time ?zone|cet|cest)\b", re.I)
LANGUAGE_REQUIRED = re.compile(r"\b(polish|norwegian|hebrew|german|french|spanish|dutch).{0,24}(required|mandatory|must|fluent)\b|\b(required|must).{0,24}(polish|norwegian|hebrew|german|french|spanish|dutch)\b", re.I)
NICE_TO_HAVE = re.compile(r"nice to have|plus|asset|преимуществ", re.I)
OPEN_GEO = re.compile(r"\b(turkey|türkiye|armenia|azerbaijan|georgia|belarus|russia|uae|united arab emirates)\b", re.I)
OUTSIDE_GEO = re.compile(r"\b(china|taiwan|beijing|taipei|singapore|india|japan|australia|brazil|mexico|korea|apac|asia|hong kong)\b", re.I)
POLAND = re.compile(r"\b(poland|polska|warsaw|warszawa|krakow|kraków|cracow|wroclaw|wrocław|gdansk|gdańsk)\b", re.I)
EUROPE_PLACE = re.compile(
    r"\b(poland|norway|israel|germany|netherlands|portugal|spain|czech|romania|ireland|united kingdom|uk|sweden|denmark|finland|switzerland|austria|belgium|france|cyprus|ukraine|estonia|latvia|lithuania|italy|greece|malta|luxembourg|bulgaria|croatia|slovenia|slovakia|hungary|serbia|bosnia|montenegro|macedonia|albania|kosovo|moldova|iceland|amsterdam|berlin|paris|lisbon|madrid|prague|stockholm|warsaw)\b",
    re.I,
)
ONSITE = re.compile(r"\b(on-?site|in[- ]office)\b", re.I)
HYBRID = re.compile(r"\bhybrid\b", re.I)
REMOTE = re.compile(r"\b(remote|anywhere)\b", re.I)
SEEKER = re.compile(r"\b(open to work|ищу работу|looking for (a |my )?(new )?(job|role)|seeking (a )?(new )?(job|role|opportunit))\b", re.I)
HIRING = re.compile(r"\b(we.?re hiring|we are hiring|is hiring|ищем|join our team)\b", re.I)


def quote(text: str, match: re.Match | None) -> str:
    if match is None:
        return ""
    start = max(0, match.start() - 48)
    end = min(len(text), match.end() + 48)
    return " ".join(text[start:end].split())


def find(pattern: re.Pattern, text: str) -> re.Match | None:
    return pattern.search(text or "")


def work_mode(title: str, location: str, description: str) -> str:
    place = location or ""
    home = re.search(r"home based|\bremote\b", place, re.I)
    office = re.search(r"office based|on-?site", place, re.I)
    if home and office:
        return "hybrid"
    if home:
        return "remote"
    if office:
        return "onsite"
    blob = f"{title}\n{place}\n{description}"
    if find(HYBRID, blob):
        return "hybrid"
    if find(ONSITE, blob):
        return "onsite"
    if find(REMOTE, blob):
        return "remote"
    return "unknown"


def language_match(blob: str) -> re.Match | None:
    match = find(LANGUAGE_REQUIRED, blob)
    if match is None:
        return None
    window_start = max(0, match.start() - 48)
    window = blob[window_start:match.end() + 48]
    if find(NICE_TO_HAVE, window):
        return None
    return match


def add(reasons: list[dict], blob: str, code: str, match: re.Match | None) -> None:
    reasons.append({"code": code, "quote": quote(blob, match)})


def _non_qa_role() -> bool:
    import os

    rid = (os.environ.get("SCOUT_ROLE") or "").strip().lower()
    if rid and rid not in {"qa", "qa_automation", "aqa", "sdet"}:
        return True
    try:
        from scout.role_filter import is_qa_mode

        return not is_qa_mode()
    except Exception:
        return False


JUNIOR_PM = re.compile(r"\b(junior|jr\.?|trainee|intern|internship|entry[- ]level|стажёр|стажер)\b", re.I)


def decide(title: str, location: str, description: str) -> dict:
    title = title or ""
    location = location or ""
    description = description or ""
    blob = f"{title}\n{location}\n{description}"
    seeker = find(SEEKER, blob)
    if seeker and not find(HIRING, blob):
        return {
            "policy_version": POLICY_VERSION,
            "decision": "rejected",
            "work_mode": "unknown",
            "reason_codes": ["rejected:not_hiring"],
            "evidence": [{"code": "rejected:not_hiring", "quote": quote(blob, seeker)}],
            "sort_rank": 9,
        }
    mode = work_mode(title, location, description)
    reasons: list[dict] = []
    full_text = bool(description.strip())
    pm_mode = _non_qa_role()

    closed = find(CLOSED, blob)
    if closed:
        add(reasons, blob, "rejected:closed", closed)
    junior_re = JUNIOR_PM if pm_mode else JUNIOR
    junior = find(junior_re, title) or find(JUNIOR_ROLE, description)
    if junior and not (pm_mode and find(SENIOR_MARK, title)):
        add(reasons, blob, "rejected:level_junior", junior)
    if find(MIDDLE, title) and not find(SENIOR_MARK, title):
        add(reasons, blob, "rejected:level_middle", find(MIDDLE, title))
    if not pm_mode:
        if find(AUTOMATION_TITLE, title):
            add(reasons, blob, "rejected:automation_primary", find(AUTOMATION_TITLE, title))
        hands_on = find(HANDS_ON, description)
        if hands_on:
            add(reasons, blob, "rejected:automation_primary", hands_on)
        not_qa = find(NOT_QA, title) or find(NOT_QA, description)
        if title and not find(QA_TITLE, title):
            add(reasons, blob, "rejected:not_qa", find(re.compile(r"\S.{0,80}"), title))
        elif not_qa:
            add(reasons, blob, "rejected:not_qa", not_qa)
    elif title:
        try:
            from scout.role_filter import is_role_title

            ok = is_role_title(title)
        except Exception:
            ok = bool(find(re.compile(r"product manager|project manager|product owner|program manager|delivery manager", re.I), title))
        if not ok:
            add(reasons, blob, "rejected:not_role", find(re.compile(r"\S.{0,80}"), title))
    polish_sample = next((line for line in description.splitlines() if any(char in line for char in POLISH_LETTERS)), "")
    if sum(1 for char in description if char in POLISH_LETTERS) >= 6:
        reasons.append({"code": "rejected:language_polish_jd", "quote": " ".join(polish_sample.split())[:160]})
    language = language_match(blob)
    if language:
        add(reasons, blob, "rejected:language_required", language)

    in_poland = find(POLAND, blob) is not None
    relocation = find(RELOCATION, blob)
    if relocation and not in_poland:
        add(reasons, blob, "rejected:relocation", relocation)
    weekly = find(WEEKLY_OFFICE, blob)
    between = find(BETWEEN_VISIT, blob)
    monthly = find(MONTHLY_VISIT, blob)
    if weekly and not in_poland:
        add(reasons, blob, "rejected:office_weekly_outside_pl", weekly)
    elif between and not in_poland:
        add(reasons, blob, "uncertain:office_frequency_unknown", between)
    if mode == "onsite" and not in_poland:
        add(reasons, blob, "rejected:onsite_outside_pl", find(ONSITE, blob))
    live = find(LIVE_THERE, blob)
    visa = find(VISA, blob)
    us = find(US_CA, blob)
    international = find(INTERNATIONAL, blob)
    hours = find(US_HOURS, blob)
    if (live or visa) and us and not international:
        add(reasons, blob, "rejected:location_lock", live or visa)
    elif hours and not find(EUROPE_TZ, blob):
        add(reasons, blob, "rejected:location_lock", hours)
    elif us and mode == "remote" and not international:
        add(reasons, blob, "uncertain:no_evidence_international", us)
    if find(OPEN_GEO, blob) and not in_poland:
        add(reasons, blob, "uncertain:geo_open_question", find(OPEN_GEO, blob))
    elif find(OUTSIDE_GEO, blob) and not international and not in_poland:
        add(reasons, blob, "rejected:geo_outside_scope", find(OUTSIDE_GEO, blob))
    if mode == "hybrid" and not in_poland and not weekly and not between and not monthly:
        add(reasons, blob, "uncertain:office_frequency_unknown", find(HYBRID, blob))
    if not full_text:
        add(reasons, blob, "uncertain:fetch_failed", find(re.compile(r"\S+", re.I), title) or find(re.compile(r"\S+"), blob))

    if not full_text and not closed:
        reasons = [item for item in reasons if item["code"] == "uncertain:fetch_failed"]
        if not reasons:
            add(reasons, blob, "uncertain:fetch_failed", find(re.compile(r"\S+", re.I), title))

    rejects = [item for item in reasons if item["code"].startswith("rejected:")]
    if rejects:
        decision = "rejected"
        kept = rejects
    else:
        uncertain = [item for item in reasons if item["code"].startswith("uncertain:")]
        if uncertain or not full_text:
            decision = "uncertain"
            kept = uncertain or [{"code": "uncertain:fetch_failed", "quote": quote(blob, find(re.compile(r"\S+"), blob))}]
        elif mode == "remote" and (international or find(EUROPE_PLACE, blob)):
            if monthly:
                code = "accepted:remote_europe_monthly_visits"
                proof = monthly
            elif international:
                code = "accepted:remote_international"
                proof = international
            else:
                code = "accepted:remote_europe"
                proof = find(EUROPE_PLACE, blob)
            kept = [{"code": code, "quote": quote(blob, proof)}]
            decision = "accepted"
        elif mode == "hybrid" and in_poland:
            decision = "accepted"
            kept = [{"code": "accepted:hybrid_poland", "quote": quote(blob, find(POLAND, blob) or find(HYBRID, blob))}]
        elif mode == "onsite" and in_poland:
            decision = "accepted"
            kept = [{"code": "accepted:onsite_poland", "quote": quote(blob, find(POLAND, blob) or find(ONSITE, blob))}]
        else:
            decision = "uncertain"
            kept = [{"code": "uncertain:no_evidence_international", "quote": quote(blob, find(REMOTE, blob) or find(re.compile(r"\S+"), blob))}]

    rank = {
        "accepted:remote_international": 0,
        "accepted:remote_europe": 1,
        "accepted:remote_europe_monthly_visits": 2,
        "accepted:hybrid_poland": 3,
        "accepted:onsite_poland": 4,
    }
    return {
        "policy_version": POLICY_VERSION,
        "decision": decision,
        "work_mode": mode,
        "reason_codes": [item["code"] for item in kept],
        "evidence": kept,
        "sort_rank": 9 if decision == "rejected" else 8 if decision == "uncertain" else rank.get(kept[0]["code"], 5),
    }
