"""Lambda `account`: GitHub sign-in, App webhooks and per-installation settings.

GET    /auth/login              -> redirect to GitHub OAuth (GitHub App user authorization)
GET    /auth/callback           -> create a session, redirect back to the dashboard
POST   /auth/logout             -> delete the session
GET    /me                      -> current user, installations, repositories
GET    /settings                -> Gemini usage and key source per installation
PUT    /settings/gemini-key     -> {installation_id, key}: store the organisation's own Gemini key
DELETE /settings/gemini-key     -> ?installation_id=: remove it, fall back to the service quota
POST   /github/webhook          -> installation / installation_repositories events
"""
from __future__ import annotations

import json
import logging
import re
import urllib.error
import urllib.request

from . import apigw, auth, config, github, sessions, store, webhooks

log = logging.getLogger()
log.setLevel(logging.INFO)

GEMINI_KEY_RE = re.compile(r"^[A-Za-z0-9_.\-]{20,200}$")


def _dashboard() -> str:
    return config.env("DASHBOARD_URL").rstrip("/")


def _validate_gemini_key(key: str) -> bool:
    """Listing models costs no tokens and proves the key works."""
    req = urllib.request.Request("https://generativelanguage.googleapis.com/v1beta/models?pageSize=1",
                                 headers={"x-goog-api-key": key, "User-Agent": "PlanGuard"})
    try:
        with urllib.request.urlopen(req, timeout=8) as resp:
            return resp.status == 200
    except (urllib.error.URLError, TimeoutError):
        return False


# --------------------------------------------------------------------------- OAuth

def login(event):
    client_id = config.env("GITHUB_CLIENT_ID")
    secret = config.secrets("session_secret")["session_secret"]
    if not client_id or not secret:
        return apigw.error(503, "вход через GitHub ещё не настроен (GitHub App)")
    state = auth.sign_state(secret)
    return apigw.redirect(github.authorize_url(client_id, apigw.self_url(event) + "/auth/callback", state))


def callback(event):
    params = event.get("queryStringParameters") or {}
    s = config.secrets("session_secret", "github_client_secret")
    if not auth.verify_state(s["session_secret"], params.get("state", "")):
        return apigw.redirect(f"{_dashboard()}/#/login-error?reason=state")
    if not params.get("code"):
        return apigw.redirect(f"{_dashboard()}/#/login-error?reason=denied")
    try:
        user_token = github.exchange_code(config.env("GITHUB_CLIENT_ID"), s["github_client_secret"], params["code"],
                                          apigw.self_url(event) + "/auth/callback")
        profile = github.user_profile(user_token)
        installations, repos = github.user_installations(user_token, profile["login"])
    except (urllib.error.URLError, PermissionError, KeyError, ValueError) as exc:
        log.warning("github login failed: %s", exc)
        return apigw.redirect(f"{_dashboard()}/#/login-error?reason=github")

    session_id = auth.new_session_id()
    store.put_session(config.env("TABLE_NAME"), auth.session_key(session_id), {
        "login": profile["login"], "user_id": profile["id"], "name": profile["name"],
        "avatar_url": profile["avatar_url"], "repos": sorted(repos), "installations": installations,
    }, auth.SESSION_TTL_SECONDS)
    log.info("login %s: %d installations, %d repositories", profile["login"], len(installations), len(repos))
    # The token travels in the URL fragment, which browsers never send to servers;
    # the dashboard moves it to storage and wipes it from the address bar at once.
    return apigw.redirect(f"{_dashboard()}/#/login?token={session_id}")


def logout(event):
    token = auth.bearer_token(event.get("headers") or {})
    if token:
        store.delete_session(config.env("TABLE_NAME"), auth.session_key(token))
    return apigw.response(200, {"ok": True})


def me(session):
    return apigw.response(200, {
        "login": session["login"], "name": session.get("name"), "avatar_url": session.get("avatar_url"),
        "installations": session.get("installations") or [], "repos": session.get("repos") or [],
        "install_url": _install_url(),
    })


def _install_url() -> str:
    slug = config.env("GITHUB_APP_SLUG")
    return f"https://github.com/apps/{slug}/installations/new" if slug else ""


# --------------------------------------------------------------------------- settings (Gemini usage, BYOK)

def settings(session):
    table = config.env("TABLE_NAME")
    limit = config.env_int("AI_DAILY_LIMIT", 30)
    out = []
    for inst in session.get("installations") or []:
        has_key = config.byok_exists(inst["id"])
        out.append({
            **inst,
            "gemini_key": "own" if has_key else "service",
            "used_today": store.quota_used(table, f"inst:{inst['id']}"),
            "daily_limit": None if has_key else limit,
        })
    return apigw.response(200, {
        "installations": out,
        "manual": {"used_today": store.quota_used(table, f"user:{session['login']}"),
                   "daily_limit": config.env_int("MANUAL_AI_DAILY_LIMIT", 10)},
        "install_url": _install_url(),
    })


def put_key(event, session):
    data = apigw.json_body(event) or {}
    try:
        installation_id = int(data.get("installation_id"))
    except (TypeError, ValueError):
        return apigw.error(400, "installation_id is required")
    if not auth.can_manage(installation_id, session):
        return apigw.error(403, "менять ключ может владелец аккаунта или администратор организации")
    key = str(data.get("key", "")).strip()
    if not GEMINI_KEY_RE.match(key):
        return apigw.error(400, "ключ имеет неверный формат")
    if not _validate_gemini_key(key):
        return apigw.error(400, "Google не принял этот ключ")
    config.byok_put(installation_id, key)
    log.info("BYOK set for installation %s by %s", installation_id, session["login"])
    return apigw.response(200, {"ok": True, "gemini_key": "own"})


def delete_key(event, session):
    params = event.get("queryStringParameters") or {}
    try:
        installation_id = int(params.get("installation_id"))
    except (TypeError, ValueError):
        return apigw.error(400, "installation_id is required")
    if not auth.can_manage(installation_id, session):
        return apigw.error(403, "менять ключ может владелец аккаунта или администратор организации")
    config.byok_delete(installation_id)
    log.info("BYOK removed for installation %s by %s", installation_id, session["login"])
    return apigw.response(200, {"ok": True, "gemini_key": "service"})


# --------------------------------------------------------------------------- webhook

def webhook(event):
    body = apigw.raw_body(event)
    secret = config.secrets("webhook_secret")["webhook_secret"]
    if not webhooks.verify_signature(secret, body, apigw.header(event, "x-hub-signature-256")):
        return apigw.error(401, "bad webhook signature")
    name = apigw.header(event, "x-github-event") or ""
    if name == "ping":
        return apigw.response(200, {"ok": True, "pong": True})
    try:
        payload = json.loads(body)
    except ValueError:
        return apigw.error(400, "body must be JSON")
    change = webhooks.changes(name, payload)
    if change:
        store.apply_installation_change(config.env("TABLE_NAME"), change)
        log.info("webhook %s/%s installation=%s added=%d removed=%d", name, payload.get("action"),
                 change["installation"]["id"], len(change["added"]), len(change["removed"]))
    return apigw.response(200, {"ok": True})


# --------------------------------------------------------------------------- router

def handler(event, _context):
    route = apigw.route(event)
    if route == "GET /auth/login":
        return login(event)
    if route == "GET /auth/callback":
        return callback(event)
    if route == "POST /auth/logout":
        return logout(event)
    if route == "POST /github/webhook":
        return webhook(event)

    session = sessions.current(event)
    if not session:
        return apigw.error(401, "нужно войти через GitHub")
    if route == "GET /me":
        return me(session)
    if route == "GET /settings":
        return settings(session)
    if route == "PUT /settings/gemini-key":
        return put_key(event, session)
    if route == "DELETE /settings/gemini-key":
        return delete_key(event, session)
    return apigw.error(404, f"unknown route {route}")
