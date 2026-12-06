"""Manual + scheduled scout runs with single-flight lock and catch-up=1."""
from __future__ import annotations

import fcntl
import json
import os
import threading
import traceback
from datetime import datetime, timezone
from pathlib import Path

from scout.jobs_fresh import OUT
from scout.search_progress import apply_local_progress, clear_progress, enrich_status, progress_fields

INTERVAL_SEC = 6 * 60 * 60
STATE_PATH = OUT / "run-state.json"
LOCK_PATH = OUT / "run.lock"
LEGACY_SCHEDULE = OUT / "schedule-state.json"

_thread_lock = threading.Lock()
_runner = None
_timer_started = False


def set_runner(fn):
    global _runner
    _runner = fn


def _now():
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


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


def _default_state():
    legacy = {}
    if LEGACY_SCHEDULE.exists():
        try:
            legacy = json.loads(LEGACY_SCHEDULE.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            legacy = {}
    last = legacy.get("finished") or ""
    state = {
        "last_run": last,
        "last_started": legacy.get("started") or "",
        "last_status": "ok" if last and not legacy.get("error") else ("error" if legacy.get("error") else "idle"),
        "last_error": (legacy.get("error") or "")[:2000],
        "last_reason": "schedule" if last else "",
        "added_jobs": legacy.get("added_jobs") or 0,
        "added_posts": legacy.get("added_posts") or 0,
        "running": False,
        "interval_sec": INTERVAL_SEC,
    }
    state.update(progress_fields())
    return state


def load_state():
    OUT.mkdir(parents=True, exist_ok=True)
    if not STATE_PATH.exists():
        state = _default_state()
        save_state(state)
        return state
    try:
        state = json.loads(STATE_PATH.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        state = _default_state()
    state.setdefault("interval_sec", INTERVAL_SEC)
    state.setdefault("running", False)
    state.setdefault("last_run", "")
    state.setdefault("last_status", "idle")
    state.setdefault("last_error", "")
    for key, value in progress_fields().items():
        state.setdefault(key, value)
    return state


def recover_stale_running():
    """Clear running flag left by a killed process (call once at server start)."""
    with _thread_lock:
        state = load_state()
        if not state.get("running"):
            return state
        handle = _file_lock()
        if handle is None:
            return state
        try:
            fcntl.flock(handle, fcntl.LOCK_UN)
        except OSError:
            pass
        handle.close()
        state["running"] = False
        if state.get("last_status") in ("running", "starting"):
            state["last_status"] = "interrupted"
            state["last_error"] = "previous run lost (process stopped)"
        save_state(state)
        return state


def save_state(state):
    OUT.mkdir(parents=True, exist_ok=True)
    tmp = STATE_PATH.with_suffix(".tmp")
    tmp.write_text(json.dumps(state, ensure_ascii=False, indent=2), encoding="utf-8")
    tmp.replace(STATE_PATH)


def _due(state, now=None):
    now = now or datetime.now(timezone.utc)
    last = _parse(state.get("last_run"))
    if last is None:
        return True
    interval = int(state.get("interval_sec") or INTERVAL_SEC)
    return (now - last).total_seconds() >= interval


def _seconds_until_due(state):
    last = _parse(state.get("last_run"))
    interval = int(state.get("interval_sec") or INTERVAL_SEC)
    if last is None:
        return 0
    left = interval - (datetime.now(timezone.utc) - last).total_seconds()
    return max(0, int(left))


def _status_from(state):
    running = bool(state.get("running"))
    due = (not running) and _due(state)
    base = {
        "running": running,
        "due": due,
        "last_run": state.get("last_run") or "",
        "last_started": state.get("last_started") or "",
        "last_status": state.get("last_status") or "idle",
        "last_error": state.get("last_error") or "",
        "last_reason": state.get("last_reason") or "",
        "added_jobs": state.get("added_jobs") or 0,
        "added_posts": state.get("added_posts") or 0,
        "stale_checked": state.get("stale_checked") or 0,
        "stale_removed": state.get("stale_removed") or 0,
        "interval_sec": int(state.get("interval_sec") or INTERVAL_SEC),
        "seconds_until_due": 0 if due or running else _seconds_until_due(state),
    }
    return enrich_status(base, state)


def status():
    with _thread_lock:
        return _status_from(load_state())


def publish_progress(*, channel: str, done: int | None = None, total: int | None = None, label: str = ""):
    with _thread_lock:
        state = load_state()
        if not state.get("running"):
            return _status_from(state)
        apply_local_progress(state, channel=channel, done=done, total=total, label=label)
        save_state(state)
        return _status_from(state)


def _file_lock():
    LOCK_PATH.parent.mkdir(parents=True, exist_ok=True)
    handle = LOCK_PATH.open("a", encoding="utf-8")
    try:
        fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        handle.close()
        return None
    return handle


def _call_runner():
    fn = _runner
    if fn is None:
        from scout.cycle import run as cycle_run

        fn = cycle_run
    return fn()


def _worker(reason):
    handle = None
    try:
        handle = _file_lock()
        if handle is None:
            with _thread_lock:
                state = load_state()
                state["running"] = False
                state["last_status"] = "busy"
                state["last_error"] = "already running"
                save_state(state)
            return
        with _thread_lock:
            state = load_state()
            state["running"] = True
            state["last_started"] = _now()
            state["last_reason"] = reason
            state["last_error"] = ""
            state["last_status"] = "running"
            clear_progress(state)
            state["run_id"] = f"local-{state['last_started']}"
            apply_local_progress(state, channel="aggregators", done=0, total=None, label="Агрегаторы")
            save_state(state)
        summary = _call_runner() or {}
        with _thread_lock:
            state = load_state()
            state["running"] = False
            state["last_run"] = _now()
            state["last_status"] = "ok"
            state["last_error"] = ""
            state["added_jobs"] = summary.get("added_jobs") or 0
            state["added_posts"] = summary.get("added_posts") or 0
            state["stale_checked"] = summary.get("stale_checked") or 0
            state["stale_removed"] = summary.get("stale_removed") or 0
            state["last_reason"] = reason
            clear_progress(state)
            save_state(state)
    except Exception:
        with _thread_lock:
            state = load_state()
            state["running"] = False
            state["last_run"] = _now()
            state["last_status"] = "error"
            state["last_error"] = traceback.format_exc()[-2000:]
            state["last_reason"] = reason
            clear_progress(state)
            save_state(state)
    finally:
        if handle is not None:
            try:
                fcntl.flock(handle, fcntl.LOCK_UN)
            except OSError:
                pass
            handle.close()


def try_start(reason="manual"):
    with _thread_lock:
        state = load_state()
        if state.get("running"):
            return {"ok": True, "started": False, "reason": "already", "status": _status_from(state)}
        state["running"] = True
        state["last_status"] = "starting"
        state["last_reason"] = reason
        state["last_error"] = ""
        save_state(state)
        snap = _status_from(state)
    thread = threading.Thread(target=_worker, args=(reason,), name="scout-run", daemon=True)
    thread.start()
    return {"ok": True, "started": True, "reason": reason, "status": snap}


def catchup_if_due():
    with _thread_lock:
        state = load_state()
        if state.get("running") or not _due(state):
            return {"ok": True, "started": False, "reason": "not_due", "status": _status_from(state)}
    return try_start("catchup")


def start_background_timer(poll_sec=60):
    global _timer_started
    if _timer_started:
        return
    recover_stale_running()
    if os.environ.get("SCOUT_CATCHUP", "0") == "0":
        return
    _timer_started = True

    def loop():
        import time

        time.sleep(2)
        catchup_if_due()
        while True:
            time.sleep(poll_sec)
            with _thread_lock:
                state = load_state()
                if state.get("running") or not _due(state):
                    continue
            try_start("timer")

    threading.Thread(target=loop, name="scout-timer", daemon=True).start()
