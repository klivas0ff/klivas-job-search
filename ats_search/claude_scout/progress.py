"""Agent progress file: progress.json in the package folder.

What should be visible on the board without asking: the plan, the current step, every
long-running process with a live counter, the last result, and WHY work stopped (blocked/stalled).
Written atomically; safe to call from several processes (last writer wins per field group).
"""

from __future__ import annotations

import json
import os
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FILE = ROOT / "progress.json"
MILESTONES = [  # ALL_AGENTS_SPEC §12 weights
    ("discovery", 15), ("architecture_review", 20), ("implementation", 30),
    ("tests_self_review", 15), ("cross_review_fixes", 10), ("benchmark_export", 10),
]
STALL_MINUTES = 10


def now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def load() -> dict:
    try:
        return json.loads(FILE.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {"schema": "agent-progress-v1", "agent": "claude", "milestones": {m: "pending" for m, _ in MILESTONES},
                "plan": [], "processes": {}, "blocked": None, "last_result": ""}


def save(data: dict) -> None:
    data["updated_at"] = now()
    done = sum(w for m, w in MILESTONES if data["milestones"].get(m) == "done")
    half = sum(w / 2 for m, w in MILESTONES if data["milestones"].get(m) == "in_progress")
    data["percent"] = int(done + half)
    tmp = FILE.with_suffix(f".{os.getpid()}.tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
    os.replace(tmp, FILE)


def set_plan(steps: list[str], current: int) -> None:
    d = load()
    d["plan"] = [{"n": i + 1, "title": t, "state": "done" if i < current else "running" if i == current else "pending"}
                 for i, t in enumerate(steps)]
    d["current_step"] = {"n": current + 1, "title": steps[current], "since": now()}
    d["state"] = "working"
    save(d)


def milestone(name: str, state: str) -> None:
    d = load()
    d["milestones"][name] = state
    save(d)


def process(name: str, done: int | None = None, total: int | None = None, state: str = "running", note: str = "",
            where: str = "") -> None:
    d = load()
    p = d["processes"].get(name) or {"started_at": now()}
    p.update({"state": state, "heartbeat_at": now()})
    if done is not None:
        p["done"] = done
    if total is not None:
        p["total"] = total
    if note:
        p["note"] = note[:200]
    if where:
        p["where"] = where
    d["processes"][name] = p
    save(d)


def block(reason: str, need: str = "") -> None:
    d = load()
    d["state"] = "blocked"
    d["blocked"] = {"reason": reason, "need": need, "since": now()}
    save(d)


def unblock() -> None:
    d = load()
    d["blocked"] = None
    d["state"] = "working"
    save(d)


def result(text: str) -> None:
    d = load()
    d["last_result"] = text[:500]
    d["last_result_at"] = now()
    save(d)


def view() -> dict:
    """Add derived liveness: a process or the agent is 'stalled' if no heartbeat for STALL_MINUTES."""
    d = load()
    t = datetime.now(timezone.utc)
    for p in d.get("processes", {}).values():
        hb = datetime.fromisoformat(p.get("heartbeat_at", "1970-01-01T00:00:00Z").replace("Z", "+00:00"))
        p["age_s"] = int((t - hb).total_seconds())
        if p.get("state") == "running" and p["age_s"] > STALL_MINUTES * 60:
            p["state"] = "stalled"
    up = datetime.fromisoformat(d.get("updated_at", "1970-01-01T00:00:00Z").replace("Z", "+00:00"))
    d["age_s"] = int((t - up).total_seconds())
    if d.get("state") == "working" and d["age_s"] > STALL_MINUTES * 60 and not any(
            p.get("state") == "running" for p in d.get("processes", {}).values()):
        d["state"] = "stalled"
    return d


if __name__ == "__main__":  # tiny CLI: progress.py <cmd> args...
    cmd, *a = sys.argv[1:] or ["show"]
    if cmd == "plan":
        set_plan(a[1:], int(a[0]))
    elif cmd == "milestone":
        milestone(a[0], a[1])
    elif cmd == "process":
        process(a[0], int(a[1]) if a[1:2] and a[1] != "-" else None, int(a[2]) if a[2:3] and a[2] != "-" else None,
                a[3] if a[3:4] else "running", a[4] if a[4:5] else "")
    elif cmd == "block":
        block(a[0], a[1] if a[1:] else "")
    elif cmd == "unblock":
        unblock()
    elif cmd == "result":
        result(a[0])
    print(json.dumps(view(), ensure_ascii=False, indent=1))
