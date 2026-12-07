"""Mount scout (ex-8766) under the main toolkit server on one port."""
import json
import mimetypes
import os
from pathlib import Path
from urllib.parse import unquote, urlparse

from core.home import data_root

ROOT = data_root()
SCOUT_OUT = ROOT / "out" / "scout"


def scout_root():
    SCOUT_OUT.mkdir(parents=True, exist_ok=True)
    return SCOUT_OUT


def resolve_scout_path(route):
    """Map /vacancies/... → file under out/scout. Returns Path or None."""
    path = urlparse(route).path
    if path in ("/vacancies", "/vacancies/"):
        rel = "v2.html"
    elif path.startswith("/vacancies/"):
        rel = unquote(path[len("/vacancies/") :])
    else:
        return None
    if not rel or ".." in rel.split("/"):
        return None
    target = (scout_root() / rel).resolve()
    root = scout_root().resolve()
    if not str(target).startswith(str(root) + os.sep) and target != root:
        return None
    return target


def content_type(path):
    ctype, _ = mimetypes.guess_type(str(path))
    if path.suffix == ".html":
        return "text/html; charset=utf-8"
    if path.suffix == ".json":
        return "application/json; charset=utf-8"
    return ctype or "application/octet-stream"


def read_scout_file(path):
    if not path.is_file():
        return None, None
    data = path.read_bytes()
    return data, content_type(path)


def handle_scout_get(route):
    """Return (code, body_bytes, ctype) or None if not a scout static route."""
    path = urlparse(route).path
    if path in ("/scout", "/scout/"):
        from scout.clip import page

        return 200, page().encode("utf-8"), "text/html; charset=utf-8"
    if path in ("/vacancies", "/vacancies/"):
        from scout.v2_page import load_v2_payload, render_v2_html

        html = render_v2_html(load_v2_payload(scout_root()))
        return 200, html.encode("utf-8"), "text/html; charset=utf-8"
    target = resolve_scout_path(route)
    if target is None:
        return None
    body, ctype = read_scout_file(target)
    if body is None:
        return 404, json.dumps({"error": "not found"}).encode("utf-8"), "application/json; charset=utf-8"
    return 200, body, ctype


def handle_scout_api_get(route):
    path = urlparse(route).path
    if path == "/api/clip":
        from scout.clip import pending

        return 200, json.dumps({"open": pending()}, ensure_ascii=False).encode("utf-8"), "application/json; charset=utf-8"
    if path == "/api/applied":
        from scout.company_suppress import seed_from_applications
        from scout.job_identity import load_applications

        seed_from_applications()
        payload = {"applications": load_applications()}
        return 200, json.dumps(payload, ensure_ascii=False).encode("utf-8"), "application/json; charset=utf-8"
    if path == "/api/company-suppress":
        from scout.company_suppress import load, seed_from_applications

        seed_from_applications()
        payload = load()
        return 200, json.dumps(payload, ensure_ascii=False).encode("utf-8"), "application/json; charset=utf-8"
    if path == "/api/board-marks":
        from scout.board_marks import load as load_marks

        return 200, json.dumps(load_marks(), ensure_ascii=False).encode("utf-8"), "application/json; charset=utf-8"
    if path == "/api/closed-urls":
        from scout.closed_urls import load as load_closed

        payload = load_closed()
        return 200, json.dumps(payload, ensure_ascii=False).encode("utf-8"), "application/json; charset=utf-8"
    if path in ("/api/scout/status", "/api/scout/run"):
        from scout.run_control import status

        return 200, json.dumps(status(), ensure_ascii=False).encode("utf-8"), "application/json; charset=utf-8"
    if path == "/api/scout/settings":
        from scout.role_pack import list_packs, load_catalog, load_pack, load_settings

        pack = load_pack()
        payload = {
            "settings": load_settings(),
            "packs": list_packs(),
            "catalog": load_catalog(),
            "active_pack": {
                "role_id": pack.get("role_id"),
                "display_name": pack.get("display_name"),
                "skill_hints": pack.get("skill_hints") or [],
            },
            "sandbox": bool(__import__("core.home", fromlist=["is_sandbox"]).is_sandbox()),
        }
        return 200, json.dumps(payload, ensure_ascii=False).encode("utf-8"), "application/json; charset=utf-8"
    return None


def handle_scout_api_post(route, payload):
    path = urlparse(route).path
    if path == "/api/clip":
        from scout.clip import handle

        return 200, handle(payload)
    if path == "/api/scout/run":
        from scout.run_control import try_start

        result = try_start("manual")
        code = 200 if result.get("ok") else 409
        return code, result
    if path == "/api/scout/settings":
        from scout.role_pack import load_pack, load_settings, save_settings
        from scout import run_control

        settings = save_settings(payload if isinstance(payload, dict) else {})
        if "interval_sec" in (payload or {}):
            with run_control._thread_lock:
                state = run_control.load_state()
                state["interval_sec"] = settings["interval_sec"]
                run_control.save_state(state)
        pack = load_pack()
        return 200, {
            "ok": True,
            "settings": settings,
            "active_pack": {"role_id": pack.get("role_id"), "display_name": pack.get("display_name")},
        }
    if path == "/api/board-marks":
        from scout.board_marks import merge as merge_marks
        from scout.company_suppress import load as load_suppress, merge_keys
        from scout.jobs_fresh import PAGE, purge_suppressed
        from scout.v2_page import write_v2

        data = payload if isinstance(payload, dict) else {}
        result = merge_marks(data)
        companies = data.get("dismissed_companies") or []
        purged = 0
        ats_purged = 0
        if companies:
            before = set((load_suppress().get("companies") or {}).keys())
            merge_keys(companies, reason=data.get("reason") or "dismissed")
            after = set((load_suppress().get("companies") or {}).keys())
            if after - before:
                page, purged = purge_suppressed()
                write_v2(PAGE, page)
                try:
                    from scout.v3_ats import purge_suppressed as purge_ats

                    _, ats_purged = purge_ats()
                except Exception:
                    ats_purged = 0
        return 200, {"ok": True, "marks": result, "purged": purged, "ats_purged": ats_purged}
    if path == "/api/company-suppress":
        from scout.company_suppress import add_company, merge_keys, remove_company, seed_from_applications
        from scout.jobs_fresh import load_page, purge_suppressed
        from scout.v2_page import write_v2
        from scout.jobs_fresh import PAGE

        seed_from_applications()
        data = payload if isinstance(payload, dict) else {}
        action = (data.get("action") or "add").lower()
        if action == "remove":
            result = remove_company(data.get("company") or data.get("key") or "")
        elif action == "merge":
            result = merge_keys(data.get("companies") or data.get("keys") or [], data.get("reason") or "dismissed")
        else:
            result = add_company(
                data.get("company") or "",
                reason=data.get("reason") or "dismissed",
                note=data.get("note") or "",
            )
        page, removed = purge_suppressed()
        write_v2(PAGE, page)
        ats_removed = 0
        try:
            from scout.v3_ats import purge_suppressed as purge_ats
            _, ats_removed = purge_ats()
        except Exception:
            ats_removed = 0
        return 200, {
            "ok": True,
            "companies": len(result.get("companies") or {}),
            "purged": removed,
            "ats_purged": ats_removed,
        }
    if path == "/api/post-triage":
        from scout.post_triage import load as load_posts
        from scout.post_triage import save as save_posts

        current = load_posts()
        incoming = payload.get("posts") or {}
        if isinstance(incoming, dict):
            current.update(incoming)
        posts = save_posts(current)
        return 200, {"ok": True, "posts": len(posts)}
    if path == "/api/source-triage":
        from scout.source_triage import save

        sites = save(payload.get("sites") or {})
        return 200, {"ok": True, "sites": len(sites)}
    if path == "/api/source-triage-shot":
        from scout.source_triage import load, save, store_shot

        try:
            shot = store_shot(payload.get("url") or "", payload.get("image") or "")
        except (ValueError, OSError):
            return 400, {"ok": False}
        sites = load()
        url = payload.get("url") or ""
        row = sites.get(url) or {}
        row["shot"] = shot
        if payload.get("name"):
            row["name"] = str(payload["name"])[:200]
        sites[url] = row
        save(sites)
        return 200, {"ok": True, "shot": shot}
    return None
