"""Pure analysis pipeline: plan JSON in, deterministic verdict out (no AWS, no network)."""
from __future__ import annotations

from collections import Counter

from . import cost as cost_mod
from . import diagram, i18n, rules, scoring
from . import plan_parser as pp


class PlanError(ValueError):
    """The payload is not a `terraform show -json` plan."""


def validate_plan(plan: object) -> dict:
    if not isinstance(plan, dict) or "format_version" not in plan:
        raise PlanError("expected the output of `terraform show -json <planfile>` (no format_version field)")
    if not isinstance(plan.get("resource_changes", []), list):
        raise PlanError("resource_changes must be a list")
    return plan


def localize(findings: list[dict], cost: dict, lang: str) -> None:
    """Set title/message/note to the report language; `texts`/`notes` keep both for the dashboard."""
    for f in findings:
        text = (f.get("texts") or {}).get(lang)
        if text:
            f["title"], f["message"] = text["title"], text["message"]
    cost["note"] = (cost.get("notes") or {}).get(lang, cost.get("note", ""))


def analyze(plan: dict, pricing: dict | None = None,
            block_threshold: int = scoring.DEFAULT_BLOCK_THRESHOLD, lang: str = i18n.DEFAULT) -> dict:
    validate_plan(plan)
    lang = i18n.norm(lang)
    pricing = pricing or cost_mod.load_default_pricing()
    ctx = pp.PlanContext(plan)

    findings = rules.evaluate(ctx)
    cost = cost_mod.estimate(ctx, pricing)
    findings = rules.sort_findings(findings + cost_mod.cost_findings(ctx, cost))
    localize(findings, cost, lang)
    score = scoring.compute(findings, block_threshold, lang)

    kinds = Counter(pp.classify(rc) for rc in ctx.changes)
    return {
        **score,
        "lang": lang,
        "findings": findings,
        "cost": cost,
        "changes": {k: kinds.get(k, 0) for k in ("create", "update", "replace", "delete")},
        "resources": [
            {"address": rc["address"], "type": rc.get("type"), "action": pp.classify(rc)}
            for rc in ctx.changed()
        ],
        "mermaid": diagram.build(ctx, findings, lang),
        "graph": diagram.build_graph(ctx, findings),
        "terraform_version": plan.get("terraform_version"),
    }


def ai_context(plan: dict, analysis: dict, max_chars: int = 1500) -> list[dict]:
    """Redacted config of resources that have findings — the only plan data sent to the LLM."""
    import json

    wanted = {f["address"] for f in analysis["findings"]}
    out = []
    for rc in pp.resource_changes(plan):
        if rc["address"] in wanted:
            cfg = json.dumps(pp.redacted_after(rc), ensure_ascii=False, default=str)
            out.append({"address": rc["address"], "type": rc.get("type"), "after": cfg[:max_chars]})
    return out
