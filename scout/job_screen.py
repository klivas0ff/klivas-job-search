import json
import re
from pathlib import Path

from scout.hands_on import hands_on_automation
from scout.jobs_fresh import PAGE, load_page
from scout.v2_page import write_v2


READINGS = Path(__file__).resolve().parents[1] / "out" / "scout" / "job-readings.jsonl"
JSONL = Path(__file__).resolve().parents[1] / "out" / "scout" / "v2-jobs.jsonl"
_MODE = {"On-site": "onsite", "Hybrid": "hybrid", "Remote": "remote"}


def job_id(url):
    found = re.search(r"(\d{8,})(?:/)?$", url or "")
    return found.group(1) if found else ""


def load_readings():
    rows = []
    if not READINGS.exists():
        return rows
    for line in READINGS.read_text(encoding="utf-8").splitlines():
        if line.strip():
            rows.append(json.loads(line))
    return rows


def decide(row):
    about = row.get("about") or ""
    hit = hands_on_automation(about)
    mode = _MODE.get(row.get("mode") or "", "")
    if row.get("closed"):
        return {"drop": True, "reason": "closed", "workplace": mode, "hit": ""}
    if hit:
        start = hit.lower().find("hands")
        return {"drop": True, "reason": "hands-on-automation", "workplace": mode, "hit": hit[max(0, start):start + 180]}
    return {"drop": False, "reason": "", "workplace": mode, "hit": ""}


def apply():
    readings = load_readings()
    choices = {}
    for row in readings:
        ident = job_id(row.get("url"))
        if ident:
            choices[ident] = decide(row)
    payload = load_page()
    kept = []
    removed = []
    filled = []
    for job in payload.get("jobs") or []:
        ident = job_id(job.get("url"))
        choice = choices.get(ident)
        if not choice:
            kept.append(job)
            continue
        if choice["drop"]:
            removed.append({"title": job.get("title"), "company": job.get("company"), "reason": choice["reason"], "hit": choice["hit"]})
            continue
        if choice["workplace"] and job.get("workplace") in (None, "", "unknown"):
            job["workplace"] = choice["workplace"]
            filled.append({"title": job.get("title"), "company": job.get("company"), "workplace": choice["workplace"]})
        kept.append(job)
    payload["jobs"] = kept
    write_v2(PAGE, payload)
    if JSONL.exists():
        lines = []
        for line in JSONL.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            try:
                job = json.loads(line)
            except json.JSONDecodeError:
                lines.append(line)
                continue
            ident = job_id(job.get("url"))
            choice = choices.get(ident)
            if choice and choice["drop"]:
                continue
            if choice and choice["workplace"] and job.get("workplace") in (None, "", "unknown"):
                job["workplace"] = choice["workplace"]
                line = json.dumps(job, ensure_ascii=False)
            lines.append(line)
        JSONL.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return {"removed": removed, "filled": filled}
