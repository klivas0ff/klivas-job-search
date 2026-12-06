from __future__ import annotations

import json
import os
from datetime import datetime, timezone
from pathlib import Path

CHANNEL_VIEWS = {
    "aggregators": "jobs",
    "linkedin": "linkedin",
    "posts": "posts",
    "ats": "ats",
}
STALE_SEC = 120


def _now():
    return datetime.now(timezone.utc).replace(microsecond=0)


def _parse(iso):
    if not iso:
        return None
    try:
        moment = datetime.fromisoformat(str(iso).replace("Z", "+00:00"))
    except ValueError:
        return None
    if moment.tzinfo is None:
        moment = moment.replace(tzinfo=timezone.utc)
    return moment


def percent(done, total):
    try:
        total_n = float(total)
        done_n = float(done)
    except (TypeError, ValueError):
        return None
    if total_n <= 0:
        return None
    value = max(0.0, min(100.0, done_n / total_n * 100.0))
    return round(value, 2)


def empty_channels():
    return {
        key: {"state": "pending", "done": 0, "total": None, "percent": None}
        for key in CHANNEL_VIEWS
    }


def progress_fields():
    return {
        "run_id": "",
        "done": 0,
        "total": None,
        "percent": None,
        "channel": "",
        "label": "",
        "heartbeat_at": "",
        "stalled": False,
        "channels": empty_channels(),
    }


def _external_progress_paths():
    env = (os.environ.get("SCOUT_EXTERNAL_PROGRESS") or "").strip()
    if env:
        yield Path(env)
    desktop = Path(__file__).resolve().parents[4]
    yield desktop / "All Agents in one" / "workspaces" / "claude" / "progress.json"
    yield desktop / "All Agents in one" / "ats_search" / "progress.json"


def _pick_external_process(payload: dict) -> tuple[str, dict] | None:
    processes = payload.get("processes") or {}
    best = None
    for name, proc in processes.items():
        if not isinstance(proc, dict):
            continue
        if str(proc.get("state") or "") != "running":
            continue
        done = proc.get("done")
        total = proc.get("total")
        if total is None or done is None:
            continue
        try:
            if float(total) <= 0:
                continue
        except (TypeError, ValueError):
            continue
        heartbeat = _parse(proc.get("heartbeat_at") or payload.get("updated_at"))
        score = heartbeat.timestamp() if heartbeat else 0
        if best is None or score > best[0]:
            best = (score, name, proc)
    if best is None:
        return None
    return best[1], best[2]


def _channel_from_process(name: str, proc: dict) -> str:
    blob = f"{name} {proc.get('note') or ''}".lower()
    if "ats" in blob or "board" in blob:
        return "ats"
    if "post" in blob:
        return "posts"
    if "linkedin" in blob or "li_" in blob:
        return "linkedin"
    if "board" in blob or "aggreg" in blob or "djinni" in blob or "dou" in blob:
        return "aggregators"
    return "ats"


def read_external_progress():
    for path in _external_progress_paths():
        if not path or not path.exists():
            continue
        try:
            payload = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            continue
        picked = _pick_external_process(payload)
        if not picked:
            continue
        name, proc = picked
        done = int(proc.get("done") or 0)
        total = int(proc.get("total") or 0)
        channel = _channel_from_process(name, proc)
        pct = percent(done, total)
        heartbeat = proc.get("heartbeat_at") or payload.get("updated_at") or ""
        stalled = False
        hb = _parse(heartbeat)
        if hb is not None:
            stalled = (_now() - hb).total_seconds() > STALE_SEC
        label = proc.get("note") or name
        if total:
            label = f"{label} · {done} / {total}"
        channels = empty_channels()
        channels[channel] = {
            "state": "stalled" if stalled else "running",
            "done": done,
            "total": total,
            "percent": pct,
        }
        return {
            "running": True,
            "run_id": f"ext:{name}",
            "done": done,
            "total": total,
            "percent": pct,
            "channel": channel,
            "label": label,
            "heartbeat_at": heartbeat,
            "stalled": stalled,
            "channels": channels,
            "source": "external",
        }
    return None


def apply_local_progress(state: dict, *, channel: str, done: int | None = None, total: int | None = None, label: str = ""):
    channels = state.get("channels")
    if not isinstance(channels, dict):
        channels = empty_channels()
    row = dict(channels.get(channel) or {"state": "pending", "done": 0, "total": None, "percent": None})
    if done is not None:
        row["done"] = int(done)
    if total is not None:
        row["total"] = int(total) if total is not None else None
    row["percent"] = percent(row.get("done"), row.get("total"))
    row["state"] = "running"
    channels[channel] = row
    state["channels"] = channels
    state["channel"] = channel
    state["done"] = row.get("done") or 0
    state["total"] = row.get("total")
    state["percent"] = row.get("percent")
    state["label"] = label or f"{channel} · {state['done']}" + (f" / {state['total']}" if state.get("total") else "")
    state["heartbeat_at"] = _now().isoformat()
    state["stalled"] = False
    return state


def clear_progress(state: dict):
    for key, value in progress_fields().items():
        state[key] = value
    return state


def enrich_status(base: dict, state: dict) -> dict:
    out = dict(base)
    for key in ("run_id", "done", "total", "percent", "channel", "label", "heartbeat_at", "channels"):
        out[key] = state.get(key, progress_fields()[key])
    heartbeat = _parse(out.get("heartbeat_at"))
    local_running = bool(out.get("running"))
    stalled = False
    if local_running and heartbeat is not None:
        stalled = (_now() - heartbeat).total_seconds() > STALE_SEC
    out["stalled"] = stalled

    if local_running:
        out["source"] = "local"
        return out

    external = read_external_progress()
    if not external:
        out["source"] = "local"
        return out

    out["running"] = True
    out["run_id"] = external["run_id"]
    out["done"] = external["done"]
    out["total"] = external["total"]
    out["percent"] = external["percent"]
    out["channel"] = external["channel"]
    out["label"] = external["label"]
    out["heartbeat_at"] = external["heartbeat_at"]
    out["stalled"] = external["stalled"]
    out["channels"] = external["channels"]
    out["source"] = "external"
    return out
