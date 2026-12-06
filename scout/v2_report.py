from datetime import date


def write_report(path, payload):
    jobs = payload["jobs"]
    lines = [
        f"# QA V2, {date.today().isoformat()}",
        "",
        "Проверен каталог из задания V2: один запрос на источник и чтение вакансий, которые уже лежат в HTML. Это не полный обход пагинации.",
        "",
        f"Подтверждённых QA-ролей: {len(jobs)}. Playtest отдельно: {len(payload['playtests'])}. Источников в реестре: {len(payload['sources'])}.",
        "",
        "## A. Подтверждённые вакансии",
        "",
    ]
    for row in jobs[:80]:
        place = row.get("location") or row.get("workplace") or ""
        lines.append(f"- {row['title']} — {row.get('company') or 'компания не указана'} ({place}). {row['url']}")
    if len(jobs) > 80:
        lines.append(f"- … ещё {len(jobs) - 80} в `out/scout/v2-jobs.jsonl` и на экране v2.html")
    lines.extend(["", "## B. Нужно проверить", ""])
    for row in payload["review"][:60]:
        lines.append(f"- {row['name']}: {row['status']}. {row.get('detail') or ''} {row['url']}")
    lines.extend(["", "## C. Доски, где на первой странице есть QA", ""])
    for row in payload["sources"]:
        if row.get("qa"):
            lines.append(f"- {row['name']} ({row['category']}): {row['qa']} — {row['url']}")
    lines.extend(["", "## D. Компании из стартового списка", ""])
    for row in payload["companies"]:
        if row.get("qa"):
            lines.append(f"- {row['name']}: {row['qa']} QA, {row['status']}. {row.get('career_url') or row.get('url') or ''}")
    lines.extend(["", "## E. Источники без подтверждённого списка", ""])
    for row in payload["sources"]:
        if row["status"] in {"blocked", "site_unavailable", "not_found", "unverified", "login_required"}:
            lines.append(f"- {row['name']}: {row['status']} (HTTP {row.get('http')}). {row['url']}")
    lines.extend(["", "## F. Сводка", ""])
    counts = {}
    for row in payload["sources"]:
        counts[row["status"]] = counts.get(row["status"], 0) + 1
    for key in sorted(counts):
        lines.append(f"- {key}: {counts[key]}")
    lines.append("")
    path.write_text("\n".join(lines), encoding="utf-8")
    return path
