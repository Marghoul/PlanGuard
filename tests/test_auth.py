"""Tests for authentication pieces: RS256 JWT, GitHub OIDC claims, sessions, webhooks, Gemini budget."""
import hashlib
import hmac
import os
import random
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "src", "backend"))

from planguard import ai_budget, auth, engine, jwt_rsa, oidc, report, webhooks  # noqa: E402

AUD = "planguard"
NOW = 1_800_000_000


# --------------------------------------------------------------------------- test RSA key (pure Python)

def _is_probable_prime(n: int, rng: random.Random) -> bool:
    if n < 2:
        return False
    for p in (2, 3, 5, 7, 11, 13, 17, 19, 23, 29):
        if n % p == 0:
            return n == p
    d, r = n - 1, 0
    while d % 2 == 0:
        d //= 2
        r += 1
    for _ in range(20):
        x = pow(rng.randrange(2, n - 1), d, n)
        if x in (1, n - 1):
            continue
        for _ in range(r - 1):
            x = pow(x, 2, n)
            if x == n - 1:
                break
        else:
            return False
    return True


def _prime(bits: int, rng: random.Random) -> int:
    while True:
        candidate = rng.getrandbits(bits) | (1 << (bits - 1)) | 1
        if _is_probable_prime(candidate, rng):
            return candidate


def make_key(seed: int = 7) -> jwt_rsa.RSAPrivateKey:
    rng = random.Random(seed)
    e = 65537
    while True:
        p, q = _prime(512, rng), _prime(512, rng)
        phi = (p - 1) * (q - 1)
        if p != q and phi % e:
            break
    d = pow(e, -1, phi)
    return jwt_rsa.RSAPrivateKey(p * q, e, d, p, q, d % (p - 1), d % (q - 1), pow(q, -1, p))


KEY = make_key()
OTHER_KEY = make_key(seed=11)
KEYS = {"k1": KEY.public}


def _der_int(value: int) -> bytes:
    raw = value.to_bytes((value.bit_length() + 8) // 8 or 1, "big")
    return b"\x02" + _der_len(len(raw)) + raw


def _der_len(n: int) -> bytes:
    if n < 0x80:
        return bytes([n])
    raw = n.to_bytes((n.bit_length() + 7) // 8, "big")
    return bytes([0x80 | len(raw)]) + raw


def pkcs1_pem(key: jwt_rsa.RSAPrivateKey) -> str:
    import base64

    body = b"".join(_der_int(v) for v in (0, key.n, key.e, key.d, key.p, key.q, key.dp, key.dq, key.qinv))
    der = b"\x30" + _der_len(len(body)) + body
    b64 = base64.b64encode(der).decode()
    lines = [b64[i:i + 64] for i in range(0, len(b64), 64)]
    return "-----BEGIN RSA PRIVATE KEY-----\n" + "\n".join(lines) + "\n-----END RSA PRIVATE KEY-----\n"


def actions_token(key=KEY, kid="k1", **overrides):
    claims = {
        "iss": oidc.ISSUER, "aud": AUD, "exp": NOW + 300, "nbf": NOW - 10, "iat": NOW - 10,
        "repository": "Marghoul/PlanGuard", "repository_visibility": "public",
        "ref": "refs/pull/7/merge", "run_id": "123", "event_name": "pull_request",
    }
    claims.update(overrides)
    return jwt_rsa.encode(claims, key, {"kid": kid})


# --------------------------------------------------------------------------- tests

class JwtTest(unittest.TestCase):
    def test_sign_verify_roundtrip(self):
        token = jwt_rsa.encode({"iss": "123"}, KEY, {"kid": "k1"})
        self.assertEqual(jwt_rsa.verify(token, KEYS), {"iss": "123"})

    def test_pem_parsing_matches_key(self):
        self.assertEqual(jwt_rsa.load_private_key(pkcs1_pem(KEY)), KEY)

    def test_rejects_tampering_wrong_key_and_alg(self):
        token = jwt_rsa.encode({"iss": "123"}, KEY, {"kid": "k1"})
        h, p, s = token.split(".")
        forged_payload = jwt_rsa.b64url_encode(b'{"iss":"999"}')
        with self.assertRaises(jwt_rsa.JWTError):
            jwt_rsa.verify(f"{h}.{forged_payload}.{s}", KEYS)
        with self.assertRaises(jwt_rsa.JWTError):
            jwt_rsa.verify(jwt_rsa.encode({"a": 1}, OTHER_KEY, {"kid": "k1"}), KEYS)
        none_header = jwt_rsa.b64url_encode(b'{"alg":"none","kid":"k1"}')
        with self.assertRaises(jwt_rsa.JWTError):
            jwt_rsa.verify(f"{none_header}.{p}.", KEYS)
        with self.assertRaises(jwt_rsa.JWTError):
            jwt_rsa.verify("not-a-jwt", KEYS)


class OidcTest(unittest.TestCase):
    def test_valid_token(self):
        claims = oidc.verify_actions_token(actions_token(), AUD, keys=KEYS, now=NOW)
        self.assertEqual(claims["repository"], "Marghoul/PlanGuard")
        self.assertEqual(oidc.pr_number(claims), 7)
        self.assertFalse(oidc.is_private(claims))

    def test_rejections(self):
        cases = {
            "issuer": actions_token(iss="https://evil.example"),
            "audience": actions_token(aud="something-else"),
            "expired": actions_token(exp=NOW - 3600),
            "no repo": actions_token(repository=""),
            "unknown kid": actions_token(kid="other"),
        }
        for name, token in cases.items():
            with self.subTest(name), self.assertRaises(jwt_rsa.JWTError):
                oidc.verify_actions_token(token, AUD, keys=KEYS, now=NOW)

    def test_private_and_non_pr(self):
        claims = oidc.verify_actions_token(
            actions_token(repository_visibility="private", ref="refs/heads/main"), AUD, keys=KEYS, now=NOW)
        self.assertTrue(oidc.is_private(claims))
        self.assertIsNone(oidc.pr_number(claims))

    def test_jwks_parsing(self):
        jwk = {"kty": "RSA", "kid": "x", "n": jwt_rsa.b64url_encode(KEY.n.to_bytes(KEY.public.size, "big")),
               "e": "AQAB"}
        self.assertEqual(oidc.parse_jwks({"keys": [jwk, {"kty": "EC"}]}), {"x": KEY.public})


class VisibilityTest(unittest.TestCase):
    session = {"login": "alice", "repos": ["acme/infra"]}

    def test_rules(self):
        # Everyone sees only their own repositories, public ones included.
        self.assertFalse(auth.can_view("octo/public", False, None))          # anonymous: nothing
        self.assertFalse(auth.can_view("octo/public", False, self.session))  # public but not hers
        self.assertTrue(auth.can_view("acme/infra", False, self.session))    # public and hers
        self.assertTrue(auth.can_view("acme/infra", True, self.session))
        self.assertFalse(auth.can_view("acme/infra", True, None))
        self.assertFalse(auth.can_view("acme/secret", True, self.session))
        self.assertTrue(auth.can_view("manual/alice", True, self.session))
        self.assertFalse(auth.can_view("manual/bob", True, self.session))
        self.assertFalse(auth.can_view("manual/alice", True, None))

    def test_merge_repos(self):
        self.assertEqual(auth.merge_repos(["a/x", "a/y"], ["a/z", "a/x"], ["a/y"]), ["a/x", "a/z"])
        self.assertEqual(auth.merge_repos([], [], []), [])

    def test_can_manage(self):
        session = {"installations": [{"id": 5, "can_manage": True}, {"id": 6, "can_manage": False}]}
        self.assertTrue(auth.can_manage(5, session))
        self.assertFalse(auth.can_manage(6, session))
        self.assertFalse(auth.can_manage(5, None))

    def test_state(self):
        state = auth.sign_state("secret", now=NOW)
        self.assertIsNotNone(auth.verify_state("secret", state, now=NOW + 60))
        self.assertIsNone(auth.verify_state("secret", state, now=NOW + 3600))
        self.assertIsNone(auth.verify_state("other", state, now=NOW))
        self.assertIsNone(auth.verify_state("secret", state + "x", now=NOW))
        self.assertIsNone(auth.verify_state("secret", "garbage", now=NOW))

    def test_bearer_and_session_key(self):
        sid = auth.new_session_id()
        self.assertEqual(auth.bearer_token({"authorization": f"Bearer {sid}"}), sid)
        jwt = actions_token()  # real-size OIDC token (well over 200 chars)
        self.assertGreater(len(jwt), 200)
        self.assertEqual(auth.bearer_token({"authorization": f"Bearer {jwt}"}), jwt)
        self.assertIsNone(auth.bearer_token({"authorization": "Basic abc"}))
        self.assertIsNone(auth.bearer_token({}))
        self.assertNotEqual(auth.session_key(sid), sid)
        self.assertEqual(len(auth.session_key(sid)), 64)


class WebhookTest(unittest.TestCase):
    def test_signature(self):
        body = b'{"action":"created"}'
        sig = "sha256=" + hmac.new(b"whsec", body, hashlib.sha256).hexdigest()
        self.assertTrue(webhooks.verify_signature("whsec", body, sig))
        self.assertFalse(webhooks.verify_signature("whsec", body + b" ", sig))
        self.assertFalse(webhooks.verify_signature("", body, sig))
        self.assertFalse(webhooks.verify_signature("whsec", body, None))

    def test_installation_events(self):
        inst = {"id": 42, "account": {"login": "acme", "type": "Organization"}}
        created = webhooks.changes("installation", {
            "action": "created", "installation": inst,
            "repositories": [{"full_name": "acme/infra", "private": True}, {"full_name": "acme/site", "private": False}],
        })
        self.assertEqual(created["status"], "active")
        self.assertEqual(created["added"], {"acme/infra": True, "acme/site": False})
        self.assertEqual(created["installation"], {"id": 42, "account": "acme", "type": "Organization"})

        changed = webhooks.changes("installation_repositories", {
            "action": "removed", "installation": inst,
            "repositories_added": [], "repositories_removed": [{"full_name": "acme/site", "private": False}],
        })
        self.assertEqual(changed["removed"], ["acme/site"])

        deleted = webhooks.changes("installation", {"action": "deleted", "installation": inst,
                                                    "repositories": [{"full_name": "acme/infra"}]})
        self.assertEqual((deleted["status"], deleted["removed"]), ("deleted", ["acme/infra"]))
        self.assertIsNone(webhooks.changes("push", {}))


class AiBudgetTest(unittest.TestCase):
    def setUp(self):
        import json

        with open(os.path.join(ROOT, "tests", "fixtures", "plan_risky.json"), encoding="utf-8") as fh:
            self.plan = json.load(fh)
        self.analysis = engine.analyze(self.plan)
        self.resources = engine.ai_context(self.plan, self.analysis)
        self.cache, self.calls, self.quota_left = {}, [], 1

    def take(self):
        if self.quota_left <= 0:
            return False
        self.quota_left -= 1
        return True

    def explain(self, analysis, resources, key, model):
        self.calls.append(key)
        return {"summary": "ok", "items": [], "model": model}

    def run_budget(self, service="svc", byok=None, analysis=None):
        return ai_budget.explain_with_budget(
            analysis or self.analysis, self.resources, model="m", service_key=service, byok_key=byok,
            quota_take=self.take, cache_get=self.cache.get, cache_put=self.cache.__setitem__,
            explain_fn=self.explain)

    def test_quota_then_cache(self):
        self.assertEqual(self.run_budget()[1], "service")
        self.assertEqual(self.run_budget()[1], "cache")        # same plan: no second call
        self.assertEqual(self.calls, ["svc"])

    def test_quota_exhausted(self):
        self.quota_left = 0
        self.assertEqual(self.run_budget(), (None, "quota"))
        self.assertEqual(self.calls, [])

    def test_byok_skips_quota(self):
        self.quota_left = 0
        self.assertEqual(self.run_budget(byok="org-key")[1], "byok")
        self.assertEqual(self.calls, ["org-key"])

    def test_disabled_and_no_findings(self):
        self.assertEqual(self.run_budget(service=""), (None, "disabled"))
        clean = engine.analyze({"format_version": "1.2", "resource_changes": []})
        self.assertEqual(self.run_budget(analysis=clean), (None, "none"))

    def _http_error(self, code):
        import urllib.error

        return urllib.error.HTTPError("https://x", code, "err", {}, None)

    def _explain(self, outcomes, fallback="lite"):
        from planguard import ai

        calls = []

        def call(prompt, key, model, timeout):
            calls.append(model)
            outcome = outcomes.pop(0)
            if isinstance(outcome, Exception):
                raise outcome
            return outcome

        result = ai.explain(self.analysis, self.resources, "k", "main", fallback_model=fallback,
                            sleep=lambda s: None, clock=lambda: 0.0, call=call)
        return result, calls

    def test_gemini_retries_then_falls_back(self):
        result, calls = self._explain([self._http_error(503), self._http_error(503), {"summary": "s", "items": []}])
        self.assertEqual(calls, ["main", "main", "lite"])
        self.assertEqual(result["model"], "lite")

    def test_gemini_timeout_goes_straight_to_fallback(self):
        result, calls = self._explain([TimeoutError("The read operation timed out"), {"summary": "s", "items": []}])
        self.assertEqual(calls, ["main", "lite"])
        self.assertEqual(result["model"], "lite")

    def test_gemini_no_retry_on_auth_error(self):
        result, calls = self._explain([self._http_error(403)])
        self.assertIsNone(result)
        self.assertEqual(calls, ["main"])

    def test_gemini_gives_up(self):
        result, calls = self._explain([self._http_error(503)] * 3)
        self.assertIsNone(result)
        self.assertEqual(len(calls), 3)

    def test_comment_shows_source(self):
        self.analysis["ai"] = None
        self.analysis["ai_source"] = "quota"
        self.assertIn("limit", report.render_comment(self.analysis))


if __name__ == "__main__":
    unittest.main()
