"""Runtime configuration: environment variables + SSM SecureString secrets (cached per container)."""
from __future__ import annotations

import os
import time

PLACEHOLDER = "CHANGE_ME"
SECRET_NAMES = ("gemini_api_key", "github_token", "hmac_secret")
_CACHE_TTL = 300
_cache: dict = {"at": 0.0, "values": {}}


def env(name: str, default: str = "") -> str:
    return os.environ.get(name, default)


def env_int(name: str, default: int) -> int:
    try:
        return int(os.environ.get(name, default))
    except ValueError:
        return default


def secrets() -> dict[str, str]:
    """Secrets from SSM Parameter Store. Placeholder values are treated as missing."""
    now = time.time()
    if _cache["values"] and now - _cache["at"] < _CACHE_TTL:
        return _cache["values"]
    import boto3

    prefix = env("SSM_PREFIX").rstrip("/")
    names = {key: f"{prefix}/{key}" for key in SECRET_NAMES}
    resp = boto3.client("ssm").get_parameters(Names=list(names.values()), WithDecryption=True)
    by_name = {p["Name"]: p["Value"] for p in resp.get("Parameters", [])}
    values = {key: ("" if by_name.get(name, "") in ("", PLACEHOLDER) else by_name[name]) for key, name in names.items()}
    _cache.update(at=now, values=values)
    return values
