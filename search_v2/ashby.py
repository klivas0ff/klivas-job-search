import json
import urllib.error
import urllib.request


def jobs_from_payload(payload: dict) -> list[dict]:
    rows = []
    for job in payload.get("jobs") or []:
        location = job.get("location") or ""
        if isinstance(location, dict):
            location = location.get("locationName") or location.get("name") or ""
        rows.append({
            "id": str(job.get("id") or ""),
            "title": job.get("title") or "",
            "location": location,
            "description": job.get("descriptionPlain") or "",
            "url": job.get("jobUrl") or "",
            "workplace": job.get("workplaceType") or "",
        })
    return [row for row in rows if row["id"] and row["title"]]


def load_board(slug: str) -> tuple[list[dict], str]:
    url = f"https://api.ashbyhq.com/posting-api/job-board/{slug}?includeCompensation=true"
    request = urllib.request.Request(url, headers={"User-Agent": "cursor-qa-search/2"})
    try:
        with urllib.request.urlopen(request, timeout=20) as response:
            payload = json.loads(response.read().decode("utf-8"))
    except (urllib.error.URLError, TimeoutError, json.JSONDecodeError) as exc:
        return [], exc.__class__.__name__
    if not isinstance(payload, dict):
        return [], "bad_payload"
    return jobs_from_payload(payload), ""
