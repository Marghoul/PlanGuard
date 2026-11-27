"""GitHub App webhook parsing (pure): which repositories were connected or disconnected."""
from __future__ import annotations

import hashlib
import hmac

HANDLED_EVENTS = {"installation", "installation_repositories"}


def verify_signature(secret: str, body: bytes, signature: str | None) -> bool:
    if not secret or not signature or not signature.startswith("sha256="):
        return False
    expected = "sha256=" + hmac.new(secret.encode("utf-8"), body, hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, signature.strip())


def _repos(items) -> dict[str, bool]:
    return {r["full_name"]: bool(r.get("private", True)) for r in items or [] if isinstance(r, dict) and r.get("full_name")}


def sender(payload: dict) -> str:
    """GitHub login of the user who triggered the event (e.g. who installed the App)."""
    return str((payload.get("sender") or {}).get("login", ""))


def changes(event: str, payload: dict) -> dict | None:
    """Normalise an installation event.

    Returns {"installation": {...}, "status": active|deleted|suspended,
             "added": {repo: private}, "removed": [repo]} or None for other events.
    """
    if event not in HANDLED_EVENTS:
        return None
    inst = payload.get("installation") or {}
    account = inst.get("account") or {}
    info = {"id": int(inst.get("id", 0)), "account": account.get("login", ""), "type": account.get("type", "User")}
    action = payload.get("action", "")
    if event == "installation":
        if action == "deleted":
            return {"installation": info, "status": "deleted", "added": {},
                    "removed": list(_repos(payload.get("repositories"))), "onboard": []}
        status = "suspended" if action == "suspend" else "active"
        added = _repos(payload.get("repositories"))
        # Who gets an onboarding PR: repos of a new installation; after the owner accepts new
        # permissions (e.g. Workflows: write) every repo of the installation is (re)checked.
        if action == "created":
            onboard: list | None = list(added)
        elif action == "new_permissions_accepted":
            onboard = None  # None = list the installation's repositories via the API
        else:
            onboard = []
        return {"installation": info, "status": status, "added": added, "removed": [], "onboard": onboard}
    added = _repos(payload.get("repositories_added"))
    return {"installation": info, "status": "active", "added": added,
            "removed": list(_repos(payload.get("repositories_removed"))),
            "onboard": list(added) if payload.get("action") == "added" else []}
