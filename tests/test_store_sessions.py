"""Session refresh from installation webhooks, against an in-memory fake of the DynamoDB table.

Needs boto3 (store.py imports it); skipped where boto3 is not installed.
"""
import os
import sys
import time
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "src", "backend"))
os.environ.setdefault("AWS_DEFAULT_REGION", "eu-north-1")

try:
    import boto3  # noqa: F401
    HAVE_BOTO3 = True
except ImportError:
    HAVE_BOTO3 = False


class FakeTable:
    """Just enough of boto3's Table for store.put_session / sync_sessions."""

    def __init__(self):
        self.items = {}

    def put_item(self, Item):
        self.items[(Item["pk"], Item["sk"])] = dict(Item)

    def get_item(self, Key):
        item = self.items.get((Key["pk"], Key["sk"]))
        return {"Item": dict(item)} if item else {}

    def query(self, KeyConditionExpression):
        pk = KeyConditionExpression.get_expression()["values"][1]
        return {"Items": [dict(v) for (p, _), v in self.items.items() if p == pk]}

    def update_item(self, Key, UpdateExpression, ExpressionAttributeValues, **_):
        item = self.items[(Key["pk"], Key["sk"])]
        item["repos"] = ExpressionAttributeValues[":r"]
        if ":i" in ExpressionAttributeValues:
            item["installations"] = ExpressionAttributeValues[":i"]


@unittest.skipUnless(HAVE_BOTO3, "boto3 not installed")
class SyncSessionsTest(unittest.TestCase):
    def setUp(self):
        from planguard import store

        self.store = store
        self.table = FakeTable()
        self._orig = store._table
        store._table = lambda name: self.table

    def tearDown(self):
        self.store._table = self._orig

    def login(self, key, login, repos, installations):
        self.store.put_session("t", key, {"login": login, "repos": repos, "installations": installations}, 3600)

    def repos(self, key):
        return self.table.items[(f"SESSION#{key}", "META")]["repos"]

    def change(self, inst_id, account, typ, added=(), removed=()):
        return {"installation": {"id": inst_id, "account": account, "type": typ},
                "added": {r: False for r in added}, "removed": list(removed)}

    def test_owner_sees_repo_added_after_sign_in(self):
        self.login("s1", "arslan-q", ["arslan-q/RecapCloud"], [{"id": 7, "account": "arslan-q", "type": "User", "can_manage": True}])
        n = self.store.sync_sessions("t", self.change(7, "arslan-q", "User", added=["arslan-q/test1"]), "arslan-q")
        self.assertEqual(n, 1)
        self.assertEqual(self.repos("s1"), ["arslan-q/RecapCloud", "arslan-q/test1"])

    def test_removal_applies_to_everyone(self):
        self.login("s1", "bob", ["acme/a", "acme/b"], [{"id": 9, "account": "acme", "type": "Organization", "can_manage": False}])
        self.store.sync_sessions("t", self.change(9, "acme", "Organization", removed=["acme/b"]), "admin")
        self.assertEqual(self.repos("s1"), ["acme/a"])

    def test_org_member_does_not_get_new_private_repos(self):
        self.login("s1", "bob", ["acme/a"], [{"id": 9, "account": "acme", "type": "Organization", "can_manage": False}])
        self.store.sync_sessions("t", self.change(9, "acme", "Organization", added=["acme/secret"]), "admin")
        self.assertEqual(self.repos("s1"), ["acme/a"])

    def test_new_installation_reaches_installer_session(self):
        self.login("s1", "Carol", [], [])
        self.store.sync_sessions("t", self.change(11, "carol", "User", added=["carol/infra"]), "carol")
        session = self.table.items[("SESSION#s1", "META")]
        self.assertEqual(session["repos"], ["carol/infra"])
        self.assertEqual(session["installations"][0]["id"], 11)
        self.assertIn(("INSTSESS#11", "s1"), self.table.items)

    def test_expired_session_is_ignored(self):
        self.login("s1", "dave", [], [{"id": 3, "account": "dave", "type": "User", "can_manage": True}])
        self.table.items[("SESSION#s1", "META")]["expires_at"] = int(time.time()) - 10
        self.assertEqual(self.store.sync_sessions("t", self.change(3, "dave", "User", added=["dave/x"]), "dave"), 0)


if __name__ == "__main__":
    unittest.main()
