"""API Gateway HTTP API (payload v2) helpers."""
from __future__ import annotations

import base64
import json
from decimal import Decimal


def _default(value):
    if isinstance(value, Decimal):
        return int(value) if value == value.to_integral_value() else float(value)
    if isinstance(value, set):
        return sorted(value)
    raise TypeError(f"not serializable: {type(value).__name__}")


def response(status: int, body: dict) -> dict:
    return {
        "statusCode": status,
        "headers": {"Content-Type": "application/json; charset=utf-8", "Cache-Control": "no-store"},
        "body": json.dumps(body, ensure_ascii=False, default=_default),
    }


def error(status: int, message: str, **extra) -> dict:
    return response(status, {"error": message, **extra})


def redirect(location: str) -> dict:
    return {"statusCode": 302, "headers": {"Location": location, "Cache-Control": "no-store"}, "body": ""}


def json_body(event: dict) -> dict | None:
    try:
        data = json.loads(raw_body(event) or b"{}")
    except ValueError:
        return None
    return data if isinstance(data, dict) else None


def self_url(event: dict) -> str:
    """Base URL of this API as seen by the caller (used for the OAuth redirect URI)."""
    domain = (event.get("requestContext") or {}).get("domainName", "")
    return f"https://{domain}" if domain else ""


def raw_body(event: dict) -> bytes:
    body = event.get("body") or ""
    if event.get("isBase64Encoded"):
        return base64.b64decode(body)
    return body.encode("utf-8")


def header(event: dict, name: str) -> str | None:
    headers = event.get("headers") or {}
    return headers.get(name.lower()) or headers.get(name)


def route(event: dict) -> str:
    return event.get("routeKey") or f"{event.get('requestContext', {}).get('http', {}).get('method')} {event.get('rawPath')}"
