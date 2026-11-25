"""Verification of GitHub Actions OIDC tokens.

The workflow requests a short-lived JWT from GitHub (permissions: id-token: write)
with audience "planguard". GitHub signs it; the claims say which repository,
ref and commit the run belongs to. This replaces a shared HMAC secret: a
repository can only ever obtain tokens that name itself.
"""
from __future__ import annotations

import json
import re
import time
import urllib.request

from . import jwt_rsa

ISSUER = "https://token.actions.githubusercontent.com"
JWKS_URL = ISSUER + "/.well-known/jwks"
LEEWAY_SECONDS = 60
JWKS_TTL_SECONDS = 3600
PR_REF_RE = re.compile(r"^refs/pull/(\d+)/(?:merge|head)$")

_jwks_cache: dict = {"at": 0.0, "keys": {}}


def parse_jwks(document: dict) -> dict[str, jwt_rsa.RSAPublicKey]:
    keys = {}
    for jwk in document.get("keys") or []:
        if jwk.get("kty") == "RSA" and jwk.get("kid") and jwk.get("n") and jwk.get("e"):
            keys[jwk["kid"]] = jwt_rsa.RSAPublicKey(jwt_rsa.b64url_uint(jwk["n"]), jwt_rsa.b64url_uint(jwk["e"]))
    return keys


def github_keys(force: bool = False) -> dict[str, jwt_rsa.RSAPublicKey]:
    now = time.time()
    if not force and _jwks_cache["keys"] and now - _jwks_cache["at"] < JWKS_TTL_SECONDS:
        return _jwks_cache["keys"]
    req = urllib.request.Request(JWKS_URL, headers={"User-Agent": "PlanGuard"})
    with urllib.request.urlopen(req, timeout=5) as resp:
        keys = parse_jwks(json.loads(resp.read().decode("utf-8")))
    _jwks_cache.update(at=now, keys=keys)
    return keys


def verify_actions_token(token: str, audience: str, keys: dict | None = None,
                         now: float | None = None) -> dict:
    """Verify signature and standard claims. Returns the claims or raises JWTError."""
    if keys is None:
        try:
            claims = jwt_rsa.verify(token, github_keys())
        except jwt_rsa.JWTError as exc:
            if "unknown signing key" not in str(exc):
                raise
            # GitHub rotated its keys: refresh the cache once.
            claims = jwt_rsa.verify(token, github_keys(force=True))
    else:
        claims = jwt_rsa.verify(token, keys)

    current = time.time() if now is None else now
    if claims.get("iss") != ISSUER:
        raise jwt_rsa.JWTError("unexpected issuer")
    aud = claims.get("aud")
    if audience not in (aud if isinstance(aud, list) else [aud]):
        raise jwt_rsa.JWTError("unexpected audience")
    if not isinstance(claims.get("exp"), (int, float)) or current > claims["exp"] + LEEWAY_SECONDS:
        raise jwt_rsa.JWTError("token expired")
    if isinstance(claims.get("nbf"), (int, float)) and current + LEEWAY_SECONDS < claims["nbf"]:
        raise jwt_rsa.JWTError("token not yet valid")
    if not isinstance(claims.get("repository"), str) or "/" not in claims["repository"]:
        raise jwt_rsa.JWTError("token has no repository claim")
    return claims


def pr_number(claims: dict) -> int | None:
    match = PR_REF_RE.match(str(claims.get("ref", "")))
    return int(match.group(1)) if match else None


def is_private(claims: dict) -> bool:
    """`repository_visibility` is public | private | internal."""
    return claims.get("repository_visibility") != "public"
