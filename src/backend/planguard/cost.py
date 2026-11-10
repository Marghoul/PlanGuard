"""Monthly cost delta from a plan, using a static on-demand price table (us-east-1).

Prices are approximations for 730 hours/month. Usage-based services
(Lambda, S3, DynamoDB on-demand, API Gateway) are not priced: their cost
depends on traffic, not on the plan.
"""
from __future__ import annotations

import json
import os
from typing import Any

from . import plan_parser as pp
from .rules import HIGH, MEDIUM, finding

PRICING_FILE = os.path.join(os.path.dirname(__file__), "pricing.json")
EXPENSIVE_RESOURCE_USD = 30.0
DELTA_MEDIUM_USD = 50.0
DELTA_HIGH_USD = 200.0


def load_default_pricing() -> dict[str, dict[str, float]]:
    with open(PRICING_FILE, encoding="utf-8") as fh:
        return json.load(fh)


def merge_pricing(base: dict, overrides: dict) -> dict:
    merged = {k: dict(v) for k, v in base.items()}
    for rtype, variants in (overrides or {}).items():
        merged.setdefault(rtype, {}).update(variants)
    return merged


def _num(value: Any, default: float = 0.0) -> float:
    try:
        return float(value)
    except (TypeError, ValueError):
        return default


def _lookup(table: dict, key: Any) -> tuple[float | None, str]:
    if key is not None and key in table:
        return float(table[key]), ""
    if "_" in table:
        return float(table["_"]), ""
    if "_default" in table:
        return float(table["_default"]), f"тип `{key}` нет в таблице цен, использована оценка"
    return None, ""


def monthly_price(rtype: str, attrs: dict, pricing: dict) -> tuple[float | None, str]:
    """Price of one resource with the given attributes, or (None, '') if not priced."""
    table = pricing.get(rtype)
    if not table or not isinstance(attrs, dict):
        return None, ""
    if rtype == "aws_instance":
        return _lookup(table, attrs.get("instance_type"))
    if rtype == "aws_db_instance":
        price, note = _lookup(table, attrs.get("instance_class"))
        if price is None:
            return None, note
        if attrs.get("multi_az"):
            price *= 2
        price += _num(attrs.get("allocated_storage")) * _num(table.get("_storage_gb"), 0.115)
        return price, note
    if rtype == "aws_elasticache_cluster":
        price, note = _lookup(table, attrs.get("node_type"))
        return (price * max(1, int(_num(attrs.get("num_cache_nodes"), 1))) if price is not None else None), note
    if rtype == "aws_ebs_volume":
        per_gb, note = _lookup(table, attrs.get("type") or "gp3")
        return (per_gb * _num(attrs.get("size"), 8) if per_gb is not None else None), note
    if rtype == "aws_lb":
        return _lookup(table, attrs.get("load_balancer_type") or "application")
    if rtype == "aws_vpc_endpoint":
        per_az, note = _lookup(table, attrs.get("vpc_endpoint_type") or "Gateway")
        azs = max(1, len(attrs.get("subnet_ids") or []))
        return (per_az * azs if per_az is not None else None), note
    return _lookup(table, None)


def estimate(ctx: pp.PlanContext, pricing: dict) -> dict:
    items, total = [], 0.0
    for rc in ctx.changes:
        kind = pp.classify(rc)
        if kind == "noop":
            continue
        rtype = rc.get("type", "")
        before_price, after_price, notes = None, None, []
        if kind in ("delete", "update", "replace"):
            before_price, note = monthly_price(rtype, pp.before(rc), pricing)
            notes.append(note)
        if kind in ("create", "update", "replace"):
            after_price, note = monthly_price(rtype, pp.after(rc), pricing)
            notes.append(note)
        if before_price is None and after_price is None:
            continue
        delta = (after_price or 0.0) - (before_price or 0.0)
        if kind == "update" and abs(delta) < 0.005:
            continue
        total += delta
        items.append({
            "address": rc["address"],
            "type": rtype,
            "action": kind,
            "before": round(before_price, 2) if before_price is not None else None,
            "after": round(after_price, 2) if after_price is not None else None,
            "delta": round(delta, 2),
            "note": "; ".join(n for n in notes if n),
        })
    items.sort(key=lambda i: -abs(i["delta"]))
    return {
        "currency": "USD",
        "monthly_delta": round(total, 2),
        "items": items,
        "note": "Оценка по on-demand ценам us-east-1 (730 ч/мес); usage-based сервисы не учтены.",
    }


def cost_findings(ctx: pp.PlanContext, cost: dict) -> list[dict]:
    by_address = {rc["address"]: rc for rc in ctx.changes}
    out = []
    for item in cost["items"]:
        if item["action"] in ("create", "replace") and (item["after"] or 0) >= EXPENSIVE_RESOURCE_USD:
            rc = by_address.get(item["address"])
            out.append(finding(
                "COST-001", MEDIUM, "cost", rc, f"Дорогой ресурс: ~${item['after']:.2f}/мес",
                f"`{item['address']}` ({item['type']}) обойдётся примерно в ${item['after']:.2f} в месяц. "
                "Проверьте, нужен ли он в этом окружении, или выберите более дешёвый вариант "
                "(например, VPC gateway endpoints вместо NAT Gateway, t4g вместо t3).",
                "", {"monthly_usd": item["after"]}))
    delta = cost["monthly_delta"]
    if delta >= DELTA_MEDIUM_USD:
        severity = HIGH if delta >= DELTA_HIGH_USD else MEDIUM
        out.append(finding(
            "COST-002", severity, "cost", None, f"Стоимость растёт на ${delta:.2f}/мес",
            f"Суммарно изменение добавит около ${delta:.2f} в месяц к счёту AWS.",
            "", {"monthly_delta": delta}))
    return out
