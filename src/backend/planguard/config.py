"""Runtime configuration: environment variables + SSM SecureString secrets (cached per container)."""
from __future__ import annotations

import os
import re
import time

PLACEHOLDER = "CHANGE_ME"
_CACHE_TTL = 300
_cache: dict[str, tuple[float, str]] = {}
BYOK_ID_RE = re.compile(r"^\d{1,20}$")


def env(name: str, default: str = "") -> str:
    return os.environ.get(name, default)


def env_int(name: str, default: int) -> int:
    try:
        return int(os.environ.get(name, default))
    except ValueError:
        return default


def _ssm():
    import boto3

    return boto3.client("ssm")


def _prefix() -> str:
    return env("SSM_PREFIX").rstrip("/")


def secrets(*names: str) -> dict[str, str]:
    """Read several secrets under SSM_PREFIX. Missing or placeholder values become ''."""
    now = time.time()
    missing = [n for n in names if n not in _cache or now - _cache[n][0] >= _CACHE_TTL]
    if missing:
        full = {f"{_prefix()}/{n}": n for n in missing}
        resp = _ssm().get_parameters(Names=list(full), WithDecryption=True)
        found = {p["Name"]: p["Value"] for p in resp.get("Parameters", [])}
        for path, name in full.items():
            value = found.get(path, "")
            _cache[name] = (now, "" if value in ("", PLACEHOLDER) else value)
    return {n: _cache[n][1] for n in names}


# --------------------------------------------------------------------------- BYOK (organisation's own Gemini key)

def _byok_name(installation_id: int) -> str:
    if not BYOK_ID_RE.match(str(installation_id)):
        raise ValueError("bad installation id")
    return f"{_prefix()}/byok/{installation_id}"


def byok_get(installation_id: int | None) -> str | None:
    if not installation_id:
        return None
    cache_key = f"byok/{installation_id}"
    cached = _cache.get(cache_key)
    if cached and time.time() - cached[0] < _CACHE_TTL:
        return cached[1] or None
    try:
        value = _ssm().get_parameter(Name=_byok_name(installation_id), WithDecryption=True)["Parameter"]["Value"]
    except Exception as exc:  # ParameterNotFound and friends
        if "ParameterNotFound" not in type(exc).__name__ and "ParameterNotFound" not in str(exc):
            raise
        value = ""
    _cache[cache_key] = (time.time(), value)
    return value or None


def byok_exists(installation_id: int) -> bool:
    try:
        _ssm().get_parameter(Name=_byok_name(installation_id), WithDecryption=False)
        return True
    except Exception as exc:
        if "ParameterNotFound" in type(exc).__name__ or "ParameterNotFound" in str(exc):
            return False
        raise


def byok_put(installation_id: int, key: str) -> None:
    _ssm().put_parameter(Name=_byok_name(installation_id), Value=key, Type="SecureString", Overwrite=True,
                         Description="PlanGuard: organisation's own Gemini API key")
    _cache.pop(f"byok/{installation_id}", None)


def byok_delete(installation_id: int) -> None:
    try:
        _ssm().delete_parameter(Name=_byok_name(installation_id))
    except Exception as exc:
        if "ParameterNotFound" not in type(exc).__name__ and "ParameterNotFound" not in str(exc):
            raise
    _cache.pop(f"byok/{installation_id}", None)
