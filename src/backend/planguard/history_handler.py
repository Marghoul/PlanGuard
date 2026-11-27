"""Lambda `history`: read-only API for the dashboard, filtered by the caller's GitHub access.

GET /repos                 -> repositories the caller may see, with their latest score
GET /history?repo=o/n      -> analyses of one repository, newest first
GET /analysis/{id}         -> full analysis (findings, AI texts, cost, Mermaid)

Everyone sees only their own data: repositories (public or private) that their GitHub
account can access through PlanGuard App installations, plus their own manual uploads.
Anonymous callers get an empty list / 401 and are asked to sign in.
"""
from __future__ import annotations

import logging
import re

from . import apigw, auth, config, sessions, store

log = logging.getLogger()
log.setLevel(logging.INFO)

ID_RE = re.compile(r"^[0-9a-f]{16}$")
REPO_RE = re.compile(r"^[A-Za-z0-9_.-]{1,100}/[A-Za-z0-9_.-]{1,100}$")


def _visible(table: str, repo: str, session: dict | None) -> bool:
    item = store.get_repo(table, repo)
    return auth.can_view(repo, item.get("private") if item else None, session)


def handler(event, _context):
    route = apigw.route(event)
    table = config.env("TABLE_NAME")
    params = event.get("queryStringParameters") or {}
    session = sessions.current(event)

    if route == "GET /repos":
        if not session:
            return apigw.response(200, {"repos": [], "signed_in": False})
        repos = [r for r in store.list_repos(table) if auth.can_view(r["repo"], r.get("private"), session)]
        return apigw.response(200, {"repos": repos, "signed_in": True})

    if not session:
        return apigw.error(401, "Sign in with GitHub to see analyses", code="sign_in_required")

    if route == "GET /history":
        repo = params.get("repo", "")
        if not REPO_RE.match(repo):
            return apigw.error(400, "query parameter repo=owner/name is required")
        if not _visible(table, repo, session):
            return apigw.error(404, "repository not found or access denied")
        try:
            limit = max(1, min(100, int(params.get("limit", 50))))
        except ValueError:
            limit = 50
        return apigw.response(200, {"repo": repo, "items": store.list_history(table, repo, limit)})

    if route == "GET /analysis/{id}":
        analysis_id = (event.get("pathParameters") or {}).get("id", "")
        if not ID_RE.match(analysis_id):
            return apigw.error(400, "invalid analysis id")
        found = store.get_analysis(table, analysis_id)
        # Same 404 for "missing" and "forbidden": ids of private analyses are not confirmed.
        if not found or not _visible(table, found["meta"]["repo"], session):
            return apigw.error(404, "analysis not found or access denied")
        return apigw.response(200, found)

    return apigw.error(404, f"unknown route {route}")
