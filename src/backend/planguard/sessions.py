"""Load the dashboard session for an API Gateway event (shared by all handlers)."""
from __future__ import annotations

from . import auth, config, store


def current(event: dict) -> dict | None:
    token = auth.bearer_token(event.get("headers") or {})
    if not token:
        return None
    return store.get_session(config.env("TABLE_NAME"), auth.session_key(token))
