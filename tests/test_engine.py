"""Unit tests for the deterministic core. Run: python -m unittest discover -s tests -v"""
import json
import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "src", "backend"))

from planguard import ai, engine, report  # noqa: E402
from planguard import plan_parser as pp  # noqa: E402

FIXTURES = os.path.join(ROOT, "tests", "fixtures")


def load(name):
    with open(os.path.join(FIXTURES, name), encoding="utf-8") as fh:
        return json.load(fh)


def rule_ids(analysis):
    return {(f["rule_id"], f["address"]) for f in analysis["findings"]}


def single(rtype, after, actions=("create",), before=None, name="x"):
    return {
        "format_version": "1.2",
        "resource_changes": [{
            "address": f"{rtype}.{name}", "mode": "managed", "type": rtype, "name": name,
            "change": {"actions": list(actions), "before": before, "after": after},
        }],
    }


class RiskyPlanTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.plan = load("plan_risky.json")
        cls.a = engine.analyze(cls.plan)

    def test_detects_expected_rules(self):
        ids = rule_ids(self.a)
        self.assertIn(("SEC-001", "aws_security_group.web"), ids)
        self.assertIn(("SEC-003", "aws_s3_bucket.reports"), ids)
        self.assertIn(("REL-001", "aws_db_instance.legacy"), ids)
        self.assertIn(("SEC-005", "module.ci.aws_iam_policy.deploy"), ids)
        self.assertIn(("COST-001", "aws_nat_gateway.main"), ids)

    def test_https_from_world_is_not_a_finding(self):
        titles = [f["title"] for f in self.a["findings"] if f["address"] == "aws_security_group.web"]
        self.assertEqual(len(titles), 1)
        self.assertIn("22", titles[0])

    def test_verdict_blocks(self):
        self.assertEqual(self.a["verdict"], "block")
        self.assertEqual(self.a["level"], "critical")
        self.assertEqual(self.a["score"], 100)

    def test_findings_sorted_by_severity(self):
        order = [f["severity"] for f in self.a["findings"]]
        rank = {"critical": 0, "high": 1, "medium": 2, "low": 3}
        self.assertEqual(order, sorted(order, key=rank.get))

    def test_cost_delta(self):
        # +7.59 (t3.micro -> t3.small) - 14.71 (db.t3.micro + 20 GB deleted) + 32.85 (NAT)
        self.assertAlmostEqual(self.a["cost"]["monthly_delta"], 25.73, places=2)
        self.assertEqual(self.a["changes"], {"create": 3, "update": 2, "replace": 0, "delete": 1})

    def test_mermaid(self):
        m = self.a["mermaid"]
        self.assertTrue(m.startswith("flowchart LR"))
        self.assertIn(":::delete", m)
        self.assertIn("classDef delete", m)
        self.assertIn('subgraph', m)  # module.ci grouped
        self.assertRegex(m, r"r\d+ --> r\d+")  # instance -> security group edge
        self.assertNotIn("aws_caller_identity", m)  # data sources excluded

    def test_graph(self):
        g = self.a["graph"]
        by_addr = {n["address"]: n for n in g["nodes"]}
        self.assertEqual(len(g["nodes"]), 6)                            # data sources excluded
        self.assertEqual(by_addr["aws_db_instance.legacy"]["action"], "delete")
        self.assertEqual(by_addr["aws_security_group.web"]["severity"], "critical")
        self.assertIsNone(by_addr["aws_instance.web"]["severity"])
        self.assertEqual(by_addr["module.ci.aws_iam_policy.deploy"]["module"], "module.ci")
        # aws_instance.web references aws_security_group.web
        self.assertIn([by_addr["aws_instance.web"]["id"], by_addr["aws_security_group.web"]["id"]], g["edges"])
        self.assertFalse(g["truncated"])

    def test_redaction(self):
        safe = pp.redact_plan(self.plan)
        text = json.dumps(safe)
        self.assertNotIn("hunter2", text)
        self.assertIn(pp.SENSITIVE, text)
        self.assertNotIn("constant_value", text)
        ctx = engine.ai_context(self.plan, self.a)
        self.assertNotIn("hunter2", json.dumps(ctx))

    def test_comment(self):
        md = report.render_comment(self.a, "https://example.cloudfront.net/#/analysis/abc")
        self.assertTrue(md.startswith(report.MARKER))
        self.assertIn("merge blocked", md)
        self.assertIn("SEC-001", md)
        self.assertIn("```hcl", md)
        self.assertLessEqual(len(report.status_description(self.a)), 140)


class SafePlanTest(unittest.TestCase):
    def test_safe_plan_passes(self):
        a = engine.analyze(load("plan_safe.json"))
        self.assertEqual(a["findings"], [])
        self.assertEqual(a["score"], 0)
        self.assertEqual(a["verdict"], "pass")
        self.assertAlmostEqual(a["cost"]["monthly_delta"], 7.59, places=2)
        self.assertIn("No risks found", report.render_comment(a))


class RuleTest(unittest.TestCase):
    def ids(self, plan):
        return {f["rule_id"] for f in engine.analyze(plan)["findings"]}

    def test_all_ports_open(self):
        plan = single("aws_vpc_security_group_ingress_rule", {"cidr_ipv4": "0.0.0.0/0", "ip_protocol": "-1"})
        self.assertIn("SEC-001", self.ids(plan))

    def test_rdp_ipv6(self):
        plan = single("aws_security_group_rule", {"type": "ingress", "ipv6_cidr_blocks": ["::/0"],
                                                  "from_port": 3389, "to_port": 3389, "protocol": "tcp"})
        self.assertIn("SEC-001", self.ids(plan))

    def test_egress_rule_ignored(self):
        plan = single("aws_security_group_rule", {"type": "egress", "cidr_blocks": ["0.0.0.0/0"],
                                                  "from_port": 0, "to_port": 0, "protocol": "-1"})
        self.assertEqual(self.ids(plan), set())

    def test_other_port_open(self):
        plan = single("aws_security_group_rule", {"type": "ingress", "cidr_blocks": ["0.0.0.0/0"],
                                                  "from_port": 5432, "to_port": 5432, "protocol": "tcp"})
        self.assertEqual(self.ids(plan), {"SEC-007"})

    def test_public_access_block_disabled(self):
        plan = single("aws_s3_bucket_public_access_block", {"block_public_acls": False, "block_public_policy": True,
                                                            "ignore_public_acls": True, "restrict_public_buckets": True})
        self.assertIn("SEC-002", self.ids(plan))

    def test_public_bucket_policy(self):
        policy = json.dumps({"Statement": [{"Effect": "Allow", "Principal": "*", "Action": "s3:GetObject", "Resource": "*"}]})
        self.assertIn("SEC-002", self.ids(single("aws_s3_bucket_policy", {"policy": policy})))

    def test_rds_public_and_unencrypted_no_backups(self):
        plan = single("aws_db_instance", {"instance_class": "db.t3.micro", "allocated_storage": 20,
                                          "publicly_accessible": True, "storage_encrypted": False,
                                          "backup_retention_period": 0})
        self.assertTrue({"SEC-004", "SEC-006", "REL-003"} <= self.ids(plan))

    def test_stateful_replace(self):
        plan = single("aws_dynamodb_table", {"name": "t", "point_in_time_recovery": [{"enabled": True}]},
                      actions=("delete", "create"), before={"name": "old"})
        plan["resource_changes"][0]["replace_paths"] = [["name"]]
        findings = engine.analyze(plan)["findings"]
        self.assertEqual([f["rule_id"] for f in findings], ["REL-002"])
        self.assertIn("name", findings[0]["message"])

    def test_admin_attachment(self):
        plan = single("aws_iam_role_policy_attachment", {"policy_arn": "arn:aws:iam::aws:policy/AdministratorAccess"})
        self.assertIn("SEC-005", self.ids(plan))

    def test_big_cost_delta(self):
        plan = single("aws_instance", {"instance_type": "m5.2xlarge"})
        a = engine.analyze(plan)
        self.assertTrue({"COST-001", "COST-002"} <= {f["rule_id"] for f in a["findings"]})
        self.assertEqual(a["cost"]["monthly_delta"], 280.32)

    def test_single_critical_blocks(self):
        plan = single("aws_security_group_rule", {"type": "ingress", "cidr_blocks": ["0.0.0.0/0"],
                                                  "from_port": 22, "to_port": 22, "protocol": "tcp"})
        a = engine.analyze(plan)
        self.assertEqual((a["score"], a["level"], a["verdict"]), (40, "high", "block"))

    def test_invalid_plan(self):
        with self.assertRaises(engine.PlanError):
            engine.analyze({"hello": "world"})


class DemoScenarioTest(unittest.TestCase):
    """Matches the live demo: SSH opened + bucket without encryption => 41/100, blocked."""

    def test_demo_score(self):
        plan = {
            "format_version": "1.2",
            "resource_changes": [
                {"address": "aws_security_group.web", "mode": "managed", "type": "aws_security_group", "name": "web",
                 "change": {"actions": ["update"], "before": {"ingress": []}, "after": {"ingress": [
                     {"cidr_blocks": ["0.0.0.0/0"], "from_port": 22, "to_port": 22, "protocol": "tcp"}]}}},
                {"address": "aws_s3_bucket.reports", "mode": "managed", "type": "aws_s3_bucket", "name": "reports",
                 "change": {"actions": ["create"], "before": None, "after": {"bucket": "reports"}}},
            ],
        }
        a = engine.analyze(plan)
        self.assertEqual(a["score"], 41)
        self.assertEqual(a["level_label"], "high")
        ru = engine.analyze(plan, lang="ru")
        self.assertEqual(ru["level_label"], "высокий")
        self.assertIn("Порт 22 (SSH) открыт", ru["findings"][0]["title"])
        self.assertEqual(a["verdict"], "block")


class LanguageTest(unittest.TestCase):
    def test_both_languages_are_stored(self):
        a = engine.analyze(load("plan_risky.json"))
        self.assertEqual(a["lang"], "en")
        for f in a["findings"]:
            self.assertEqual(set(f["texts"]), {"en", "ru"})
            self.assertEqual(f["title"], f["texts"]["en"]["title"])
        self.assertEqual(set(a["cost"]["notes"]), {"en", "ru"})

    def test_russian_report(self):
        a = engine.analyze(load("plan_risky.json"), lang="ru")
        md = report.render_comment(a)
        self.assertIn("merge заблокирован", md)
        self.assertIn("Ожидаемая стоимость", md)
        self.assertIn("/мес", report.status_description(a))
        self.assertTrue(all(f["title"] == f["texts"]["ru"]["title"] for f in a["findings"]))

    def test_unknown_language_falls_back_to_english(self):
        self.assertEqual(engine.analyze(load("plan_safe.json"), lang="de")["lang"], "en")

    def test_prompt_asks_for_report_language(self):
        a = engine.analyze(load("plan_risky.json"), lang="ru")
        self.assertIn('"language": "Russian"', ai.build_prompt(a, []))
        self.assertNotEqual(ai.cache_key(a, [], "m"), ai.cache_key(engine.analyze(load("plan_risky.json")), [], "m"))


class CommentSafetyTest(unittest.TestCase):
    def test_comment_neutralises_mentions(self):
        a = engine.analyze(load("plan_safe.json"))
        a["ai"] = {"summary": "ping @admin <!-- x -->", "model": "m"}
        md = report.render_comment(a)
        self.assertNotIn("@admin", md)
        self.assertEqual(md.count("<!--"), 1)  # only our marker


class AiMergeTest(unittest.TestCase):
    def test_merge_only_known_findings(self):
        a = engine.analyze(load("plan_risky.json"))
        ai.merge(a, {"summary": "s", "model": "gemini-test", "items": [
            {"rule_id": "SEC-001", "address": "aws_security_group.web", "explanation": "e", "fix": "f"},
            {"rule_id": "SEC-999", "address": "made.up", "explanation": "x", "fix": "x"},
        ]})
        sec = next(f for f in a["findings"] if f["rule_id"] == "SEC-001")
        self.assertEqual((sec["ai_explanation"], sec["ai_fix"]), ("e", "f"))
        self.assertFalse(any(f["rule_id"] == "SEC-999" for f in a["findings"]))
        self.assertEqual(a["ai"]["model"], "gemini-test")

    def test_no_api_key_means_no_call(self):
        a = engine.analyze(load("plan_risky.json"))
        self.assertIsNone(ai.explain(a, [], "", "gemini-flash-latest"))
        self.assertIsNone(ai.merge(a, None)["ai"])


if __name__ == "__main__":
    unittest.main()
