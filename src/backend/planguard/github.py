"""Minimal GitHub REST client: sticky PR comment + commit status."""
from __future__ import annotations

import json
import logging
import urllib.error
import urllib.request

from .report import MARKER

log = logging.getLogger(__name__)
API = "https://api.github.com"
STATUS_CONTEXT = "PlanGuard"


class GitHubClient:
    def __init__(self, token: str, timeout: float = 8.0):
        self.token = token
        self.timeout = timeout

    def _request(self, method: str, path: str, body: dict | None = None):
        req = urllib.request.Request(
            API + path,
            data=json.dumps(body).encode("utf-8") if body is not None else None,
            method=method,
            headers={
                "Authorization": f"Bearer {self.token}",
                "Accept": "application/vnd.github+json",
                "X-GitHub-Api-Version": "2022-11-28",
                "User-Agent": "PlanGuard",
                "Content-Type": "application/json",
            },
        )
        with urllib.request.urlopen(req, timeout=self.timeout) as resp:
            raw = resp.read()
            return json.loads(raw) if raw else None

    def set_status(self, repo: str, sha: str, state: str, description: str, target_url: str = "") -> None:
        body = {"state": state, "context": STATUS_CONTEXT, "description": description[:140]}
        if target_url:
            body["target_url"] = target_url
        self._request("POST", f"/repos/{repo}/statuses/{sha}", body)

    def upsert_comment(self, repo: str, pr: int, markdown: str) -> str:
        """Update the existing PlanGuard comment or create one. Returns 'created'/'updated'."""
        page = 1
        while page <= 5:
            comments = self._request("GET", f"/repos/{repo}/issues/{pr}/comments?per_page=100&page={page}") or []
            for c in comments:
                if MARKER in (c.get("body") or ""):
                    self._request("PATCH", f"/repos/{repo}/issues/comments/{c['id']}", {"body": markdown})
                    return "updated"
            if len(comments) < 100:
                break
            page += 1
        self._request("POST", f"/repos/{repo}/issues/{pr}/comments", {"body": markdown})
        return "created"


def safe_call(fn, *args, **kwargs) -> str:
    """Run a GitHub call; never let GitHub errors fail the analysis."""
    try:
        result = fn(*args, **kwargs)
        return result if isinstance(result, str) else "ok"
    except urllib.error.HTTPError as exc:
        log.warning("github %s failed: HTTP %s %s", fn.__name__, exc.code, exc.reason)
        return f"error: HTTP {exc.code}"
    except (urllib.error.URLError, TimeoutError, ValueError) as exc:
        log.warning("github %s failed: %s", fn.__name__, exc)
        return "error"
