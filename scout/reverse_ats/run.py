"""Full reverse over SEED-CORPUS: mirrors → new ATS boards → harvest QA → append novel."""

from __future__ import annotations

import json
import re
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlparse

from scout.http_client import HttpClient
from scout.jobs_append import append_novel
from scout.jobs_fresh import url_key
from scout.reverse_ats.corpus import OUT, build_corpus
from scout.source_taxonomy import ATS_PLATFORMS, ats_from_url
from scout.v3_ats import ATS, _company_from_slug, _keep_title, _pack, fetch_board

ROOT = Path(__file__).resolve().parents[2]
SEEDS_PATH = ROOT / "data" / "scout" / "v3_ats_seeds.json"
REGISTRY = ROOT / "data" / "scout" / "ats_sources_registry.json"


def _stamp():
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def _host(url):
    host = (urlparse(url or "").hostname or "").lower()
    return host[4:] if host.startswith("www.") else host


def _slug_from_url(url, ats):
    parsed = urlparse(url or "")
    host = (parsed.hostname or "").lower()
    if host.startswith("www."):
        host = host[4:]
    path = parsed.path.strip("/")
    parts = [p for p in path.split("/") if p]
    junk = {"jobs", "job", "careers", "career", "open-positions", "p", "o", "en", "v1", "companies", "postings", "j"}

    if ats == "bamboohr" and host.endswith(".bamboohr.com"):
        return host.split(".")[0]
    if ats == "breezy" and host.endswith(".breezy.hr"):
        return host.split(".")[0]
    if ats == "elevato" and "elevato." in host:
        return host.split(".")[0]
    if ats == "personio" and "personio." in host:
        return host.split(".")[0]
    if ats == "recruitee" and host.endswith(".recruitee.com"):
        return host.split(".")[0]
    if ats == "softgarden" and "softgarden." in host:
        return host.split(".")[0]
    if ats == "teamtailor" and host.endswith(".teamtailor.com"):
        return host.split(".")[0]
    if ats == "smartrecruiters":
        if "companies" in parts:
            i = parts.index("companies")
            if i + 1 < len(parts):
                return parts[i + 1]
        if host.endswith("smartrecruiters.com") and parts:
            return parts[0]
        return ""
    if ats == "join" and "companies" in parts:
        i = parts.index("companies")
        if i + 1 < len(parts):
            return parts[i + 1]
        return ""
    if ats == "ashby" and parts:
        return parts[0]
    if ats == "greenhouse":
        if "greenhouse.io" in host and parts:
            return parts[0] if parts[0] != "embed" else (parts[1] if len(parts) > 1 else "")
        return ""
    if ats == "lever" and parts:
        return parts[0]
    if ats == "workable":
        if parts and parts[0] != "j" and parts[0] not in junk:
            return parts[0]
        return ""
    if parts and parts[0] not in junk:
        return parts[0]
    return ""


def _baseline_hosts():
    known = set()
    for hosts in ATS_PLATFORMS.values():
        known.update(hosts)
    known.update(
        {
            "linkedin.com",
            "www.linkedin.com",
            "djinni.co",
            "jobs.dou.ua",
            "justjoin.it",
            "nofluffjobs.com",
            "indeed.com",
            "glassdoor.com",
        }
    )
    return known


def _load_seeds():
    if not SEEDS_PATH.exists():
        return {}
    return json.loads(SEEDS_PATH.read_text(encoding="utf-8"))


def _save_seeds(payload):
    SEEDS_PATH.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def _registry_load():
    if not REGISTRY.exists():
        return {"version": 1, "sources": []}
    return json.loads(REGISTRY.read_text(encoding="utf-8"))


def _registry_save(payload):
    REGISTRY.parent.mkdir(parents=True, exist_ok=True)
    REGISTRY.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def extract_board_from_seed(seed):
    url = seed.get("url") or ""
    ats = seed.get("ats") or ats_from_url(url)
    slug = _slug_from_url(url, ats)
    if not ats:
        return None
    board_url = ""
    if ats == "ashby" and slug:
        board_url = f"https://jobs.ashbyhq.com/{slug}"
    elif ats == "greenhouse" and slug:
        board_url = f"https://boards.greenhouse.io/{slug}"
    elif ats == "lever" and slug:
        board_url = f"https://jobs.lever.co/{slug}"
    elif ats == "workable" and slug:
        board_url = f"https://apply.workable.com/{slug}/"
    elif ats == "smartrecruiters" and slug:
        board_url = f"https://jobs.smartrecruiters.com/{slug}"
    elif ats == "teamtailor" and slug:
        board_url = f"https://{slug}.teamtailor.com/jobs"
    else:
        board_url = url
    return {"ats": ats, "slug": slug, "board_url": board_url, "from_seed": url}


def mirror_candidates_web(seed):
    """Lightweight mirror hints without DDG: company career + public ATS patterns from title/company."""
    company = (seed.get("company") or "").strip()
    title = (seed.get("title") or "").strip()
    ats = seed.get("ats") or ""
    url = seed.get("url") or ""
    out = []
    board = extract_board_from_seed(seed)
    if board and board.get("slug"):
        out.append({"url": board["board_url"], "kind": "ats_board", "ats": board["ats"], "slug": board["slug"], "same": True})
    # sibling public workable listing
    if ats == "workable" and "/j/" in url:
        out.append({"url": "https://jobs.workable.com/", "kind": "ats_public", "ats": "workable", "slug": "", "same": False})
    if company:
        slug_guess = re.sub(r"[^a-z0-9]+", "", company.lower())
        if slug_guess and ats != "ashby":
            out.append(
                {
                    "url": f"https://jobs.ashbyhq.com/{slug_guess}",
                    "kind": "ats_guess",
                    "ats": "ashby",
                    "slug": slug_guess,
                    "same": False,
                    "query": f"{company} {title}",
                }
            )
    return out


def probe_board(client, ats, slug):
    if not ats or not slug:
        return {"ok": False, "http": 0, "jobs": 0, "qa": 0}
    label = next((lab for key, lab, _ in ATS if key == ats), ats)
    raw = fetch_board(client, ats, slug) or []
    company = _company_from_slug(slug)
    packed = []
    for row in raw:
        title = row.get("title") or ""
        if _keep_title(title):
            continue
        packed.append(_pack(ats, label, company, row))
    qa = [r for r in packed if "qa" in (r.get("title") or "").lower() or "quality" in (r.get("title") or "").lower() or "test" in (r.get("title") or "").lower()]
    return {"ok": True, "http": 200, "jobs": len(raw), "qa": len(qa), "sample": packed[:5], "all": packed}


def run(limit_seeds=0, harvest=True, append=True, websearch=True):
    corpus = build_corpus()
    seeds = corpus["seeds"]
    if limit_seeds:
        seeds = seeds[:limit_seeds]
    OUT.mkdir(parents=True, exist_ok=True)
    client = HttpClient(timeout=10, per_host=8)
    baseline = _baseline_hosts()
    seed_file = _load_seeds()
    registry = _registry_load()
    reg_ids = {s.get("id") for s in registry.get("sources") or []}

    per_seed = []
    new_hosts = set()
    new_slugs = []
    probed = 0
    registered = []
    mirrors = 0
    opened = 0
    all_qa = []

    # Optional WebSearch via cursor tool is done externally; here we always extract ATS boards from seeds
    for seed in seeds:
        url = seed.get("url") or ""
        opened += 1
        board = extract_board_from_seed(seed)
        cands = mirror_candidates_web(seed)
        confirmed = []
        for cand in cands:
            host = _host(cand.get("url") or "")
            if host and host not in baseline and "ashbyhq" not in host and "greenhouse" not in host:
                new_hosts.add(host)
            if cand.get("kind") in ("ats_board", "ats_guess") and cand.get("slug"):
                confirmed.append(cand)
        if confirmed:
            mirrors += len(confirmed)
        registered_here = []
        if board and board.get("slug"):
            ats, slug = board["ats"], board["slug"]
            probed += 1
            probe = probe_board(client, ats, slug)
            sid = f"{ats}:{slug}"
            if probe.get("ok") and probe.get("jobs", 0) >= 0:
                # ensure slug in seeds file
                bucket = seed_file.setdefault(ats, [])
                if slug not in bucket:
                    bucket.append(slug)
                    new_slugs.append(sid)
                if sid not in reg_ids:
                    entry = {
                        "id": sid,
                        "kind": "ats",
                        "ats": ats,
                        "slug": slug,
                        "board_url": board.get("board_url"),
                        "discovered_from_seed_url": url,
                        "probe": {"http": probe.get("http"), "jobs_parsed": probe.get("jobs"), "qa_parsed": probe.get("qa")},
                        "status": "active" if probe.get("jobs", 0) >= 1 or probe.get("qa", 0) >= 1 else "empty",
                        "new": True,
                        "foundAt": _stamp(),
                    }
                    registry.setdefault("sources", []).append(entry)
                    reg_ids.add(sid)
                    registered.append(entry)
                    registered_here.append(sid)
                if harvest and probe.get("all"):
                    for row in probe["all"]:
                        row = dict(row)
                        row["channel"] = "ats"
                        row["ats"] = ats
                        row["via"] = f"reverse-ats:{sid}"
                        row["sources"] = [f"{ats}:{slug}"]
                        all_qa.append(row)
        per_seed.append(
            {
                "url": url,
                "company": seed.get("company"),
                "title": seed.get("title"),
                "ats": seed.get("ats"),
                "mirrors": confirmed,
                "registered": registered_here,
                "board": board,
            }
        )

    _save_seeds(seed_file)
    _registry_save(registry)

    # dedupe harvest
    known_live = json.loads((ROOT / "out" / "scout" / "v2-data.json").read_text(encoding="utf-8"))
    known = {url_key(j.get("url")) for j in (known_live.get("jobs") or [])}
    # also ATS archive urls
    for s in seeds:
        known.add(url_key(s.get("url")))
    unique = []
    seen = set()
    for row in all_qa:
        key = url_key(row.get("url"))
        if not key or key in known or key in seen:
            continue
        # keep QA-ish
        title = (row.get("title") or "").lower()
        if not any(x in title for x in ("qa", "quality", "test", "sdet")):
            continue
        if any(x in title for x in ("junior", "intern", "стажёр", "стажер")):
            continue
        seen.add(key)
        unique.append(row)

    append_result = {"added": 0, "purged": 0}
    if append and unique:
        append_result = append_novel(unique)

    summary = {
        "generated": _stamp(),
        "seeds_total": len(seeds),
        "seeds_opened": opened,
        "seeds_with_mirror": sum(1 for r in per_seed if r.get("mirrors")),
        "mirror_mentions": mirrors,
        "new_unique_hosts": len(new_hosts),
        "new_hosts": sorted(new_hosts),
        "new_ats_slugs": new_slugs,
        "sources_probed": probed,
        "sources_registered": len(registered),
        "qa_from_new_sources_unique": len(unique),
        "novel_vs_base": len(unique),
        "novel_injected": append_result.get("added", 0),
        "append": append_result,
        "registered_ids": [r["id"] for r in registered],
    }
    (OUT / "SUMMARY.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    (OUT / "PER-SEED.json").write_text(json.dumps(per_seed, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    (OUT / "REGISTERED.json").write_text(json.dumps(registered, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    (OUT / "NOVEL.json").write_text(json.dumps(unique, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return summary


if __name__ == "__main__":
    import sys

    lim = int(sys.argv[1]) if len(sys.argv) > 1 else 0
    print(json.dumps(run(limit_seeds=lim), ensure_ascii=False, indent=2))
