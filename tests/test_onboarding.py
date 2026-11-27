"""Tests for the onboarding pull request (pure parts + GitHub flow with a fake client)."""
import base64
import os
import sys
import unittest
import urllib.error

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "src", "backend"))

from planguard import onboarding, webhooks  # noqa: E402

API = "https://abc.execute-api.eu-north-1.amazonaws.com"


class DetectDirsTest(unittest.TestCase):
    def test_root_and_envs_without_modules_and_tests(self):
        paths = [
            "main.tf", "variables.tf", "README.md",
            "envs/prod/main.tf", "envs/dev/main.tf",
            "modules/vpc/main.tf", "infra/modules/db/main.tf",
            "examples/basic/main.tf", "test/fixture/main.tf",
            ".terraform/modules/x/main.tf", "scripts/deploy.sh",
        ]
        self.assertEqual(onboarding.detect_terraform_dirs(paths), [".", "envs/dev", "envs/prod"])

    def test_limit_and_empty(self):
        paths = [f"stack{i}/main.tf" for i in range(9)]
        self.assertEqual(len(onboarding.detect_terraform_dirs(paths)), onboarding.MAX_DIRS)
        self.assertEqual(onboarding.detect_terraform_dirs(["app.py", "Dockerfile"]), [])


class RenderTest(unittest.TestCase):
    def test_workflow(self):
        wf = onboarding.render_workflow(["infra", "."], API + "/")
        self.assertIn('dir: ["infra", "."]', wf)
        self.assertIn(f"PLANGUARD_API: {API}\n", wf)
        self.assertIn("id-token: write", wf)
        self.assertIn("audience=planguard", wf)
        self.assertIn(".github/workflows/planguard.yml", wf)   # the onboarding PR checks itself
        self.assertNotIn("__DIRS__", wf)
        self.assertNotIn("__API__", wf)
        self.assertNotIn("\t", wf)                             # YAML forbids tabs

    def test_pr_body(self):
        body = onboarding.render_pr_body(["infra"], "https://d.cloudfront.net")
        self.assertIn("`infra`", body)
        self.assertIn("https://d.cloudfront.net", body)
        self.assertIn("What to do", body)
        self.assertIn("Что нужно сделать", onboarding.render_pr_body(["infra"], "", "ru"))
        self.assertIn("Set up PlanGuard", onboarding.PR_TITLE["en"])


class FakeGitHub:
    """Minimal in-memory GitHub for one repository."""

    def __init__(self, files, workflow_exists=False, branch_exists=False, archived=False):
        self.files, self.workflow_exists, self.branch_exists, self.archived = files, workflow_exists, branch_exists, archived
        self.calls = []

    def _404(self):
        return urllib.error.HTTPError("https://api.github.com", 404, "Not Found", {}, None)

    def request(self, method, path, body=None):
        self.calls.append((method, path.split("?")[0], body))
        if method == "GET" and path == "/repos/o/r":
            return {"default_branch": "main", "archived": self.archived}
        if method == "GET" and "/contents/" in path:
            if self.workflow_exists:
                return {}
            raise self._404()
        if method == "GET" and path.endswith("/git/ref/heads/planguard/setup"):
            if self.branch_exists:
                return {}
            raise self._404()
        if method == "GET" and "/git/trees/" in path:
            return {"tree": [{"path": p, "type": "blob"} for p in self.files]}
        if method == "GET" and path.endswith("/git/ref/heads/main"):
            return {"object": {"sha": "abc123"}}
        if method == "POST" and path.endswith("/pulls"):
            return {"html_url": "https://github.com/o/r/pull/1"}
        return {}


class OnboardFlowTest(unittest.TestCase):
    def test_opens_pr(self):
        gh = FakeGitHub(["infra/main.tf"])
        result = onboarding.onboard_repo(gh, "o/r", API, "")
        self.assertEqual(result["status"], "opened")
        self.assertEqual(result["pr_url"], "https://github.com/o/r/pull/1")
        writes = [(m, p) for m, p, _ in gh.calls if m in ("POST", "PUT")]
        self.assertEqual(writes, [("POST", "/repos/o/r/git/refs"),
                                  ("PUT", "/repos/o/r/contents/.github/workflows/planguard.yml"),
                                  ("POST", "/repos/o/r/pulls")])
        put_body = next(b for m, p, b in gh.calls if m == "PUT")
        self.assertEqual(put_body["branch"], "planguard/setup")
        self.assertIn('dir: ["infra"]', base64.b64decode(put_body["content"]).decode())
        ref_body = next(b for m, p, b in gh.calls if p.endswith("/git/refs"))
        self.assertEqual(ref_body, {"ref": "refs/heads/planguard/setup", "sha": "abc123"})

    def test_idempotent_skips(self):
        for kwargs, reason in [({"workflow_exists": True}, "workflow already exists"),
                               ({"branch_exists": True}, "setup branch already exists"),
                               ({"archived": True}, "archived")]:
            with self.subTest(reason):
                gh = FakeGitHub(["main.tf"], **kwargs)
                result = onboarding.onboard_repo(gh, "o/r", API, "")
                self.assertEqual((result["status"], result["reason"]), ("skipped", reason))
                self.assertFalse([c for c in gh.calls if c[0] in ("POST", "PUT")])

    def test_existing_planguard_workflow_under_other_name(self):
        gh = FakeGitHub(["terraform/main.tf", ".github/workflows/planguard-demo.yml"])
        result = onboarding.onboard_repo(gh, "o/r", API, "")
        self.assertEqual((result["status"], result["reason"]), ("skipped", "workflow already exists"))
        self.assertFalse(onboarding.has_planguard_workflow([".github/workflows/ci.yml", "planguard.yml"]))

    def test_no_terraform(self):
        result = onboarding.onboard_repo(FakeGitHub(["app.py"]), "o/r", API, "")
        self.assertEqual(result["reason"], "no Terraform files")

    def test_permission_error_is_reported(self):
        class Denied(FakeGitHub):
            def request(self, method, path, body=None):
                if method == "POST" and path.endswith("/git/refs"):
                    raise urllib.error.HTTPError("https://api.github.com", 403, "Forbidden", {}, None)
                return super().request(method, path, body)

        results = onboarding.run_job(Denied(["main.tf"]), ["o/r"], API, "")
        self.assertEqual(results[0]["status"], "error")
        self.assertIn("Workflows", results[0]["reason"])


class WebhookOnboardTargetsTest(unittest.TestCase):
    inst = {"id": 1, "account": {"login": "acme", "type": "User"}}

    def test_targets(self):
        created = webhooks.changes("installation", {"action": "created", "installation": self.inst,
                                                    "repositories": [{"full_name": "acme/a", "private": True}]})
        self.assertEqual(created["onboard"], ["acme/a"])
        accepted = webhooks.changes("installation", {"action": "new_permissions_accepted", "installation": self.inst})
        self.assertIsNone(accepted["onboard"])                # list all repos via API
        added = webhooks.changes("installation_repositories", {
            "action": "added", "installation": self.inst,
            "repositories_added": [{"full_name": "acme/b", "private": False}], "repositories_removed": []})
        self.assertEqual(added["onboard"], ["acme/b"])
        suspended = webhooks.changes("installation", {"action": "suspend", "installation": self.inst})
        self.assertEqual(suspended["onboard"], [])


if __name__ == "__main__":
    unittest.main()
