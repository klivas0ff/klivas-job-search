from __future__ import annotations

import io
import json
import shutil
import time
import zipfile
from pathlib import Path

from auth import store
from auth.config import AuthConfig
from auth.sessions import is_step_up_fresh, revoke_all
from core.home import data_root


def claim_local_data(cfg: AuthConfig, session: dict) -> dict:
    if not is_step_up_fresh(session, cfg):
        raise PermissionError("step_up_required")
    user = session["user"]
    if cfg.owner_sub:
        row = store.connect().execute(
            "SELECT sub FROM identities WHERE user_id=? AND provider='google'",
            (user["id"],),
        ).fetchone()
        if not row or row["sub"] != cfg.owner_sub:
            raise PermissionError("not_owner")
    if store.get_meta("local_claimed") == "1":
        return {"ok": True, "already": True}
    dest = store.user_data_root(user["id"])
    root = data_root()
    for name in ("profile", "threads", "out"):
        src = root / name
        if src.exists():
            target = dest / name
            if not target.exists():
                shutil.copytree(src, target)
    store.set_meta("local_claimed", "1")
    store.set_meta("owner_user_id", user["id"])
    store.audit("claim_local_data", user["id"])
    return {"ok": True, "path": str(dest)}


def export_user(cfg: AuthConfig, session: dict) -> bytes:
    if not is_step_up_fresh(session, cfg):
        raise PermissionError("step_up_required")
    user = session["user"]
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.writestr(
            "account.json",
            json.dumps(
                {
                    "user": user,
                    "exported_at": time.time(),
                    "policy_version": cfg.policy_version,
                },
                ensure_ascii=False,
                indent=2,
            ),
        )
        consents = store.connect().execute(
            "SELECT policy_version, categories, action, created_at FROM consents WHERE user_id=?",
            (user["id"],),
        ).fetchall()
        zf.writestr(
            "consents.json",
            json.dumps([dict(r) for r in consents], ensure_ascii=False, indent=2),
        )
        user_root = store.user_data_root(user["id"])
        if user_root.exists():
            for path in user_root.rglob("*"):
                if path.is_file():
                    zf.write(path, arcname=str(Path("data") / path.relative_to(user_root)))
        if store.get_meta("owner_user_id") == user["id"]:
            for name in ("profile/profile.json",):
                p = data_root() / name
                if p.is_file():
                    zf.write(p, arcname=name)
    store.audit("export", user["id"])
    return buf.getvalue()


def delete_user(cfg: AuthConfig, session: dict) -> dict:
    if not is_step_up_fresh(session, cfg):
        raise PermissionError("step_up_required")
    user = session["user"]
    uid = user["id"]
    revoke_all(uid)
    with store._LOCK:
        store.connect().execute(
            "UPDATE extension_grants SET revoked_at=? WHERE user_id=? AND revoked_at IS NULL",
            (time.time(), uid),
        )
        store.connect().execute(
            "UPDATE users SET deleted_at=?, email=NULL, name='deleted', picture='' WHERE id=?",
            (time.time(), uid),
        )
        store.connect().execute("DELETE FROM identities WHERE user_id=?", (uid,))
    user_root = store.user_data_root(uid)
    if user_root.exists():
        shutil.rmtree(user_root, ignore_errors=True)
    store.audit("erase", uid)
    return {"ok": True, "note": "Backups may retain residual data up to ~35 days per retention policy."}
