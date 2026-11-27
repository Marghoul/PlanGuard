"""GitHub REST client, GitHub App authentication and the user OAuth flow."""
from __future__ import annotations

import json
import logging
import time
import urllib.error
import urllib.parse
import urllib.request

from . import jwt_rsa
from .report import MARKER

log = logging.getLogger(__name__)
API = "https://api.github.com"
OAUTH_AUTHORIZE = "https://github.com/login/oauth/authorize"
OAUTH_TOKEN = "https://github.com/login/oauth/access_token"
STATUS_CONTEXT = "PlanGuard"
MAX_REPOS_PER_SESSION = 1000


class NotInstalled(Exception):
    """The PlanGuard GitHub App is not installed on the repository."""


def _request(method: str, url: str, token: str | None = None, body: dict | None = None,
             auth_scheme: str = "Bearer", timeout: float = 8.0, accept: str = "application/vnd.github+json"):
    headers = {
        "Accept": accept,
        "X-GitHub-Api-Version": "2022-11-28",
        "User-Agent": "PlanGuard",
    }
    if token:
        headers["Authorization"] = f"{auth_scheme} {token}"
    data = None
    if body is not None:
        headers["Content-Type"] = "application/json"
        data = json.dumps(body).encode("utf-8")
    req = urllib.request.Request(url if url.startswith("https://") else API + url, data=data, method=method,
                                 headers=headers)
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        raw = resp.read()
        return json.loads(raw) if raw else None


# --------------------------------------------------------------------------- installation-scoped client

class GitHubClient:
    """Calls made on behalf of an App installation (comments, statuses)."""

    def __init__(self, token: str, timeout: float = 8.0):
        self.token = token
        self.timeout = timeout

    def request(self, method: str, path: str, body: dict | None = None):
        return _request(method, path, self.token, body, timeout=self.timeout)

    _request = request

    def installation_repos(self, limit: int = 100) -> list[str]:
        """Repositories this installation token can access (GET /installation/repositories)."""
        data = self.request("GET", f"/installation/repositories?per_page={min(limit, 100)}") or {}
        return [r["full_name"] for r in data.get("repositories") or []]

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


# --------------------------------------------------------------------------- GitHub App

class GitHubApp:
    """Authenticates as the App (RS256 JWT) and mints short-lived installation tokens."""

    def __init__(self, app_id: str, private_key_pem: str):
        self.app_id = str(app_id)
        self.key = jwt_rsa.load_private_key(private_key_pem)
        self._tokens: dict[int, tuple[str, float]] = {}
        self._installations: dict[str, tuple[int, float]] = {}

    def jwt(self, now: float | None = None) -> str:
        issued = int(now if now is not None else time.time()) - 60  # tolerate clock drift
        return jwt_rsa.encode({"iat": issued, "exp": issued + 540, "iss": self.app_id}, self.key)

    def installation_for_repo(self, repo: str) -> int:
        cached = self._installations.get(repo)
        if cached and cached[1] > time.time():
            return cached[0]
        try:
            data = _request("GET", f"/repos/{repo}/installation", self.jwt())
        except urllib.error.HTTPError as exc:
            if exc.code == 404:
                raise NotInstalled(repo) from exc
            raise
        installation_id = int(data["id"])
        self._installations[repo] = (installation_id, time.time() + 600)
        return installation_id

    def installation_token(self, installation_id: int) -> str:
        cached = self._tokens.get(installation_id)
        if cached and cached[1] > time.time() + 300:
            return cached[0]
        data = _request("POST", f"/app/installations/{installation_id}/access_tokens", self.jwt())
        # Tokens live one hour; keep a safety margin instead of parsing expires_at.
        self._tokens[installation_id] = (data["token"], time.time() + 3300)
        return data["token"]

    def client_for_installation(self, installation_id: int) -> GitHubClient:
        return GitHubClient(self.installation_token(int(installation_id)))

    def client_for_repo(self, repo: str) -> tuple[GitHubClient, int]:
        installation_id = self.installation_for_repo(repo)
        return GitHubClient(self.installation_token(installation_id)), installation_id


# --------------------------------------------------------------------------- user OAuth ("Sign in with GitHub")

def authorize_url(client_id: str, redirect_uri: str, state: str) -> str:
    query = urllib.parse.urlencode({"client_id": client_id, "redirect_uri": redirect_uri, "state": state,
                                    "allow_signup": "false"})
    return f"{OAUTH_AUTHORIZE}?{query}"


def exchange_code(client_id: str, client_secret: str, code: str, redirect_uri: str) -> str:
    data = _request("POST", OAUTH_TOKEN, body={
        "client_id": client_id, "client_secret": client_secret, "code": code, "redirect_uri": redirect_uri,
    }, accept="application/json")
    token = (data or {}).get("access_token")
    if not token:
        raise PermissionError((data or {}).get("error_description") or "GitHub did not return an access token")
    return token


def user_profile(user_token: str) -> dict:
    data = _request("GET", "/user", user_token)
    return {"login": data["login"], "id": data["id"], "avatar_url": data.get("avatar_url", ""),
            "name": data.get("name") or data["login"]}


def _org_admin(user_token: str, org: str) -> bool:
    try:
        data = _request("GET", f"/user/memberships/orgs/{urllib.parse.quote(org)}", user_token)
    except urllib.error.HTTPError:
        return False
    return data.get("role") == "admin" and data.get("state") == "active"


def user_installations(user_token: str, login: str) -> tuple[list[dict], dict[str, bool]]:
    """Installations of this App the user can access, and the repositories in them.

    Returns (installations, repos) where repos maps "owner/name" -> private flag.
    """
    installations, repos = [], {}
    page = 1
    while page <= 10:
        data = _request("GET", f"/user/installations?per_page=100&page={page}", user_token) or {}
        batch = data.get("installations") or []
        for inst in batch:
            account = inst.get("account") or {}
            acc_login, acc_type = account.get("login", ""), account.get("type", "User")
            can_manage = acc_login.lower() == login.lower() if acc_type == "User" else _org_admin(user_token, acc_login)
            installations.append({"id": int(inst["id"]), "account": acc_login, "type": acc_type,
                                  "can_manage": can_manage})
        if len(batch) < 100:
            break
        page += 1
    for inst in installations:
        page, count = 1, 0
        while page <= 10 and len(repos) < MAX_REPOS_PER_SESSION:
            data = _request("GET", f"/user/installations/{inst['id']}/repositories?per_page=100&page={page}",
                            user_token) or {}
            batch = data.get("repositories") or []
            for r in batch:
                repos[r["full_name"]] = bool(r.get("private", True))
            count += len(batch)
            if len(batch) < 100:
                break
            page += 1
        inst["repos"] = count
    return installations, repos


def safe_call(fn, *args, **kwargs) -> str:
    """Run a GitHub call; never let GitHub errors fail the analysis."""
    try:
        result = fn(*args, **kwargs)
        return result if isinstance(result, str) else "ok"
    except urllib.error.HTTPError as exc:
        log.warning("github %s failed: HTTP %s %s", getattr(fn, "__name__", fn), exc.code, exc.reason)
        return f"error: HTTP {exc.code}"
    except (urllib.error.URLError, TimeoutError, ValueError) as exc:
        log.warning("github %s failed: %s", getattr(fn, "__name__", fn), exc)
        return "error"
