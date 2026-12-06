import html
import re
from datetime import date


def present_title(title):
    text = html.unescape(title or "")
    text = re.sub(r"\s+", " ", text).strip()
    if len(text) <= 90:
        return text
    match = re.search(
        r"(?i)\b(?:senior |junior |middle |medior |manual |automation |lead )?"
        r"(?:quality assurance engineer|qa engineer)\b[^,]{0,40}",
        text,
    )
    if match:
        title = match.group(0).strip(" -")
        title = re.sub(
            r"\s+(?:january|february|march|april|may|june|july|august|september|october|november|december)\b.*",
            "",
            title,
            flags=re.I,
        )
        return title.strip(" -")
    return text[:90].rsplit(" ", 1)[0]


def unique_hits(rows):
    seen = set()
    grouped = {}
    for row in rows:
        for job in row.get("qa") or []:
            url = (job.get("url") or "").split("?")[0].rstrip("/")
            if not url or url in seen:
                continue
            seen.add(url)
            bucket = grouped.setdefault(
                row["name"],
                {"domain": row["domain"], "career_url": row.get("career_url") or "", "jobs": []},
            )
            bucket["jobs"].append(
                {
                    "title": present_title(job.get("title")),
                    "url": job.get("url"),
                    "location": job.get("location") or "",
                }
            )
    return grouped


def write_markdown(path, rows):
    checked = len(rows)
    counts = {}
    for row in rows:
        counts[row["status"]] = counts.get(row["status"], 0) + 1
    grouped = unique_hits(rows)
    openings = sum(len(item["jobs"]) for item in grouped.values())
    lines = [
        f"# QA vacancies, Cyprus companies, {date.today().isoformat()}",
        "",
        f"Companies checked: {checked}",
        f"Companies with a QA title: {len(grouped)}",
        f"QA vacancy links: {openings}",
        "",
        "The same opening on several approved domains of one firm is listed once.",
        "",
        "Status counts:",
    ]
    for key in ("qa_found", "no_qa", "no_open_roles", "no_career_page", "blocked", "unreachable"):
        lines.append(f"- {key}: {counts.get(key, 0)}")
    lines.extend(["", "## Vacancies", ""])
    if not grouped:
        lines.append("No QA titles in this run.")
    for name in sorted(grouped, key=str.lower):
        item = grouped[name]
        lines.append(f"### {name}")
        lines.append("")
        lines.append(f"Site: https://{item['domain']}")
        if item["career_url"]:
            lines.append(f"Careers: {item['career_url']}")
        lines.append("")
        for job in item["jobs"]:
            place = f" — {job['location']}" if job["location"] else ""
            lines.append(f"- {job['title']}{place}")
            lines.append(f"  {job['url']}")
        lines.append("")
    path.write_text("\n".join(lines), encoding="utf-8")
