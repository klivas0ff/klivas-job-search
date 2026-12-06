import json
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

from scout.job_identity import company_key, load_applications, same_role
from scout.post_triage import passed_urls
from scout.v2_match import dropped
from scout.v2_posts import OUT, QUERIES, _bing, _google, _keep, _linkedin


POSTS = OUT / "v2-posts.json"
_MUST = ("playwright", "cypress", "selenium", "automation", "автоматизац")


def _stamp():
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def _load_posts():
    if not POSTS.exists():
        return {"note": "", "attempts": [], "posts": []}
    try:
        payload = json.loads(POSTS.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {"note": "", "attempts": [], "posts": []}
    if not isinstance(payload, dict):
        return {"note": "", "attempts": [], "posts": []}
    payload.setdefault("posts", [])
    return payload


def _post_key(row):
    return (row.get("url") or "").split("?")[0].rstrip("/")


def blocked_text(text):
    low = (text or "").lower()
    return any(word in low for word in _MUST)


def known_skip(row, known, applications):
    key = _post_key(row)
    if not key or key in known or key in passed_urls():
        return True
    if dropped(row.get("title") or ""):
        return True
    blob = f"{row.get('title') or ''} {row.get('text') or ''} {row.get('author') or ''}"
    if blocked_text(blob):
        return True
    folded = company_key(f"{row.get('title') or ''} {row.get('author') or ''}")
    for application in applications:
        firm = company_key(application.get("company"))
        if len(firm) < 4 or firm not in folded:
            continue
        if same_role(row.get("title") or "", application.get("role") or ""):
            return True
    return False


def refresh():
    today = date.today()
    payload = _load_posts()
    known = {_post_key(row) for row in payload["posts"]}
    applications = load_applications()
    attempts = []
    added = []
    from scout.http_client import HttpClient
    client = HttpClient(timeout=15, per_host=1)
    for phrase in QUERIES:
        for name, reader in (("google", _google), ("bing", _bing), ("linkedin", _linkedin)):
            fetched, urls = reader(client, phrase)
            attempts.append({"via": name, "query": phrase, "http": fetched.get("status"), "urls": len(urls)})
            print(f"{name} {fetched.get('status')} urls={len(urls)} {phrase}", flush=True)
            for url, window in urls:
                row = {
                    "title": phrase.strip('"'),
                    "url": url.split("?")[0].rstrip("/"),
                    "author": "",
                    "when": "",
                    "text": window[:360],
                    "via": name,
                    "foundAt": _stamp(),
                }
                if not _keep(row, today) or known_skip(row, known, applications):
                    continue
                known.add(row["url"])
                added.append(row)
    payload["posts"].extend(added)
    payload["attempts"] = attempts
    payload["refreshed"] = _stamp()
    start = today - timedelta(days=3)
    payload["note"] = (
        f"Посты LinkedIn. Свежий проход {start:%d.%m.%Y}–{today:%d.%m.%Y}: новых {len(added)}. "
        "Пройденные и посты с обязательной автоматизацией не возвращаются."
    )
    POSTS.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({"added": len(added), "kept": len(payload["posts"])}, ensure_ascii=False), flush=True)
    return added


if __name__ == "__main__":
    refresh()
