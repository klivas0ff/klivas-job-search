import re

APPLY = (
    ("greenhouse", re.compile(r"boards\.greenhouse\.io/(?:embed/job_board\?for=)?([a-z0-9_-]+)|job-boards\.greenhouse\.io/([a-z0-9_-]+)", re.I)),
    ("ashby", re.compile(r"jobs\.ashbyhq\.com/([a-z0-9_-]+)", re.I)),
)
FINGERPRINTS = (
    ("greenhouse", re.compile(r"boards\.greenhouse\.io|greenhouse\.io/embed", re.I)),
    ("ashby", re.compile(r"jobs\.ashbyhq\.com|ashbyhq\.com", re.I)),
)
SLUG = re.compile(r"\b(?:for=|jobs\.ashbyhq\.com/|boards\.greenhouse\.io/)([a-z0-9_-]+)", re.I)


def from_apply_url(url: str) -> tuple[str, str] | None:
    for platform, pattern in APPLY:
        match = pattern.search(url or "")
        if not match:
            continue
        slug = next(part for part in match.groups() if part)
        return platform, slug.lower()
    return None


def from_career_html(html: str) -> list[tuple[str, str]]:
    found = []
    for platform, pattern in FINGERPRINTS:
        if not pattern.search(html or ""):
            continue
        for match in SLUG.finditer(html or ""):
            slug = match.group(1).lower()
            if slug not in {"embed", "job_board", "v1"}:
                found.append((platform, slug))
    return list(dict.fromkeys(found))


def from_index(text: str) -> list[tuple[str, str]]:
    found = []
    for line in (text or "").splitlines():
        item = from_apply_url(line.strip())
        if item:
            found.append(item)
    return list(dict.fromkeys(found))
