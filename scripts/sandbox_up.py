#!/usr/bin/env python3
"""Bootstrap isolated role sandboxes on ports 8771-8775. Never writes to live data root."""
from __future__ import annotations

import json
import os
import shutil
import signal
import subprocess
import sys
import time
from pathlib import Path

CODE = Path(__file__).resolve().parents[1]
SANDBOX = CODE / "sandbox"
ROLES = [
    ("pm", 8771, "Product Manager", ["senior", "head"]),
    ("frontend", 8772, "Frontend Engineer", ["senior", "lead"]),
    ("ua_manager", 8773, "UA Manager", ["senior", "lead"]),
    ("qa_automation", 8774, "QA Automation Engineer", ["senior", "lead"]),
    ("aso_manager", 8775, "ASO Manager", ["senior", "head"]),
]

CVS = {
    "pm": {
        "name": "Alex Rivera",
        "title": "Senior Product Manager",
        "summary": "Product manager with 8+ years in B2B SaaS. Roadmaps, discovery, metrics, stakeholder alignment.",
        "experience": [
            {"company": "Northpeak", "title": "Senior Product Manager", "start": "2021", "end": "Present",
             "bullets": ["Owned roadmap for growth surface", "Ran discovery with research and experiments"]},
            {"company": "Orbit Labs", "title": "Product Manager", "start": "2017", "end": "2021",
             "bullets": ["Shipped onboarding funnel", "Partnered with design and engineering"]},
        ],
    },
    "frontend": {
        "name": "Sam Chen",
        "title": "Senior Frontend Engineer",
        "summary": "Frontend engineer focused on React/TypeScript, design systems, web performance.",
        "experience": [
            {"company": "Brightline", "title": "Senior Frontend Engineer", "start": "2020", "end": "Present",
             "bullets": ["Built design system in React", "Improved LCP and bundle size"]},
            {"company": "Pixelworks", "title": "Frontend Developer", "start": "2016", "end": "2020",
             "bullets": ["SPA migrations to TypeScript", "Accessibility audits"]},
        ],
    },
    "ua_manager": {
        "name": "Jordan Lee",
        "title": "Senior UA Manager",
        "summary": "User acquisition lead for mobile games. Meta/Google, MMP, creative testing, ROAS.",
        "experience": [
            {"company": "Playforge", "title": "Senior UA Manager", "start": "2021", "end": "Present",
             "bullets": ["Scaled UA to 7-figure monthly spend", "Built creative testing cadence"]},
            {"company": "Adloop", "title": "UA Specialist", "start": "2018", "end": "2021",
             "bullets": ["Managed CPI campaigns", "Worked with AppsFlyer cohorts"]},
        ],
    },
    "qa_automation": {
        "name": "Taylor Brooks",
        "title": "Senior QA Automation / SDET",
        "summary": "SDET with Playwright, Python, API checks, CI pipelines for web and mobile.",
        "experience": [
            {"company": "Stacklane", "title": "Senior SDET", "start": "2020", "end": "Present",
             "bullets": ["Owned Playwright suite", "API contract tests in CI"]},
            {"company": "Qubit Soft", "title": "Automation QA", "start": "2016", "end": "2020",
             "bullets": ["Selenium to Playwright migration", "Mobile Appium smoke"]},
        ],
    },
    "aso_manager": {
        "name": "Morgan Blake",
        "title": "ASO Manager",
        "summary": "ASO manager for mobile apps. Keywords, creatives, localization, conversion experiments.",
        "experience": [
            {"company": "Storecraft", "title": "ASO Manager", "start": "2021", "end": "Present",
             "bullets": ["Lifted conversion via screenshot tests", "Keyword strategy across 12 locales"]},
            {"company": "AppNest", "title": "ASO Specialist", "start": "2018", "end": "2021",
             "bullets": ["Sensor Tower / data.ai research", "Custom store pages"]},
        ],
    },
}


def write_json(path: Path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def seed(role_id: str, title: str, levels: list[str], port: int) -> Path:
    root = SANDBOX / role_id
    if root.exists():
        shutil.rmtree(root)
    for rel in ("profile", "threads", "out/scout", "data/scout", "data/roles", "inbox/cv"):
        (root / rel).mkdir(parents=True, exist_ok=True)
    profile = dict(CVS[role_id])
    profile["cv_theme"] = "modern"
    profile["out_skills"] = True
    profile["skill_companies"] = {}
    write_json(root / "profile" / "profile.json", profile)
    write_json(root / "data" / "scout" / "settings.json", {
        "role_id": role_id,
        "interval_sec": 21600,
        "remote": True,
        "hybrid": True,
        "onsite": False,
        "countries": [],
        "level": levels[0],
        "levels": levels,
        "role_query": title,
        "ui_lang": "ru",
    })
    # copy role packs + catalog from code (read-only reference)
    src_roles = CODE / "data" / "roles"
    for path in src_roles.glob("*.json"):
        shutil.copy2(path, root / "data" / "roles" / path.name)
    write_json(root / "out" / "scout" / "run-state.json", {
        "last_run": "",
        "last_started": "",
        "last_status": "idle",
        "last_error": "",
        "last_reason": "sandbox-seed",
        "added_jobs": 0,
        "added_posts": 0,
        "running": False,
        "interval_sec": 21600,
    })
    # minimal empty v2 board so /vacancies/ loads
    sys.path.insert(0, str(CODE))
    from scout.v2_page import write_v2
    write_v2(root / "out" / "scout" / "v2.html", {
        "generated": time.strftime("%Y-%m-%d"),
        "jobs": [],
        "posts": [],
        "companies": [],
        "sources": [],
        "review": [],
        "playtests": [],
        "ats": [],
    })
    write_json(root / "sandbox-meta.json", {"role_id": role_id, "port": port, "title": title, "levels": levels})
    return root


def start(role_id: str, port: int, root: Path) -> subprocess.Popen:
    env = os.environ.copy()
    env["JOB_SEARCH_HOME"] = str(root)
    env["JOB_SEARCH_SANDBOX"] = "1"
    env["PORT"] = str(port)
    log = root / "server.log"
    proc = subprocess.Popen(
        [sys.executable, str(CODE / "app" / "server.py")],
        cwd=str(CODE),
        env=env,
        stdout=log.open("w"),
        stderr=subprocess.STDOUT,
        start_new_session=True,
    )
    write_json(root / "server.pid", {"pid": proc.pid, "port": port})
    return proc


def main():
    SANDBOX.mkdir(parents=True, exist_ok=True)
    rows = []
    for role_id, port, title, levels in ROLES:
        root = seed(role_id, title, levels, port)
        proc = start(role_id, port, root)
        rows.append((role_id, port, proc.pid, root))
        time.sleep(0.4)
    print("sandbox hosts:")
    for role_id, port, pid, root in rows:
        print(f"  {role_id:14} http://127.0.0.1:{port}/  pid={pid}  home={root}")
    print("live QA untouched on :8765")
    (SANDBOX / "README.md").write_text(
        "# Role sandboxes\n\nIsolated JOB_SEARCH_HOME per role. Live :8765 data is never used.\n\n"
        + "\n".join(f"- {r} → http://127.0.0.1:{p}/" for r, p, _, _ in [(a,b,c,d) for a,b,c,d in [(x[0],x[1],x[2],x[3]) for x in rows]])
        + "\n\nStop: `python3 scripts/sandbox_down.py`\n",
        encoding="utf-8",
    )


if __name__ == "__main__":
    main()
