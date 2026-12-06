import json
import re
import threading
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

from scout.http_client import HttpClient
from scout.v2_match import workplace
from scout.v2_places import country_in, host_country, outside_region, place_from_title


OUT = Path(__file__).resolve().parents[1] / "out" / "scout"
WORKERS = 2
_TITLE = re.compile(r"<title>(.*?)</title>", re.S | re.I)
_GATE = threading.Semaphore(WORKERS)


def _linkedin(job):
    return any("linkedin" in (source or "").lower() for source in job.get("sources") or [])


def _load():
    rows = []
    for line in (OUT / "v2-jobs.jsonl").read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        job = json.loads(line)
        if _linkedin(job):
            rows.append(job)
    return rows


def _read(client, job):
    for attempt in range(4):
        with _GATE:
            fetched = client.get(job["url"], limit=40_000, timeout=12)
            if fetched["status"] in (429, 999):
                time_sleep = 6 + attempt * 4
            else:
                time_sleep = 0.4
        if fetched["status"] == 200:
            threading.Event().wait(0.8)
            match = _TITLE.search(fetched["body"] or "")
            if not match:
                return ""
            title = re.sub(r"\s+", " ", match.group(1)).strip()
            if re.search(r"sign in|join linkedin|login", title, re.I):
                return ""
            return place_from_title(title)
        if fetched["status"] not in (429, 999):
            return ""
        threading.Event().wait(time_sleep)
    return ""


def _apply(job, place):
    if outside_region(job.get("url"), place):
        return None
    country = country_in(place) or host_country(job.get("url"))
    job["location"] = place
    job["workplace"] = workplace(place)
    if job["workplace"] == "remote" and not country:
        job["geo"] = "Remote"
    else:
        job["geo"] = country
    return job


def main():
    client = HttpClient(timeout=12, per_host=1)
    stored = json.loads((OUT / "v2-linkedin.json").read_text(encoding="utf-8"))
    known = {job["url"]: job for job in stored.get("jobs") or [] if job.get("location")}
    pending = [job for job in _load() if job["url"] not in known and not outside_region(job.get("url"), "")]
    print(f"known={len(known)} pending={len(pending)}", flush=True)
    dropped = sum(1 for job in _load() if outside_region(job.get("url"), ""))
    unread = 0
    done = 0
    with ThreadPoolExecutor(max_workers=WORKERS) as pool:
        futures = {pool.submit(_read, client, job): job for job in pending}
        for future in as_completed(futures):
            done += 1
            job = futures[future]
            place = future.result()
            if not place:
                unread += 1
            else:
                updated = _apply(job, place)
                if updated is None:
                    dropped += 1
                else:
                    known[updated["url"]] = updated
            if done % 50 == 0:
                print(f"{done}/{len(pending)} placed={len(known)} unread={unread}", flush=True)
                (OUT / "v2-linkedin.json").write_text(
                    json.dumps({"jobs": list(known.values()), "report": [{"placed": len(known), "unread": unread, "dropped": dropped}]}, ensure_ascii=False),
                    encoding="utf-8",
                )
    (OUT / "v2-linkedin.json").write_text(
        json.dumps({"jobs": list(known.values()), "report": [{"placed": len(known), "unread": unread, "dropped": dropped, "pending": len(pending)}]}, ensure_ascii=False),
        encoding="utf-8",
    )
    print(json.dumps({"placed": len(known), "unread": unread, "dropped": dropped}, ensure_ascii=False), flush=True)


if __name__ == "__main__":
    main()
