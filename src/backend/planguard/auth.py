"""Dashboard sessions, OAuth state and repository visibility rules (pure, no AWS)."""
from __future__ import annotations

import hashlib
import hmac
import json
import secrets
import time

from .jwt_rsa import b64url_decode, b64url_encode

SESSION_TTL_SECONDS = 8 * 3600
STATE_TTL_SECONDS = 600


def new_session_id() -> str:
    return secrets.token_urlsafe(32)


def session_key(session_id: str) -> str:
    """Sessions are stored by hash, so a leaked table dump cannot be replayed as bearer tokens."""
    return hashlib.sha256(session_id.encode("utf-8")).hexdigest()


MAX_BEARER_LENGTH = 8192  # GitHub OIDC JWTs are ~1-2 KB; session ids are 43 chars


def bearer_token(headers: dict) -> str | None:
    value = (headers or {}).get("authorization") or (headers or {}).get("Authorization") or ""
    if value.lower().startswith("bearer "):
        token = value[7:].strip()
        return token if 20 <= len(token) <= MAX_BEARER_LENGTH else None
    return None


def sign_state(secret: str, return_to: str = "", now: float | None = None) -> str:
    payload = b64url_encode(json.dumps({
        "n": secrets.token_urlsafe(12), "t": int(now if now is not None else time.time()), "r": return_to[:200],
    }).encode())
    mac = hmac.new(secret.encode(), payload.encode(), hashlib.sha256).hexdigest()
    return f"{payload}.{mac}"


def verify_state(secret: str, state: str, now: float | None = None) -> dict | None:
    try:
        payload, mac = state.rsplit(".", 1)
    except (AttributeError, ValueError):
        return None
    expected = hmac.new(secret.encode(), payload.encode(), hashlib.sha256).hexdigest()
    if not secret or not hmac.compare_digest(expected, mac):
        return None
    try:
        data = json.loads(b64url_decode(payload))
    except ValueError:
        return None
    current = time.time() if now is None else now
    if not isinstance(data, dict) or current - int(data.get("t", 0)) > STATE_TTL_SECONDS:
        return None
    return data


def manual_repo(login: str) -> str:
    return f"manual/{login}"


def can_view(repo: str, private: object, session: dict | None) -> bool:
    """Visibility of a repository's analyses on the dashboard: everyone sees only their own.

    * anonymous visitors: nothing;
    * manual uploads: only the user who made them;
    * repositories (public or private): only users whose GitHub access, as reported by GitHub
      at sign-in for the PlanGuard App installations, includes the repository.

    `private` is kept in the signature for callers and future policies; visibility no longer
    depends on it, so a public repository is not shown to strangers either.
    """
    if not session:
        return False
    if repo.startswith("manual/"):
        return repo == manual_repo(session["login"])
    return repo in set(session.get("repos") or [])


def merge_repos(current: list[str], added: list[str], removed: list[str]) -> list[str]:
    """Session repository list after an installation webhook (pure helper)."""
    return sorted((set(current) | set(added)) - set(removed))


def can_manage(installation_id: int, session: dict | None) -> bool:
    if not session:
        return False
    return any(int(i["id"]) == int(installation_id) and i.get("can_manage")
               for i in session.get("installations") or [])
