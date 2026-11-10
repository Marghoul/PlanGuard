"""Deterministic risk rules over a Terraform JSON plan.

Every finding is produced here, never by the LLM. The AI layer only explains
findings that already exist, so the verdict is stable and reproducible.
"""
from __future__ import annotations

import json
from typing import Any, Iterable

from . import plan_parser as pp

CRITICAL, HIGH, MEDIUM, LOW = "critical", "high", "medium", "low"
SEVERITY_ORDER = {CRITICAL: 0, HIGH: 1, MEDIUM: 2, LOW: 3}

WORLD = {"0.0.0.0/0", "::/0"}
ADMIN_PORTS = {22: "SSH", 3389: "RDP"}
WEB_PORTS = {80, 443}
PUBLIC_ACLS = {"public-read", "public-read-write", "authenticated-read"}
PAB_FLAGS = ("block_public_acls", "block_public_policy", "ignore_public_acls", "restrict_public_buckets")

STATEFUL_TYPES = {
    "aws_db_instance", "aws_rds_cluster", "aws_dynamodb_table", "aws_s3_bucket",
    "aws_efs_file_system", "aws_ebs_volume", "aws_elasticache_cluster",
    "aws_elasticache_replication_group", "aws_redshift_cluster", "aws_docdb_cluster",
    "aws_neptune_cluster", "aws_opensearch_domain", "aws_elasticsearch_domain",
    "aws_kms_key", "aws_secretsmanager_secret", "aws_cognito_user_pool", "aws_ecr_repository",
}

IAM_POLICY_ATTR = {
    "aws_iam_policy": "policy",
    "aws_iam_role_policy": "policy",
    "aws_iam_user_policy": "policy",
    "aws_iam_group_policy": "policy",
}
IAM_ATTACHMENTS = {
    "aws_iam_role_policy_attachment", "aws_iam_user_policy_attachment",
    "aws_iam_group_policy_attachment", "aws_iam_policy_attachment",
}

RULE_CATALOG = {
    "SEC-001": "SSH/RDP или все порты открыты для 0.0.0.0/0",
    "SEC-002": "Публичный доступ к S3",
    "SEC-003": "S3-бакет без явного шифрования",
    "SEC-004": "База данных или диск без шифрования",
    "SEC-005": "IAM-политика с wildcard-правами",
    "SEC-006": "Публичный доступ к RDS",
    "SEC-007": "Нестандартный порт открыт в интернет",
    "REL-001": "Удаление stateful-ресурса",
    "REL-002": "Пересоздание (replace) stateful-ресурса",
    "REL-003": "Отключены бэкапы",
    "REL-004": "Нет защиты от удаления / PITR",
    "COST-001": "Дорогой ресурс",
    "COST-002": "Большой рост стоимости в месяц",
}


def finding(rule_id: str, severity: str, category: str, rc: dict | None, title: str,
            message: str, fix: str = "", evidence: dict | None = None) -> dict:
    rc = rc or {}
    return {
        "rule_id": rule_id,
        "severity": severity,
        "category": category,
        "address": rc.get("address", "(plan)"),
        "resource_type": rc.get("type", ""),
        "action": pp.classify(rc) if rc else "noop",
        "title": title,
        "message": message,
        "fix": fix.strip(),
        "evidence": evidence or {},
    }


def _as_list(value: Any) -> list:
    if value is None:
        return []
    return value if isinstance(value, list) else [value]


def _load_policy(doc: Any) -> dict | None:
    if isinstance(doc, dict):
        return doc
    if isinstance(doc, str):
        try:
            parsed = json.loads(doc)
        except ValueError:
            return None
        return parsed if isinstance(parsed, dict) else None
    return None


def _statements(doc: dict) -> list[dict]:
    return [s for s in _as_list(doc.get("Statement")) if isinstance(s, dict)]


# --------------------------------------------------------------------------- network

def _ingress_entries(rc: dict) -> Iterable[tuple[list[str], Any, Any, Any]]:
    rtype, a = rc.get("type"), pp.after(rc)
    if rtype == "aws_security_group":
        for rule in a.get("ingress") or []:
            if isinstance(rule, dict):
                cidrs = _as_list(rule.get("cidr_blocks")) + _as_list(rule.get("ipv6_cidr_blocks"))
                yield cidrs, rule.get("from_port"), rule.get("to_port"), rule.get("protocol")
    elif rtype == "aws_security_group_rule" and a.get("type") == "ingress":
        cidrs = _as_list(a.get("cidr_blocks")) + _as_list(a.get("ipv6_cidr_blocks"))
        yield cidrs, a.get("from_port"), a.get("to_port"), a.get("protocol")
    elif rtype == "aws_vpc_security_group_ingress_rule":
        cidrs = [c for c in (a.get("cidr_ipv4"), a.get("cidr_ipv6")) if c]
        yield cidrs, a.get("from_port"), a.get("to_port"), a.get("ip_protocol")


def _port_range(from_port: Any, to_port: Any, protocol: Any) -> tuple[int, int] | None:
    proto = str(protocol if protocol is not None else "").lower()
    if proto in ("-1", "all"):
        return 0, 65535
    if proto in ("icmp", "icmpv6", "1", "58"):
        return None
    try:
        lo, hi = int(from_port), int(to_port)
    except (TypeError, ValueError):
        return None
    if lo <= 0 and hi in (0, 65535):
        return 0, 65535
    return lo, hi


def _sg_fix(port: int | str) -> str:
    port_line = f"{port}" if isinstance(port, int) else "443"
    return f"""
ingress {{
  description = "Доступ только из доверенной сети"
  from_port   = {port_line}
  to_port     = {port_line}
  protocol    = "tcp"
  cidr_blocks = ["203.0.113.10/32"] # IP офиса / VPN вместо 0.0.0.0/0
}}
"""


def check_open_ingress(rc: dict) -> list[dict]:
    out = []
    for cidrs, from_port, to_port, protocol in _ingress_entries(rc):
        world = sorted(set(cidrs) & WORLD)
        if not world:
            continue
        rng = _port_range(from_port, to_port, protocol)
        if rng is None:
            continue
        lo, hi = rng
        src = ", ".join(world)
        if lo == 0 and hi == 65535:
            out.append(finding(
                "SEC-001", CRITICAL, "security", rc, "Все порты открыты в интернет",
                f"`{rc['address']}` разрешает входящий трафик на все порты с {src}. "
                "Любой сервис за этой группой становится доступен из интернета.",
                _sg_fix("all"), {"cidr": world, "ports": "all"}))
            continue
        admin = [p for p in ADMIN_PORTS if lo <= p <= hi]
        for port in admin:
            out.append(finding(
                "SEC-001", CRITICAL, "security", rc, f"Порт {port} ({ADMIN_PORTS[port]}) открыт для {src}",
                f"`{rc['address']}` открывает {ADMIN_PORTS[port]} (порт {port}) для {src}. "
                "Такие порты постоянно сканируют боты и перебирают пароли. "
                "Ограничьте источник адресом VPN/офиса или используйте AWS SSM Session Manager.",
                _sg_fix(port), {"cidr": world, "from_port": lo, "to_port": hi}))
        if not admin and not (lo == hi and lo in WEB_PORTS):
            ports = f"{lo}" if lo == hi else f"{lo}-{hi}"
            out.append(finding(
                "SEC-007", MEDIUM, "security", rc, f"Порт {ports} открыт для {src}",
                f"`{rc['address']}` открывает порт(ы) {ports} для всего интернета. "
                "Если это не публичный веб-сервис, ограничьте источник.",
                _sg_fix(lo), {"cidr": world, "from_port": lo, "to_port": hi}))
    return out


# --------------------------------------------------------------------------- storage

def check_s3_public(rc: dict) -> list[dict]:
    rtype, a, out = rc.get("type"), pp.after(rc), []
    if rtype == "aws_s3_bucket_public_access_block":
        disabled = [flag for flag in PAB_FLAGS if a.get(flag) is False]
        if disabled:
            out.append(finding(
                "SEC-002", HIGH, "security", rc, "Отключена блокировка публичного доступа S3",
                f"В `{rc['address']}` выключены флаги: {', '.join(disabled)}. "
                "Бакет может стать публичным через ACL или политику.",
                """
block_public_acls       = true
block_public_policy     = true
ignore_public_acls      = true
restrict_public_buckets = true
""", {"disabled": disabled}))
    acl = a.get("acl") if rtype in ("aws_s3_bucket_acl", "aws_s3_bucket") else None
    if acl in PUBLIC_ACLS:
        sev = CRITICAL if acl == "public-read-write" else HIGH
        out.append(finding(
            "SEC-002", sev, "security", rc, f"Публичный ACL `{acl}`",
            f"`{rc['address']}` выдаёт ACL `{acl}`: содержимое бакета доступно посторонним.",
            'acl = "private"  # а лучше object_ownership = "BucketOwnerEnforced" без ACL',
            {"acl": acl}))
    if rtype == "aws_s3_bucket_policy":
        doc = _load_policy(a.get("policy"))
        for st in _statements(doc) if doc else []:
            principal = st.get("Principal")
            is_public = principal == "*" or (
                isinstance(principal, dict) and "*" in _as_list(principal.get("AWS")))
            if st.get("Effect") == "Allow" and is_public and not st.get("Condition"):
                out.append(finding(
                    "SEC-002", HIGH, "security", rc, "Политика бакета открыта для Principal \"*\"",
                    f"`{rc['address']}` разрешает {_as_list(st.get('Action'))} любому пользователю интернета "
                    "без условий. Для сайта используйте CloudFront OAC вместо публичного бакета.",
                    'condition {\n  test     = "StringEquals"\n  variable = "AWS:SourceArn"\n'
                    '  values   = [aws_cloudfront_distribution.this.arn]\n}',
                    {"actions": _as_list(st.get("Action"))}))
                break
    return out


def check_bucket_encryption(rc: dict, ctx: pp.PlanContext) -> list[dict]:
    if rc.get("type") != "aws_s3_bucket" or pp.classify(rc) not in ("create", "replace"):
        return []
    a = pp.after(rc)
    if a.get("server_side_encryption_configuration"):
        return []
    base = pp.base_address(rc["address"])
    name = a.get("bucket")
    for other in ctx.by_type("aws_s3_bucket_server_side_encryption_configuration"):
        if base in ctx.refs.get(pp.base_address(other["address"]), set()):
            return []
        if name and pp.after(other).get("bucket") == name:
            return []
    label = name or rc["address"]
    return [finding(
        "SEC-003", MEDIUM, "security", rc, f"Бакет `{label}` создаётся без явного шифрования",
        f"Для `{rc['address']}` нет ресурса aws_s3_bucket_server_side_encryption_configuration. "
        "AWS по умолчанию включает SSE-S3, но явная настройка (KMS, bucket key) — требование "
        "большинства политик безопасности и аудита.",
        f"""
resource "aws_s3_bucket_server_side_encryption_configuration" "{rc.get('name', 'this')}" {{
  bucket = aws_s3_bucket.{rc.get('name', 'this')}.id
  rule {{
    apply_server_side_encryption_by_default {{
      sse_algorithm = "aws:kms"
    }}
    bucket_key_enabled = true
  }}
}}
""", {"bucket": name})]


def check_db_and_volume_encryption(rc: dict) -> list[dict]:
    rtype, a = rc.get("type"), pp.after(rc)
    if pp.classify(rc) not in ("create", "replace"):
        return []
    if rtype in ("aws_db_instance", "aws_rds_cluster") and not a.get("replicate_source_db"):
        if a.get("storage_encrypted") is not True:
            return [finding(
                "SEC-004", HIGH, "security", rc, "База данных без шифрования",
                f"`{rc['address']}` создаётся с storage_encrypted = false. Включить шифрование "
                "потом можно только через снапшот и пересоздание базы.",
                "storage_encrypted = true\nkms_key_id        = aws_kms_key.db.arn # опционально",
                {"storage_encrypted": a.get("storage_encrypted")})]
    if rtype == "aws_ebs_volume" and a.get("encrypted") is not True:
        return [finding(
            "SEC-004", MEDIUM, "security", rc, "EBS-диск без шифрования",
            f"`{rc['address']}` создаётся без шифрования.", "encrypted = true",
            {"encrypted": a.get("encrypted")})]
    return []


def check_rds_public(rc: dict) -> list[dict]:
    if rc.get("type") in ("aws_db_instance", "aws_rds_cluster_instance") and pp.after(rc).get("publicly_accessible") is True:
        return [finding(
            "SEC-006", CRITICAL, "security", rc, "База данных доступна из интернета",
            f"`{rc['address']}` имеет publicly_accessible = true. База получает публичный адрес; "
            "держите её в приватных подсетях и подключайтесь через приложение или бастион.",
            "publicly_accessible = false", {"publicly_accessible": True})]
    return []


# --------------------------------------------------------------------------- IAM

def check_iam(rc: dict) -> list[dict]:
    rtype, a, out = rc.get("type"), pp.after(rc), []
    docs = []
    if rtype in IAM_POLICY_ATTR:
        docs.append(a.get(IAM_POLICY_ATTR[rtype]))
    if rtype == "aws_iam_role":
        docs += [p.get("policy") for p in a.get("inline_policy") or [] if isinstance(p, dict)]
    for raw in docs:
        doc = _load_policy(raw)
        for st in _statements(doc) if doc else []:
            if st.get("Effect") != "Allow" or "*" not in _as_list(st.get("Resource")):
                continue
            acts = [x for x in _as_list(st.get("Action")) if isinstance(x, str)]
            if any(x in ("*", "*:*") for x in acts):
                out.append(finding(
                    "SEC-005", CRITICAL, "security", rc, "IAM-политика даёт полный доступ (*:*)",
                    f"`{rc['address']}` разрешает Action \"*\" на Resource \"*\" — это права администратора "
                    "аккаунта. Утечка такой роли означает компрометацию всего AWS-аккаунта.",
                    'statement {\n  actions   = ["s3:GetObject", "s3:PutObject"]\n'
                    '  resources = ["${aws_s3_bucket.app.arn}/*"]\n}',
                    {"actions": acts}))
                break
            broad = [x for x in acts if x.endswith(":*")]
            if broad:
                out.append(finding(
                    "SEC-005", MEDIUM, "security", rc, f"Широкие права {', '.join(broad)} на все ресурсы",
                    f"`{rc['address']}` выдаёт {', '.join(broad)} на Resource \"*\". "
                    "Перечислите конкретные действия и ARN ресурсов (least privilege).",
                    "", {"actions": broad}))
    if rtype in IAM_ATTACHMENTS and str(a.get("policy_arn", "")).endswith(":policy/AdministratorAccess"):
        out.append(finding(
            "SEC-005", HIGH, "security", rc, "Подключена политика AdministratorAccess",
            f"`{rc['address']}` подключает AdministratorAccess. Создайте политику с минимально "
            "необходимыми правами.", "", {"policy_arn": a.get("policy_arn")}))
    return out


# --------------------------------------------------------------------------- reliability

def check_stateful_changes(rc: dict) -> list[dict]:
    if rc.get("type") not in STATEFUL_TYPES:
        return []
    kind = pp.classify(rc)
    if kind == "delete":
        return [finding(
            "REL-001", CRITICAL, "reliability", rc, "Удаление ресурса с данными",
            f"`{rc['address']}` будет удалён вместе с данными. Убедитесь, что это намеренно "
            "и есть свежий бэкап/снапшот.",
            "lifecycle {\n  prevent_destroy = true\n}", {"actions": list(pp.actions(rc))})]
    if kind == "replace":
        paths = [".".join(str(p) for p in path) for path in rc.get("replace_paths") or []]
        why = f" Причина — изменение атрибутов: {', '.join(paths)}." if paths else ""
        return [finding(
            "REL-002", HIGH, "reliability", rc, "Ресурс с данными будет пересоздан",
            f"`{rc['address']}` будет удалён и создан заново (replace), данные будут потеряны.{why}",
            "lifecycle {\n  prevent_destroy = true\n}\n# или верните прежнее значение атрибута, вызывающего replace",
            {"actions": list(pp.actions(rc)), "replace_paths": paths})]
    return []


def check_backups(rc: dict) -> list[dict]:
    rtype, a, out = rc.get("type"), pp.after(rc), []
    if pp.classify(rc) not in ("create", "update", "replace"):
        return out
    if rtype == "aws_db_instance":
        if a.get("backup_retention_period") == 0:
            out.append(finding(
                "REL-003", HIGH, "reliability", rc, "Автоматические бэкапы отключены",
                f"У `{rc['address']}` backup_retention_period = 0: point-in-time восстановление невозможно.",
                "backup_retention_period = 7", {"backup_retention_period": 0}))
        if a.get("deletion_protection") is False and a.get("skip_final_snapshot") is True:
            out.append(finding(
                "REL-004", LOW, "reliability", rc, "Нет защиты от удаления и финального снапшота",
                f"`{rc['address']}` можно удалить без финального снапшота.",
                "deletion_protection = true\nskip_final_snapshot = false", {}))
    if rtype == "aws_dynamodb_table":
        pitr = a.get("point_in_time_recovery") or []
        enabled = any(isinstance(p, dict) and p.get("enabled") for p in pitr)
        if not enabled:
            out.append(finding(
                "REL-004", LOW, "reliability", rc, "Не включён point-in-time recovery",
                f"Для `{rc['address']}` не включён PITR — случайно удалённые записи не восстановить.",
                "point_in_time_recovery {\n  enabled = true\n}", {}))
    return out


# --------------------------------------------------------------------------- entry point

def evaluate(ctx: pp.PlanContext) -> list[dict]:
    findings: list[dict] = []
    for rc in ctx.changes:
        kind = pp.classify(rc)
        if kind == "noop":
            continue
        findings += check_stateful_changes(rc)
        if kind == "delete":
            continue
        findings += check_open_ingress(rc)
        findings += check_s3_public(rc)
        findings += check_bucket_encryption(rc, ctx)
        findings += check_db_and_volume_encryption(rc)
        findings += check_rds_public(rc)
        findings += check_iam(rc)
        findings += check_backups(rc)
    return dedupe(findings)


def dedupe(findings: list[dict]) -> list[dict]:
    seen, out = set(), []
    for f in findings:
        key = (f["rule_id"], f["address"], f["title"])
        if key not in seen:
            seen.add(key)
            out.append(f)
    return out


def sort_findings(findings: list[dict]) -> list[dict]:
    return sorted(findings, key=lambda f: (SEVERITY_ORDER.get(f["severity"], 9), f["rule_id"], f["address"]))
