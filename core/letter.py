"""Digital application cover letter — body templates (v3). Greeting/signature render separately."""

TEMPLATES = (
    (
        "I'm interested in the {role} opportunity at {company} and see a strong match "
        "between the role and my professional experience.",
        "I'd be happy to discuss the position in more detail and explore how I could "
        "contribute to your team.",
    ),
    (
        "I've reviewed the {role} position at {company}, and its requirements align well "
        "with my experience.",
        "I'd welcome the opportunity to discuss the role and the possibility of working together.",
    ),
    (
        "The {role} opportunity at {company} aligns well with my professional background.",
        "I'd be glad to discuss how my experience and skills could support your team and "
        "contribute to your goals.",
    ),
    (
        "After reviewing the {role} opportunity at {company}, I see a good fit with my "
        "professional experience.",
        "I'd be happy to connect, learn more about your team, and discuss how we could "
        "work together.",
    ),
    (
        "I'm interested in the {role} role at {company} and believe my background could "
        "be relevant to your needs.",
        "I'd welcome a conversation to learn more about the position and explore whether "
        "my experience would be a good fit for your team.",
    ),
)

_TEMPLATES_GENERIC = (
    (
        "I'm interested in the opportunity and see a strong match between the role and "
        "my professional experience.",
        "I'd be happy to discuss the position in more detail and explore how I could "
        "contribute to your team.",
    ),
    (
        "I've reviewed the position, and its requirements align well with my experience.",
        "I'd welcome the opportunity to discuss the role and the possibility of working together.",
    ),
    (
        "The opportunity aligns well with my professional background.",
        "I'd be glad to discuss how my experience and skills could support your team and "
        "contribute to your goals.",
    ),
    (
        "After reviewing the opportunity, I see a good fit with my professional experience.",
        "I'd be happy to connect, learn more about your team, and discuss how we could "
        "work together.",
    ),
    (
        "I'm interested in the role and believe my background could be relevant to your needs.",
        "I'd welcome a conversation to learn more about the position and explore whether "
        "my experience would be a good fit for your team.",
    ),
)

# Verified optional evidence by company key (lowercase).
_EVIDENCE = {
    "hard rock digital": "My background includes gaming, payment testing, and QA operations.",
}

_ENDAVA = (
    "Desktop applications are part of the testing I have already done: functional checks, "
    "regression after a change, and the interface flows a user actually follows.\n\n"
    "I would be glad to talk through how that experience sits with the work on your desktop product.",
    "I have tested desktop applications in practice, covering functional scenarios, "
    "regression and the behaviour of the interface.\n\n"
    "I would welcome a conversation about the role.",
)


def _fill_role_company(meta, profile):
    role = (meta.get("role") or "").strip() or "the position"
    company = (meta.get("company") or "").strip()
    if not company:
        return None, None
    return role, company


def draft(profile, meta, vacancy_analysis, match_rows, claimed_labels=None, variant=0, claims=None):
    name = (profile.get("name") or "").strip() or "Your Name"
    company_key = (meta.get("company") or "").strip().lower()
    idx = int(variant) % len(TEMPLATES)
    if company_key == "endava":
        body = _ENDAVA[idx % len(_ENDAVA)]
        return "Dear Hiring Team,\n\n%s\n\nBest regards,\n%s" % (body, name)
    role, company = _fill_role_company(meta, profile)
    if role and company and role != "the position":
        open_line, close_line = TEMPLATES[idx]
        open_line = open_line.format(role=role, company=company)
        close_line = close_line.format(role=role, company=company)
    else:
        open_line, close_line = _TEMPLATES_GENERIC[idx]
    parts = [open_line]
    evidence = _EVIDENCE.get(company_key)
    if evidence:
        parts.append(evidence)
    parts.append(close_line)
    body = "\n\n".join(parts)
    return "Dear Hiring Team,\n\n%s\n\nBest regards,\n%s" % (body, name)


def template_count():
    return len(TEMPLATES)
