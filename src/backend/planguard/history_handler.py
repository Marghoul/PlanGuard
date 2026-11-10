"""Lambda `history`: read-only API for the dashboard.

GET /repos                 -> repositories with their latest score
GET /history?repo=o/n      -> analyses of one repository, newest first
GET /analysis/{id}         -> full analysis (findings, AI texts, cost, Mermaid)
"""
from __future__ import annotations

import logging
import re

from . import apigw, config, store

log = logging.getLogger()
log.setLevel(logging.INFO)

ID_RE = re.compile(r"^[0-9a-f]{16}$")
REPO_RE = re.compile(r"^[A-Za-z0-9_.-]{1,100}/[A-Za-z0-9_.-]{1,100}$")


def handler(event, _context):
    route = apigw.route(event)
    table = config.env("TABLE_NAME")
    params = event.get("queryStringParameters") or {}

    if route == "GET /repos":
        return apigw.response(200, {"repos": store.list_repos(table)})

    if route == "GET /history":
        repo = params.get("repo", "")
        if not REPO_RE.match(repo):
            return apigw.error(400, "query parameter repo=owner/name is required")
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
        return apigw.response(200, found) if found else apigw.error(404, "analysis not found")

    return apigw.error(404, f"unknown route {route}")
