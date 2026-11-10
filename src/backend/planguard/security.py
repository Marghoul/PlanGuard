"""HMAC request signing shared with the GitHub Action.

signature = "sha256=" + hex(HMAC_SHA256(secret, f"{timestamp}." + raw_body))
"""
from __future__ import annotations

import hashlib
import hmac
import time

MAX_SKEW_SECONDS = 300


def sign(secret: str, timestamp: str, body: bytes) -> str:
    digest = hmac.new(secret.encode("utf-8"), timestamp.encode("utf-8") + b"." + body, hashlib.sha256)
    return "sha256=" + digest.hexdigest()


def verify(secret: str, timestamp: str | None, signature: str | None, body: bytes,
           now: float | None = None) -> tuple[bool, str]:
    if not secret:
        return False, "HMAC secret is not configured on the server"
    if not timestamp or not signature:
        return False, "missing X-PlanGuard-Timestamp or X-PlanGuard-Signature header"
    try:
        ts = int(timestamp)
    except ValueError:
        return False, "invalid timestamp"
    current = int(time.time() if now is None else now)
    if abs(current - ts) > MAX_SKEW_SECONDS:
        return False, "timestamp is outside the allowed 5 minute window"
    if not hmac.compare_digest(sign(secret, timestamp, body), signature.strip()):
        return False, "signature mismatch"
    return True, "ok"
