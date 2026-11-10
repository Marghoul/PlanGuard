"""Lambda `analyzer`: POST /analyze (signed, from GitHub Action) and POST /analyze/manual (dashboard upload)."""
from __future__ import annotations

import json
import logging
import re
import time
import uuid

from . import ai, apigw, config, engine, report, security, store
from . import cost as cost_mod
from .github import GitHubClient, safe_call

log = logging.getLogger()
log.setLevel(logging.INFO)

MAX_BODY_BYTES = 5 * 1024 * 1024
REPO_RE = re.compile(r"^[A-Za-z0-9_.-]{1,100}/[A-Za-z0-9_.-]{1,100}$")
SHA_RE = re.compile(r"^[0-9a-f]{7,40}$")
LABEL_RE = re.compile(r"[^A-Za-z0-9_.-]+")

_pricing_cache: dict | None = None


def _pricing() -> dict:
    global _pricing_cache
    if _pricing_cache is None:
        base = cost_mod.load_default_pricing()
        try:
            _pricing_cache = cost_mod.merge_pricing(base, store.load_pricing_overrides(config.env("PRICING_TABLE")))
        except Exception as exc:  # pricing table is optional, defaults are bundled
            log.warning("pricing table unavailable, using bundled prices: %s", exc)
            _pricing_cache = base
    return _pricing_cache


def _emit_metrics(analysis: dict, source: str, ai_used: bool) -> None:
    """CloudWatch Embedded Metric Format: free custom metrics from a log line."""
    print(json.dumps({
        "_aws": {"Timestamp": int(time.time() * 1000), "CloudWatchMetrics": [{
            "Namespace": "PlanGuard",
            "Dimensions": [["Environment", "Source"]],
            "Metrics": [{"Name": "RiskScore", "Unit": "None"}, {"Name": "Findings", "Unit": "Count"},
                        {"Name": "Blocked", "Unit": "Count"}, {"Name": "AIExplained", "Unit": "Count"}],
        }]},
        "Environment": config.env("ENVIRONMENT", "dev"), "Source": source,
        "RiskScore": analysis["score"], "Findings": len(analysis["findings"]),
        "Blocked": 1 if analysis["verdict"] == "block" else 0, "AIExplained": 1 if ai_used else 0,
    }))


def handler(event, _context):
    route = apigw.route(event)
    body = apigw.raw_body(event)
    if len(body) > MAX_BODY_BYTES:
        return apigw.error(413, "plan is larger than 5 MB")
    manual = route.endswith("/analyze/manual")

    secrets = config.secrets()
    if not manual:
        ok, reason = security.verify(secrets["hmac_secret"], apigw.header(event, "x-planguard-timestamp"),
                                     apigw.header(event, "x-planguard-signature"), body)
        if not ok:
            log.warning("rejected request: %s", reason)
            return apigw.error(401, reason)

    try:
        payload = json.loads(body or b"{}")
    except ValueError:
        return apigw.error(400, "body must be JSON")
    if not isinstance(payload, dict):
        return apigw.error(400, "body must be a JSON object")

    if manual:
        label = LABEL_RE.sub("-", str(payload.get("label") or "upload"))[:60].strip("-") or "upload"
        meta = {"repo": f"manual/{label}", "source": "manual"}
    else:
        repo = str(payload.get("repo", ""))
        if not REPO_RE.match(repo):
            return apigw.error(400, "repo must look like owner/name")
        sha = str(payload.get("sha", "")).lower()
        pr = payload.get("pr")
        meta = {
            "repo": repo, "source": "github",
            "sha": sha if SHA_RE.match(sha) else "",
            "pr": int(pr) if isinstance(pr, int) or (isinstance(pr, str) and pr.isdigit()) else None,
            "ref": str(payload.get("ref", ""))[:200],
            "workdir": str(payload.get("workdir", ""))[:200],
            "run_url": str(payload.get("run_url", ""))[:500] if str(payload.get("run_url", "")).startswith("https://") else "",
        }

    meta["analysis_id"] = uuid.uuid4().hex[:16]
    meta["created_at"] = store.utc_now()
    dashboard = config.env("DASHBOARD_URL").rstrip("/")
    link = f"{dashboard}/#/analysis/{meta['analysis_id']}" if dashboard else ""

    gh = GitHubClient(secrets["github_token"]) if secrets["github_token"] and meta["source"] == "github" else None
    if gh and meta.get("sha"):
        safe_call(gh.set_status, meta["repo"], meta["sha"], "pending", "PlanGuard анализирует план…", link)

    plan = payload.get("plan")
    try:
        analysis = engine.analyze(plan, _pricing(), config.env_int("BLOCK_THRESHOLD", 40))
    except engine.PlanError as exc:
        if gh and meta.get("sha"):
            safe_call(gh.set_status, meta["repo"], meta["sha"], "error", f"Некорректный план: {exc}"[:140], link)
        return apigw.error(400, str(exc))

    ai_result = ai.explain(analysis, engine.ai_context(plan, analysis), secrets["gemini_api_key"],
                           config.env("GEMINI_MODEL", "gemini-flash-latest"))
    ai.merge(analysis, ai_result)

    store.save_plan(config.env("PLANS_BUCKET"), meta["repo"], meta["analysis_id"], plan)
    store.save_analysis(config.env("TABLE_NAME"), meta, analysis, config.env_int("RETENTION_DAYS", 180))

    github_result = {}
    if gh:
        if meta.get("pr"):
            github_result["comment"] = safe_call(gh.upsert_comment, meta["repo"], meta["pr"],
                                                 report.render_comment(analysis, link))
        if meta.get("sha"):
            state = "failure" if analysis["verdict"] == "block" else "success"
            github_result["status"] = safe_call(gh.set_status, meta["repo"], meta["sha"], state,
                                                report.status_description(analysis), link)

    _emit_metrics(analysis, meta["source"], ai_result is not None)
    log.info("analysis %s repo=%s score=%s verdict=%s", meta["analysis_id"], meta["repo"],
             analysis["score"], analysis["verdict"])

    response = {
        "analysis_id": meta["analysis_id"], "url": link, "score": analysis["score"],
        "level": analysis["level"], "verdict": analysis["verdict"],
        "monthly_cost_delta": analysis["cost"]["monthly_delta"],
        "findings": len(analysis["findings"]), "headline": report.headline(analysis),
        "github": github_result,
    }
    if manual:
        response["result"] = analysis
    return apigw.response(200, response)
