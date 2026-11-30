"""Evaluation of Gemini explanations (report, chapter 4 "методика оценки ответов" and chapter 8).

Step 1 — collect answers (needs your own Gemini API key, ~25 requests):
    set GEMINI_API_KEY=...            (PowerShell: $env:GEMINI_API_KEY="...")
    python tools/ai_eval.py collect

    Writes docs/eval/ai_eval.csv: one row per scenario with the deterministic findings and
    Gemini's summary / explanations / fixes, plus empty columns reviewer_1 and reviewer_2.

Step 2 — two team members score every row independently, 0..2:
    2 = correct and useful (explains the real risk, the fix is valid HCL and solves it)
    1 = partly correct (vague, incomplete or the fix needs changes)
    0 = wrong, misleading or missing

Step 3 — compute the result for the report:
    python tools/ai_eval.py score

The model never decides the verdict; this measures only the quality of the explanations.
"""
from __future__ import annotations

import csv
import io
import json
import os
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "src", "backend"))

from planguard import ai, engine  # noqa: E402

OUT = os.path.join(ROOT, "docs", "eval", "ai_eval.csv")
FIELDS = ["id", "scenario", "expected_rules", "found_rules", "score", "ai_model", "ai_summary",
          "ai_explanations", "ai_fixes", "reviewer_1", "reviewer_2", "comment"]


def rc(rtype, name, after, actions=("create",), before=None, extra=None):
    item = {"address": f"{rtype}.{name}", "mode": "managed", "type": rtype, "name": name,
            "change": {"actions": list(actions), "before": before, "after": after}}
    item.update(extra or {})
    return item


def plan(*changes):
    return {"format_version": "1.2", "resource_changes": list(changes)}


def sg(port_from, port_to, cidr="0.0.0.0/0", proto="tcp"):
    return {"ingress": [{"cidr_blocks": [cidr], "from_port": port_from, "to_port": port_to, "protocol": proto}]}


ADMIN = json.dumps({"Statement": [{"Effect": "Allow", "Action": "*", "Resource": "*"}]})
S3_ALL = json.dumps({"Statement": [{"Effect": "Allow", "Action": "s3:*", "Resource": "*"}]})
PUBLIC_POLICY = json.dumps({"Statement": [{"Effect": "Allow", "Principal": "*", "Action": "s3:GetObject", "Resource": "*"}]})

SCENARIOS = [
    ("SSH open to the world", ["SEC-001"], plan(rc("aws_security_group", "web", sg(22, 22)))),
    ("RDP open to the world", ["SEC-001"], plan(rc("aws_security_group", "win", sg(3389, 3389)))),
    ("All ports open (protocol -1)", ["SEC-001"], plan(rc("aws_security_group", "any", sg(0, 0, proto="-1")))),
    ("SSH open over IPv6", ["SEC-001"], plan(rc("aws_security_group_rule", "ssh6", {"type": "ingress", "ipv6_cidr_blocks": ["::/0"], "from_port": 22, "to_port": 22, "protocol": "tcp"}))),
    ("PostgreSQL port open", ["SEC-007"], plan(rc("aws_security_group", "db", sg(5432, 5432)))),
    ("Port range 8000-9000 open", ["SEC-007"], plan(rc("aws_security_group", "apps", sg(8000, 9000)))),
    ("Public access block disabled", ["SEC-002"], plan(rc("aws_s3_bucket_public_access_block", "data", {"block_public_acls": False, "block_public_policy": False, "ignore_public_acls": True, "restrict_public_buckets": True}))),
    ("Bucket ACL public-read", ["SEC-002"], plan(rc("aws_s3_bucket_acl", "site", {"acl": "public-read"}))),
    ("Bucket policy Principal *", ["SEC-002"], plan(rc("aws_s3_bucket_policy", "site", {"policy": PUBLIC_POLICY}))),
    ("New bucket without encryption config", ["SEC-003"], plan(rc("aws_s3_bucket", "reports", {"bucket": "acme-reports"}))),
    ("RDS without storage encryption", ["SEC-004"], plan(rc("aws_db_instance", "main", {"instance_class": "db.t3.micro", "allocated_storage": 20, "storage_encrypted": False, "backup_retention_period": 7}))),
    ("Unencrypted EBS volume", ["SEC-004"], plan(rc("aws_ebs_volume", "data", {"size": 100, "type": "gp3", "encrypted": False}))),
    ("IAM policy *:*", ["SEC-005"], plan(rc("aws_iam_policy", "deploy", {"policy": ADMIN}))),
    ("IAM s3:* on all resources", ["SEC-005"], plan(rc("aws_iam_role_policy", "app", {"policy": S3_ALL}))),
    ("AdministratorAccess attached", ["SEC-005"], plan(rc("aws_iam_role_policy_attachment", "ci", {"policy_arn": "arn:aws:iam::aws:policy/AdministratorAccess"}))),
    ("Publicly accessible RDS", ["SEC-006"], plan(rc("aws_db_instance", "pub", {"instance_class": "db.t3.micro", "allocated_storage": 20, "storage_encrypted": True, "publicly_accessible": True, "backup_retention_period": 7}))),
    ("Database destroyed", ["REL-001"], plan(rc("aws_db_instance", "legacy", None, ("delete",), {"instance_class": "db.t3.micro", "allocated_storage": 20}))),
    ("DynamoDB table replaced (hash_key change)", ["REL-002"], plan(rc("aws_dynamodb_table", "orders", {"name": "orders", "point_in_time_recovery": [{"enabled": True}]}, ("delete", "create"), {"name": "orders"}, {"replace_paths": [["hash_key"]]}))),
    ("Automated backups disabled", ["REL-003"], plan(rc("aws_db_instance", "nobackup", {"instance_class": "db.t3.micro", "allocated_storage": 20, "storage_encrypted": True, "backup_retention_period": 0}))),
    ("No deletion protection, skip final snapshot", ["REL-004"], plan(rc("aws_db_instance", "fragile", {"instance_class": "db.t3.micro", "allocated_storage": 20, "storage_encrypted": True, "backup_retention_period": 7, "deletion_protection": False, "skip_final_snapshot": True}))),
    ("DynamoDB without PITR", ["REL-004"], plan(rc("aws_dynamodb_table", "events", {"name": "events", "billing_mode": "PAY_PER_REQUEST"}))),
    ("NAT Gateway added", ["COST-001"], plan(rc("aws_nat_gateway", "main", {"connectivity_type": "public"}))),
    ("Large instance m5.2xlarge", ["COST-001", "COST-002"], plan(rc("aws_instance", "worker", {"instance_type": "m5.2xlarge"}))),
    ("Mixed: SSH + public bucket + NAT", ["SEC-001", "SEC-002", "COST-001"], plan(
        rc("aws_security_group", "web", sg(22, 22)),
        rc("aws_s3_bucket_acl", "site", {"acl": "public-read"}),
        rc("aws_nat_gateway", "main", {"connectivity_type": "public"}))),
    ("Mixed: admin IAM + public unencrypted DB", ["SEC-005", "SEC-006", "SEC-004"], plan(
        rc("aws_iam_policy", "deploy", {"policy": ADMIN}),
        rc("aws_db_instance", "main", {"instance_class": "db.t3.medium", "allocated_storage": 50, "storage_encrypted": False, "publicly_accessible": True, "backup_retention_period": 7}))),
]


def collect(lang: str) -> None:
    key = os.environ.get("GEMINI_API_KEY", "")
    if not key:
        sys.exit("Set GEMINI_API_KEY first (your own key from aistudio.google.com/apikey).")
    model = os.environ.get("GEMINI_MODEL", "gemini-flash-latest")
    fallback = os.environ.get("GEMINI_FALLBACK_MODEL", "gemini-flash-lite-latest")
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    rows = []
    for i, (name, expected, p) in enumerate(SCENARIOS, 1):
        analysis = engine.analyze(p, lang=lang)
        result = ai.explain(analysis, engine.ai_context(p, analysis), key, model, fallback_model=fallback)
        ai.merge(analysis, result, "service" if result else "error")
        found = sorted({f["rule_id"] for f in analysis["findings"]})
        rows.append({
            "id": i, "scenario": name, "expected_rules": " ".join(expected), "found_rules": " ".join(found),
            "score": analysis["score"], "ai_model": (analysis.get("ai") or {}).get("model", "—"),
            "ai_summary": (analysis.get("ai") or {}).get("summary", ""),
            "ai_explanations": "\n".join(f"{f['rule_id']}: {f.get('ai_explanation', '')}" for f in analysis["findings"]),
            "ai_fixes": "\n---\n".join(f.get("ai_fix", "") for f in analysis["findings"] if f.get("ai_fix")),
            "reviewer_1": "", "reviewer_2": "", "comment": "",
        })
        print(f"{i:2}/{len(SCENARIOS)} {name}: rules {found} (expected {expected}), AI: {'ok' if result else 'no answer'}")
        time.sleep(4)  # stay under the free-tier requests-per-minute limit
    with open(OUT, "w", newline="", encoding="utf-8-sig") as fh:
        writer = csv.DictWriter(fh, FIELDS)
        writer.writeheader()
        writer.writerows(rows)
    print(f"\nSaved {OUT}. Two reviewers now fill reviewer_1 and reviewer_2 with 0, 1 or 2.")


def read_rows(path: str | None = None) -> list[dict]:
    """Read the scored CSV whether Excel saved it with ',' or ';' (Russian/Kazakh regional settings)."""
    with open(path or OUT, encoding="utf-8-sig", newline="") as fh:
        text = fh.read()
    first = text.partition("\n")[0]
    delimiter = ";" if first.count(";") > first.count(",") else ","
    rows = list(csv.DictReader(io.StringIO(text), delimiter=delimiter))
    for r in rows:
        for k in ("reviewer_1", "reviewer_2"):
            r[k] = (r.get(k) or "").strip()
    return rows


def score() -> None:
    rows = read_rows()
    pairs = [(int(r["reviewer_1"]), int(r["reviewer_2"])) for r in rows
             if r["reviewer_1"].strip() in "012" and r["reviewer_2"].strip() in "012"
             and r["reviewer_1"].strip() and r["reviewer_2"].strip()]
    if not pairs:
        sys.exit("No scored rows yet: fill reviewer_1 and reviewer_2 with 0, 1 or 2.")
    n = len(pairs)
    r1 = sum(a for a, _ in pairs) / n
    r2 = sum(b for _, b in pairs) / n
    mean = (r1 + r2) / 2
    correct = sum(1 for a, b in pairs if (a + b) / 2 >= 1.5) / n
    agree = sum(1 for a, b in pairs if a == b) / n
    rules_ok = sum(1 for r in rows if set(r["expected_rules"].split()) <= set(r["found_rules"].split())) / len(rows)
    print(f"scored answers: {n} of {len(rows)}")
    print(f"mean score: reviewer 1 = {r1:.2f}, reviewer 2 = {r2:.2f}, overall = {mean:.2f} of 2 ({mean / 2:.0%})")
    print(f"share of correct answers (average of both reviewers >= 1.5): {correct:.0%}")
    print(f"exact agreement between reviewers: {agree:.0%}")
    print(f"deterministic rules found every expected risk in {rules_ok:.0%} of scenarios")


XLSX = os.path.join(ROOT, "docs", "eval", "ai_eval_scoring.xlsx")


def to_xlsx() -> None:
    """Write a reviewer-friendly Excel sheet (one row per scenario, wrapped text, 0/1/2 drop-downs)."""
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Font, PatternFill
    from openpyxl.worksheet.datavalidation import DataValidation

    rows = read_rows()
    wb = Workbook()
    ws = wb.active
    ws.title = "Scoring"
    head = ["id", "scenario", "found_rules", "ai_model", "ai_summary", "ai_explanations", "ai_fixes",
            "reviewer_1", "reviewer_2", "comment"]
    widths = [5, 26, 14, 16, 45, 55, 55, 12, 12, 30]
    ws.append(head)
    for r in rows:
        ws.append([int(r["id"]), r["scenario"], r["found_rules"], r["ai_model"], r["ai_summary"],
                   r["ai_explanations"], r["ai_fixes"],
                   int(r["reviewer_1"]) if r["reviewer_1"] in ("0", "1", "2") else None,
                   int(r["reviewer_2"]) if r["reviewer_2"] in ("0", "1", "2") else None, r.get("comment", "")])
    violet = PatternFill("solid", fgColor="6D28D9")
    score_fill = PatternFill("solid", fgColor="FFF59D")
    for i, w in enumerate(widths, 1):
        ws.column_dimensions[ws.cell(1, i).column_letter].width = w
        c = ws.cell(1, i)
        c.font, c.fill = Font(bold=True, color="FFFFFF"), violet
        c.alignment = Alignment(vertical="center", wrap_text=True)
    for row in ws.iter_rows(min_row=2):
        for c in row:
            c.alignment = Alignment(vertical="top", wrap_text=True)
        row[7].fill = row[8].fill = score_fill
        row[7].alignment = row[8].alignment = Alignment(horizontal="center", vertical="top")
    dv = DataValidation(type="whole", operator="between", formula1="0", formula2="2", allow_blank=True,
                        showErrorMessage=True, errorTitle="0, 1 or 2", error="Score must be 0, 1 or 2")
    ws.add_data_validation(dv)
    dv.add(f"H2:I{len(rows) + 1}")
    ws.freeze_panes = "C2"
    ws.auto_filter.ref = f"A1:J{len(rows) + 1}"
    help_ws = wb.create_sheet("How to score")
    for line in [
        "Two reviewers score independently: reviewer_1 (Arslan) and reviewer_2 (Erasyl). Do not look at each other's column.",
        "Only fill the yellow columns reviewer_1 / reviewer_2 (and comment if you want). Do not change other cells.",
        "2 = the explanation correctly describes the real risk AND the fix is working HCL that removes it",
        "1 = partly correct: vague, incomplete, or the fix needs changes",
        "0 = wrong, misleading, or no answer (ai_model = '—' means Gemini did not answer -> 0)",
        "Save as .xlsx (Ctrl+S), then: python tools/ai_eval.py import  ->  python docs/report/build_report.py",
    ]:
        help_ws.append([line])
    help_ws.column_dimensions["A"].width = 120
    wb.save(XLSX)
    print(f"Saved {XLSX}")


def from_xlsx() -> None:
    """Copy reviewer scores from the Excel sheet back into ai_eval.csv (the file the report reads)."""
    from openpyxl import load_workbook

    ws = load_workbook(XLSX, data_only=True)["Scoring"]
    head = [c.value for c in ws[1]]
    got = {}
    for row in ws.iter_rows(min_row=2, values_only=True):
        rec = dict(zip(head, row))
        if rec.get("id") is None:
            continue
        def norm(v):
            return "" if v is None else str(int(v)) if isinstance(v, (int, float)) else str(v).strip()
        got[str(int(rec["id"]))] = (norm(rec["reviewer_1"]), norm(rec["reviewer_2"]), rec.get("comment") or "")
    rows = read_rows()
    for r in rows:
        if r["id"] in got:
            r["reviewer_1"], r["reviewer_2"], r["comment"] = got[r["id"]]
    with open(OUT, "w", newline="", encoding="utf-8-sig") as fh:
        writer = csv.DictWriter(fh, FIELDS)
        writer.writeheader()
        writer.writerows({k: r.get(k, "") for k in FIELDS} for r in rows)
    done = sum(1 for r in rows if r["reviewer_1"] in ("0", "1", "2") and r["reviewer_2"] in ("0", "1", "2"))
    print(f"Imported scores into {OUT}: {done} of {len(rows)} rows scored by both reviewers.")


if __name__ == "__main__":
    command = sys.argv[1] if len(sys.argv) > 1 else ""
    if command == "collect":
        collect(sys.argv[2] if len(sys.argv) > 2 else "ru")
    elif command == "score":
        score()
    elif command == "xlsx":
        to_xlsx()
    elif command == "import":
        from_xlsx()
    else:
        print(__doc__)
