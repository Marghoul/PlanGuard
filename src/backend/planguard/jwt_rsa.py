"""Minimal RS256 JWT signing/verification in pure Python (no third-party packages).

Used for:
* signing GitHub App JWTs with the App private key (PKCS#1 or PKCS#8 PEM);
* verifying GitHub Actions OIDC tokens against GitHub's JWKS.

RSASSA-PKCS1-v1_5 with SHA-256, as specified in RFC 8017 section 8.2.
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import json
from dataclasses import dataclass

# DER-encoded DigestInfo prefix for SHA-256 (RFC 8017, section 9.2, note 1).
SHA256_DIGEST_INFO = bytes.fromhex("3031300d060960864801650304020105000420")


class JWTError(ValueError):
    """Malformed, unsigned or invalid token."""


# --------------------------------------------------------------------------- base64url

def b64url_encode(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def b64url_decode(text: str) -> bytes:
    padded = text + "=" * (-len(text) % 4)
    try:
        return base64.urlsafe_b64decode(padded.encode("ascii"))
    except (ValueError, UnicodeEncodeError) as exc:
        raise JWTError("invalid base64url") from exc


def b64url_uint(text: str) -> int:
    return int.from_bytes(b64url_decode(text), "big")


# --------------------------------------------------------------------------- keys

@dataclass(frozen=True)
class RSAPublicKey:
    n: int
    e: int

    @property
    def size(self) -> int:
        return (self.n.bit_length() + 7) // 8


@dataclass(frozen=True)
class RSAPrivateKey:
    n: int
    e: int
    d: int
    p: int
    q: int
    dp: int
    dq: int
    qinv: int

    @property
    def public(self) -> RSAPublicKey:
        return RSAPublicKey(self.n, self.e)


def _der_read(data: bytes, pos: int) -> tuple[int, bytes, int]:
    if pos + 2 > len(data):
        raise JWTError("truncated DER")
    tag = data[pos]
    length = data[pos + 1]
    pos += 2
    if length & 0x80:
        count = length & 0x7F
        if count == 0 or count > 4 or pos + count > len(data):
            raise JWTError("unsupported DER length")
        length = int.from_bytes(data[pos:pos + count], "big")
        pos += count
    if pos + length > len(data):
        raise JWTError("truncated DER value")
    return tag, data[pos:pos + length], pos + length


def _der_sequence(content: bytes) -> list[tuple[int, bytes]]:
    items, pos = [], 0
    while pos < len(content):
        tag, value, pos = _der_read(content, pos)
        items.append((tag, value))
    return items


def load_private_key(pem: str) -> RSAPrivateKey:
    """Parse an RSA private key in PKCS#1 ("RSA PRIVATE KEY") or PKCS#8 ("PRIVATE KEY") PEM."""
    text = (pem or "").strip().replace("\\n", "\n")
    body = "".join(line.strip() for line in text.splitlines() if line and not line.startswith("-----"))
    try:
        der = base64.b64decode(body, validate=False)
    except ValueError as exc:
        raise JWTError("private key is not valid PEM") from exc
    tag, content, _ = _der_read(der, 0)
    if tag != 0x30:
        raise JWTError("private key: expected DER SEQUENCE")
    items = _der_sequence(content)
    if "BEGIN PRIVATE KEY" in text or (len(items) == 3 and items[2][0] == 0x04):
        # PKCS#8: version, AlgorithmIdentifier, OCTET STRING { RSAPrivateKey }
        tag, content, _ = _der_read(items[2][1], 0)
        items = _der_sequence(content)
    ints = [int.from_bytes(value, "big") for tag, value in items if tag == 0x02]
    if len(ints) < 9:
        raise JWTError("private key: not an RSA key")
    _, n, e, d, p, q, dp, dq, qinv = ints[:9]
    return RSAPrivateKey(n, e, d, p, q, dp, dq, qinv)


# --------------------------------------------------------------------------- PKCS#1 v1.5

def _emsa_pkcs1_v15(message: bytes, size: int) -> bytes:
    t = SHA256_DIGEST_INFO + hashlib.sha256(message).digest()
    if size < len(t) + 11:
        raise JWTError("RSA key too small")
    return b"\x00\x01" + b"\xff" * (size - len(t) - 3) + b"\x00" + t


def rsa_sign(key: RSAPrivateKey, message: bytes) -> bytes:
    size = key.public.size
    m = int.from_bytes(_emsa_pkcs1_v15(message, size), "big")
    # Chinese remainder theorem: ~4x faster than pow(m, d, n).
    s1 = pow(m, key.dp, key.p)
    s2 = pow(m, key.dq, key.q)
    h = (key.qinv * (s1 - s2)) % key.p
    s = s2 + h * key.q
    return s.to_bytes(size, "big")


def rsa_verify(key: RSAPublicKey, message: bytes, signature: bytes) -> bool:
    size = key.size
    if len(signature) != size:
        return False
    s = int.from_bytes(signature, "big")
    if s >= key.n:
        return False
    em = pow(s, key.e, key.n).to_bytes(size, "big")
    return hmac.compare_digest(em, _emsa_pkcs1_v15(message, size))


# --------------------------------------------------------------------------- JWT

def encode(payload: dict, key: RSAPrivateKey, headers: dict | None = None) -> str:
    header = {"alg": "RS256", "typ": "JWT", **(headers or {})}
    signing_input = (
        b64url_encode(json.dumps(header, separators=(",", ":")).encode())
        + "."
        + b64url_encode(json.dumps(payload, separators=(",", ":")).encode())
    )
    return signing_input + "." + b64url_encode(rsa_sign(key, signing_input.encode("ascii")))


def decode_unverified(token: str) -> tuple[dict, dict, bytes, bytes]:
    """Split a JWT. Returns (header, payload, signing_input, signature). Does NOT verify."""
    parts = (token or "").split(".")
    if len(parts) != 3:
        raise JWTError("token must have three parts")
    try:
        header = json.loads(b64url_decode(parts[0]))
        payload = json.loads(b64url_decode(parts[1]))
    except ValueError as exc:
        raise JWTError("token is not valid JSON") from exc
    if not isinstance(header, dict) or not isinstance(payload, dict):
        raise JWTError("token header/payload must be objects")
    return header, payload, f"{parts[0]}.{parts[1]}".encode("ascii"), b64url_decode(parts[2])


def verify(token: str, keys: dict[str, RSAPublicKey]) -> dict:
    """Verify an RS256 signature with a key chosen by `kid`. Returns the payload (claims unchecked)."""
    header, payload, signing_input, signature = decode_unverified(token)
    if header.get("alg") != "RS256":
        raise JWTError("only RS256 tokens are accepted")
    key = keys.get(str(header.get("kid", "")))
    if key is None:
        raise JWTError("unknown signing key (kid)")
    if not rsa_verify(key, signing_input, signature):
        raise JWTError("bad signature")
    return payload
