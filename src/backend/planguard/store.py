"""Persistence: DynamoDB (history, pricing) and S3 (redacted plans)."""
from __future__ import annotations

import json
import time
from datetime import datetime, timezone
from decimal import Decimal

import boto3
from boto3.dynamodb.conditions import Key

from . import plan_parser as pp

MAX_RESULT_BYTES = 300_000
SUMMARY_FIELDS = ["analysis_id", "repo", "pr", "sha", "ref", "source", "created_at", "score",
                  "level", "verdict", "cost_delta", "findings_count", "workdir", "run_url"]

_ddb = boto3.resource("dynamodb")
_s3 = boto3.client("s3")


def _dec(value: float) -> Decimal:
    return Decimal(str(round(float(value), 2)))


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
    trimmed = {**analysis, "mermaid": 'flowchart LR\n  big["Диаграмма слишком большая"]'}
    trimmed["findings"] = [{**f, "ai_fix": "", "fix": ""} for f in analysis["findings"]][:100]
    return json.dumps(trimmed, ensure_ascii=False, default=str)[:MAX_RESULT_BYTES]


def save_analysis(table_name: str, meta: dict, analysis: dict, retention_days: int) -> None:
    table = _ddb.Table(table_name)
    now_epoch = int(time.time())
    summary = {
        **{k: v for k, v in meta.items() if v not in (None, "")},
        "score": analysis["score"],
        "level": analysis["level"],
        "verdict": analysis["verdict"],
        "cost_delta": _dec(analysis["cost"]["monthly_delta"]),
        "findings_count": len(analysis["findings"]),
    }
    table.put_item(Item={
        "pk": f"REPO#{meta['repo']}",
        "sk": f"AN#{meta['created_at']}#{meta['analysis_id']}",
        "gsi1pk": meta["analysis_id"],
        **summary,
        "result_json": _compact_result(analysis),
        "expires_at": now_epoch + retention_days * 86400,
    })
    table.update_item(
        Key={"pk": "REPOS", "sk": meta["repo"]},
        UpdateExpression=("SET last_score = :s, last_level = :l, last_verdict = :v, last_analysis_id = :id, "
                          "updated_at = :t, last_cost_delta = :c ADD analyses :one"),
        ExpressionAttributeValues={
            ":s": analysis["score"], ":l": analysis["level"], ":v": analysis["verdict"],
            ":id": meta["analysis_id"], ":t": meta["created_at"],
            ":c": _dec(analysis["cost"]["monthly_delta"]), ":one": 1,
        },
    )


def list_repos(table_name: str) -> list[dict]:
    table = _ddb.Table(table_name)
    items = table.query(KeyConditionExpression=Key("pk").eq("REPOS")).get("Items", [])
    for item in items:
        item["repo"] = item.pop("sk")
        item.pop("pk", None)
    return sorted(items, key=lambda i: i.get("updated_at", ""), reverse=True)


def list_history(table_name: str, repo: str, limit: int = 50) -> list[dict]:
    table = _ddb.Table(table_name)
    names = {f"#{f}": f for f in SUMMARY_FIELDS}
    resp = table.query(
        KeyConditionExpression=Key("pk").eq(f"REPO#{repo}"),
        ScanIndexForward=False, Limit=limit,
        ProjectionExpression=", ".join(names), ExpressionAttributeNames=names,
    )
    return resp.get("Items", [])


def get_analysis(table_name: str, analysis_id: str) -> dict | None:
    table = _ddb.Table(table_name)
    keys = table.query(IndexName="by_id", KeyConditionExpression=Key("gsi1pk").eq(analysis_id), Limit=1).get("Items", [])
    if not keys:
        return None
    item = table.get_item(Key={"pk": keys[0]["pk"], "sk": keys[0]["sk"]}).get("Item")
    if not item:
        return None
    result = json.loads(item.pop("result_json", "{}"))
    meta = {k: item[k] for k in SUMMARY_FIELDS if k in item}
    return {"meta": meta, "result": result}


def load_pricing_overrides(table_name: str) -> dict:
    if not table_name:
        return {}
    table = _ddb.Table(table_name)
    out: dict[str, dict[str, float]] = {}
    kwargs: dict = {}
    while True:
        resp = table.scan(**kwargs)
        for item in resp.get("Items", []):
            out.setdefault(item["pk"], {})[item["sk"]] = float(item["monthly_usd"])
        if "LastEvaluatedKey" not in resp:
            return out
        kwargs["ExclusiveStartKey"] = resp["LastEvaluatedKey"]


def utc_now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
