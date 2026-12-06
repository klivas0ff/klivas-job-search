from __future__ import annotations

import json
import time

from auth import store
from auth.config import AuthConfig

CATEGORIES = ("necessary", "preferences", "analytics", "marketing")


def default_choices() -> dict[str, bool]:
    return {
        "necessary": True,
        "preferences": False,
        "analytics": False,
        "marketing": False,
    }


def save_consent(
    cfg: AuthConfig,
    *,
    action: str,
    categories: dict[str, bool],
    user_id: str | None = None,
    region_hint: str = "",
) -> dict:
    cats = default_choices()
    for key in CATEGORIES:
        if key == "necessary":
            cats[key] = True
        elif key in categories:
            cats[key] = bool(categories[key])
    cid = store.new_id("c_")
    with store._LOCK:
        store.connect().execute(
            """INSERT INTO consents(id, user_id, policy_version, categories, action, region_hint, created_at)
               VALUES (?,?,?,?,?,?,?)""",
            (
                cid,
                user_id,
                cfg.policy_version,
                json.dumps(cats, ensure_ascii=False),
                action,
                region_hint[:64],
                time.time(),
            ),
        )
    store.audit("consent", user_id, {"action": action, "categories": cats, "region": region_hint})
    return {"id": cid, "policy_version": cfg.policy_version, "categories": cats, "action": action}


def latest_consent(user_id: str | None = None) -> dict | None:
    if user_id:
        row = store.connect().execute(
            "SELECT * FROM consents WHERE user_id=? ORDER BY created_at DESC LIMIT 1",
            (user_id,),
        ).fetchone()
    else:
        row = None
    if not row:
        return None
    return {
        "id": row["id"],
        "policy_version": row["policy_version"],
        "categories": json.loads(row["categories"]),
        "action": row["action"],
        "created_at": row["created_at"],
    }
