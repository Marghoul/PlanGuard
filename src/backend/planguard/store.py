"""Persistence: DynamoDB single table (history, repos, installations, sessions, quotas, AI cache) and S3 plans.

Item types in the `history` table:

| pk                 | sk                      | what                                         |
|--------------------|-------------------------|----------------------------------------------|
| REPO#owner/name    | AN#<ts>#<id>            | one analysis (+ GSI by_id)                   |
| REPOS              | owner/name              | latest score, visibility, installation       |
| INST#<id>          | META                    | GitHub App installation                      |
| SESSION#<sha256>   | META                    | dashboard session (TTL 8 h)                  |
| QUOTA#<scope>      | <YYYY-MM-DD>            | Gemini calls used today (TTL 2 days)         |
| AICACHE            | <sha256 of prompt>      | cached Gemini answer (TTL 7 days)            |
"""
from __future__ import annotations

import json
import time
from datetime import datetime, timezone
from decimal import Decimal

import boto3
from boto3.dynamodb.conditions import Key
from botocore.exceptions import ClientError

from . import plan_parser as pp

MAX_RESULT_BYTES = 300_000
AI_CACHE_TTL = 7 * 86400
SUMMARY_FIELDS = ["analysis_id", "repo", "pr", "sha", "ref", "source", "created_at", "score",
                  "level", "verdict", "cost_delta", "findings_count", "workdir", "run_url", "ai_source"]

_ddb = boto3.resource("dynamodb")
_s3 = boto3.client("s3")


def _table(name: str):
    return _ddb.Table(name)


def _dec(value: float) -> Decimal:
    return Decimal(str(round(float(value), 2)))


def plain(value):
    """DynamoDB Decimals -> int/float, recursively."""
    if isinstance(value, Decimal):
        return int(value) if value == value.to_integral_value() else float(value)
    if isinstance(value, list):
        return [plain(v) for v in value]
    if isinstance(value, dict):
        return {k: plain(v) for k, v in value.items()}
    return value


def utc_now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def today() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%d")


# --------------------------------------------------------------------------- plans & analyses

def save_plan(bucket: str, repo: str, analysis_id: str, plan: dict) -> str:
    key = f"plans/{repo}/{analysis_id}.json"
    _s3.put_object(
        Bucket=bucket, Key=key,
        Body=json.dumps(pp.redact_plan(plan), ensure_ascii=False).encode("utf-8"),
        ContentType="application/json", ServerSideEncryption="AES256",
    )
    return key


def _compact_result(analysis: dict) -> str:
    text = json.dumps(analysis, ensure_ascii=False, default=str)
    if len(text.encode("utf-8")) <= MAX_RESULT_BYTES:
        return text
    trimmed = {**analysis, "mermaid": 'flowchart LR\n  big["Diagram is too large"]'}
    trimmed["findings"] = [{**f, "ai_fix": "", "fix": ""} for f in analysis["findings"]][:100]
    return json.dumps(trimmed, ensure_ascii=False, default=str)[:MAX_RESULT_BYTES]


def save_analysis(table_name: str, meta: dict, analysis: dict, retention_days: int,
                  private: bool, installation_id: int | None) -> None:
    table = _table(table_name)
    summary = {
        **{k: v for k, v in meta.items() if v not in (None, "")},
        "score": analysis["score"],
        "level": analysis["level"],
        "verdict": analysis["verdict"],
        "cost_delta": _dec(analysis["cost"]["monthly_delta"]),
        "findings_count": len(analysis["findings"]),
        "ai_source": analysis.get("ai_source", ""),
    }
    table.put_item(Item={
        "pk": f"REPO#{meta['repo']}",
        "sk": f"AN#{meta['created_at']}#{meta['analysis_id']}",
        "gsi1pk": meta["analysis_id"],
        **summary,
        "result_json": _compact_result(analysis),
        "expires_at": int(time.time()) + retention_days * 86400,
    })
    values = {
        ":s": analysis["score"], ":l": analysis["level"], ":v": analysis["verdict"],
        ":id": meta["analysis_id"], ":t": meta["created_at"],
        ":c": _dec(analysis["cost"]["monthly_delta"]), ":one": 1, ":p": private,
    }
    expr = ("SET last_score = :s, last_level = :l, last_verdict = :v, last_analysis_id = :id, "
            "updated_at = :t, last_cost_delta = :c, #private = :p")
    if installation_id:
        expr += ", installation_id = :inst, installed = :yes"
        values.update({":inst": installation_id, ":yes": True})
    table.update_item(
        Key={"pk": "REPOS", "sk": meta["repo"]},
        UpdateExpression=expr + " ADD analyses :one",
        ExpressionAttributeNames={"#private": "private"},
        ExpressionAttributeValues=values,
    )


def list_repos(table_name: str) -> list[dict]:
    items, kwargs = [], {"KeyConditionExpression": Key("pk").eq("REPOS")}
    table = _table(table_name)
    while True:
        resp = table.query(**kwargs)
        items += resp.get("Items", [])
        if "LastEvaluatedKey" not in resp:
            break
        kwargs["ExclusiveStartKey"] = resp["LastEvaluatedKey"]
    for item in items:
        item["repo"] = item.pop("sk")
        item.pop("pk", None)
    return sorted((plain(i) for i in items), key=lambda i: i.get("updated_at", ""), reverse=True)


def get_repo(table_name: str, repo: str) -> dict | None:
    item = _table(table_name).get_item(Key={"pk": "REPOS", "sk": repo}).get("Item")
    return plain(item) if item else None


def list_history(table_name: str, repo: str, limit: int = 50) -> list[dict]:
    names = {f"#{f}": f for f in SUMMARY_FIELDS}
    resp = _table(table_name).query(
        KeyConditionExpression=Key("pk").eq(f"REPO#{repo}"),
        ScanIndexForward=False, Limit=limit,
        ProjectionExpression=", ".join(names), ExpressionAttributeNames=names,
    )
    return plain(resp.get("Items", []))


def get_analysis(table_name: str, analysis_id: str) -> dict | None:
    table = _table(table_name)
    keys = table.query(IndexName="by_id", KeyConditionExpression=Key("gsi1pk").eq(analysis_id), Limit=1).get("Items", [])
    if not keys:
        return None
    item = table.get_item(Key={"pk": keys[0]["pk"], "sk": keys[0]["sk"]}).get("Item")
    if not item:
        return None
    result = json.loads(item.pop("result_json", "{}"))
    meta = plain({k: item[k] for k in SUMMARY_FIELDS if k in item})
    return {"meta": meta, "result": result}


# --------------------------------------------------------------------------- installations (webhooks)

def apply_installation_change(table_name: str, change: dict) -> None:
    table = _table(table_name)
    inst = change["installation"]
    now = utc_now()
    table.put_item(Item={
        "pk": f"INST#{inst['id']}", "sk": "META", "account": inst["account"], "type": inst["type"],
        "status": change["status"], "updated_at": now,
    })
    active = change["status"] == "active"
    for repo, private in change["added"].items():
        table.update_item(
            Key={"pk": "REPOS", "sk": repo},
            UpdateExpression="SET installation_id = :i, installed = :a, #private = :p, "
                             "updated_at = if_not_exists(updated_at, :t)",
            ExpressionAttributeNames={"#private": "private"},
            ExpressionAttributeValues={":i": inst["id"], ":a": active, ":p": private, ":t": now},
        )
    for repo in change["removed"]:
        try:
            table.update_item(
                Key={"pk": "REPOS", "sk": repo},
                UpdateExpression="SET installed = :f",
                ConditionExpression="attribute_exists(pk)",
                ExpressionAttributeValues={":f": False},
            )
        except ClientError as exc:
            if exc.response["Error"]["Code"] != "ConditionalCheckFailedException":
                raise


def set_onboarding(table_name: str, repo: str, pr_url: str) -> None:
    _table(table_name).update_item(
        Key={"pk": "REPOS", "sk": repo},
        UpdateExpression="SET onboarding_pr = :u, onboarding_at = :t",
        ExpressionAttributeValues={":u": pr_url, ":t": utc_now()},
    )


# --------------------------------------------------------------------------- sessions

def put_session(table_name: str, key: str, data: dict, ttl_seconds: int) -> None:
    table = _table(table_name)
    expires = int(time.time()) + ttl_seconds
    table.put_item(Item={"pk": f"SESSION#{key}", "sk": "META", **data, "expires_at": expires})
    # Pointers so installation webhooks can refresh the repository list of open sessions
    # (repos added after sign-in show up without signing in again).
    table.put_item(Item={"pk": f"USERSESS#{data['login'].lower()}", "sk": key, "expires_at": expires})
    for inst in data.get("installations") or []:
        table.put_item(Item={"pk": f"INSTSESS#{inst['id']}", "sk": key, "expires_at": expires})


def _session_keys(table, pk: str) -> set[str]:
    items = table.query(KeyConditionExpression=Key("pk").eq(pk)).get("Items", [])
    return {i["sk"] for i in items if int(i.get("expires_at", 0)) >= time.time()}


def sync_sessions(table_name: str, change: dict, sender: str = "") -> int:
    """Apply an installation change to the repository lists of open sessions.

    Sessions are found through INSTSESS#<installation> pointers, and for a brand-new
    installation through USERSESS#<sender> (the user who just installed the App).
    """
    from .auth import merge_repos

    added, removed = list(change["added"]), list(change["removed"])
    if not added and not removed:
        return 0
    table = _table(table_name)
    inst = change["installation"]
    keys = _session_keys(table, f"INSTSESS#{inst['id']}")
    new_keys = _session_keys(table, f"USERSESS#{sender.lower()}") - keys if sender else set()
    updated = 0
    for key in keys | new_keys:
        item = table.get_item(Key={"pk": f"SESSION#{key}", "sk": "META"}).get("Item")
        if not item or int(item.get("expires_at", 0)) < time.time():
            continue
        installations = plain(item.get("installations") or [])
        entry = next((i for i in installations if int(i["id"]) == int(inst["id"])), None)
        login = str(item.get("login", "")).lower()
        is_owner = inst["type"] == "User" and inst["account"].lower() == login
        # Only the account owner / org admin is guaranteed to see every repository of the installation.
        # Other org members get removals only and pick up additions at their next sign-in.
        may_add = is_owner or bool(entry and entry.get("can_manage"))
        values = {":r": merge_repos(item.get("repos") or [], added if may_add else [], removed)}
        expr = "SET repos = :r"
        if key in new_keys and entry is None and is_owner:
            installations.append({"id": inst["id"], "account": inst["account"], "type": inst["type"],
                                  "can_manage": True, "repos": len(added)})
            values[":i"] = installations
            expr += ", installations = :i"
            table.put_item(Item={"pk": f"INSTSESS#{inst['id']}", "sk": key, "expires_at": int(item["expires_at"])})
        elif key in new_keys and entry is None:
            continue
        table.update_item(Key={"pk": f"SESSION#{key}", "sk": "META"}, UpdateExpression=expr,
                          ExpressionAttributeValues=values)
        updated += 1
    return updated


def get_session(table_name: str, key: str) -> dict | None:
    item = _table(table_name).get_item(Key={"pk": f"SESSION#{key}", "sk": "META"}).get("Item")
    if not item or int(item.get("expires_at", 0)) < time.time():
        return None  # DynamoDB TTL deletes lazily, so expiry is checked here too
    item = plain(item)
    item.pop("pk", None)
    item.pop("sk", None)
    return item


def delete_session(table_name: str, key: str) -> None:
    _table(table_name).delete_item(Key={"pk": f"SESSION#{key}", "sk": "META"})


# --------------------------------------------------------------------------- Gemini quota & cache

def quota_take(table_name: str, scope: str, limit: int) -> bool:
    """Atomically count one Gemini call; False when today's limit is reached."""
    if limit <= 0:
        return False
    try:
        _table(table_name).update_item(
            Key={"pk": f"QUOTA#{scope}", "sk": today()},
            UpdateExpression="ADD used :one SET expires_at = :exp",
            ConditionExpression="attribute_not_exists(used) OR used < :limit",
            ExpressionAttributeValues={":one": 1, ":limit": limit, ":exp": int(time.time()) + 2 * 86400},
        )
        return True
    except ClientError as exc:
        if exc.response["Error"]["Code"] == "ConditionalCheckFailedException":
            return False
        raise


def quota_used(table_name: str, scope: str) -> int:
    item = _table(table_name).get_item(Key={"pk": f"QUOTA#{scope}", "sk": today()}).get("Item")
    return int(item.get("used", 0)) if item else 0


def ai_cache_get(table_name: str, key: str) -> dict | None:
    item = _table(table_name).get_item(Key={"pk": "AICACHE", "sk": key}).get("Item")
    if not item or int(item.get("expires_at", 0)) < time.time():
        return None
    return json.loads(item["result_json"])


def ai_cache_put(table_name: str, key: str, result: dict) -> None:
    _table(table_name).put_item(Item={
        "pk": "AICACHE", "sk": key, "result_json": json.dumps(result, ensure_ascii=False)[:200_000],
        "expires_at": int(time.time()) + AI_CACHE_TTL,
    })


# --------------------------------------------------------------------------- pricing

def load_pricing_overrides(table_name: str) -> dict:
    if not table_name:
        return {}
    table = _table(table_name)
    out: dict[str, dict[str, float]] = {}
    kwargs: dict = {}
    while True:
        resp = table.scan(**kwargs)
        for item in resp.get("Items", []):
            out.setdefault(item["pk"], {})[item["sk"]] = float(item["monthly_usd"])
        if "LastEvaluatedKey" not in resp:
            return out
        kwargs["ExclusiveStartKey"] = resp["LastEvaluatedKey"]
