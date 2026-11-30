"""Lambda `analyzer`.

POST /analyze         — from the GitHub Action. Authenticated by a GitHub Actions OIDC token;
                        the repository must have the PlanGuard GitHub App installed.
POST /analyze/manual  — dashboard upload. Requires a signed-in user; stored as manual/<login>.
"""
from __future__ import annotations

import functools
import json
import logging
import re
import time
import uuid

from . import ai, ai_budget, apigw, auth, config, engine, i18n, jwt_rsa, oidc, report, sessions, store
from . import cost as cost_mod
from .github import GitHubApp, NotInstalled, safe_call

log = logging.getLogger()
log.setLevel(logging.INFO)

MAX_BODY_BYTES = 5 * 1024 * 1024
SHA_RE = re.compile(r"^[0-9a-f]{7,40}$")
LABEL_RE = re.compile(r"[^A-Za-z0-9_.-]+")

_pricing_cache: dict | None = None
_app: GitHubApp | None = None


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


def _github_app() -> GitHubApp | None:
    global _app
    if _app is None:
        app_id = config.env("GITHUB_APP_ID")
        key = config.secrets("github_app_private_key")["github_app_private_key"]
        if not app_id or not key:
            return None
        _app = GitHubApp(app_id, key)
    return _app


def _emit_metrics(analysis: dict, source: str) -> None:
    """CloudWatch Embedded Metric Format: free custom metrics from a log line."""
    ai_used = analysis.get("ai_source") in ("service", "byok", "cache")
    print(json.dumps({
        "_aws": {"Timestamp": int(time.time() * 1000), "CloudWatchMetrics": [{
            "Namespace": "PlanGuard",
            "Dimensions": [["Environment", "Source"]],
            "Metrics": [{"Name": "RiskScore", "Unit": "None"}, {"Name": "Findings", "Unit": "Count"},
                        {"Name": "Blocked", "Unit": "Count"}, {"Name": "AIExplained", "Unit": "Count"},
                        {"Name": "AICacheHit", "Unit": "Count"}, {"Name": "AIQuotaExceeded", "Unit": "Count"}],
        }]},
        "Environment": config.env("ENVIRONMENT", "dev"), "Source": source,
        "RiskScore": analysis["score"], "Findings": len(analysis["findings"]),
        "Blocked": 1 if analysis["verdict"] == "block" else 0, "AIExplained": 1 if ai_used else 0,
        "AICacheHit": 1 if analysis.get("ai_source") == "cache" else 0,
        "AIQuotaExceeded": 1 if analysis.get("ai_source") == "quota" else 0,
    }))


def _authenticate_action(event: dict, payload: dict) -> tuple[dict | None, dict | None]:
    """Returns (meta, error_response)."""
    token = auth.bearer_token(event.get("headers") or {})
    if not token:
        log.warning("rejected request: no bearer token")
        return None, apigw.error(401, "missing OIDC token: add `permissions: id-token: write` to the workflow")
    try:
        claims = oidc.verify_actions_token(token, config.env("OIDC_AUDIENCE", "planguard"))
    except (jwt_rsa.JWTError, OSError) as exc:
        log.warning("rejected OIDC token: %s", exc)
        return None, apigw.error(401, f"invalid OIDC token: {exc}")

    sha = str(payload.get("sha", "")).lower()
    pr = oidc.pr_number(claims)
    meta = {
        "repo": claims["repository"],             # from the signed token, never from the body
        "source": "github",
        "sha": sha if SHA_RE.match(sha) else "",
        "pr": pr,
        "ref": str(claims.get("ref", ""))[:200],
        "workdir": str(payload.get("workdir", ""))[:200],
        "run_url": (f"https://github.com/{claims['repository']}/actions/runs/{claims['run_id']}"
                    if str(claims.get("run_id", "")).isdigit() else ""),
        "private": oidc.is_private(claims),
    }
    return meta, None


def handler(event, _context):
    route = apigw.route(event)
    body = apigw.raw_body(event)
    if len(body) > MAX_BODY_BYTES:
        return apigw.error(413, "plan is larger than 5 MB")
    try:
        payload = json.loads(body or b"{}")
    except ValueError:
        return apigw.error(400, "body must be JSON")
    if not isinstance(payload, dict):
        return apigw.error(400, "body must be a JSON object")

    table = config.env("TABLE_NAME")
    # Bot texts (PR comment, status, Gemini) use REPORT_LANGUAGE; manual uploads may ask for the dashboard language.
    lang = i18n.norm(config.env("REPORT_LANGUAGE", i18n.DEFAULT))
    dashboard = config.env("DASHBOARD_URL").rstrip("/")
    gh, installation_id, quota_scope, quota_limit = None, None, "", 0

    if route.endswith("/analyze/manual"):
        session = sessions.current(event)
        if not session:
            return apigw.error(401, "Sign in with GitHub to upload plans manually", code="sign_in_required")
        label = LABEL_RE.sub("-", str(payload.get("label") or "upload"))[:60].strip("-") or "upload"
        meta = {"repo": auth.manual_repo(session["login"]), "source": "manual", "workdir": label, "private": True}
        lang = i18n.norm(str(payload.get("lang") or lang))
        quota_scope, quota_limit = f"user:{session['login']}", config.env_int("MANUAL_AI_DAILY_LIMIT", 10)
    else:
        meta, err = _authenticate_action(event, payload)
        if err:
            return err
        app = _github_app()
        if app is None:
            return apigw.error(503, "GitHub App is not configured on the server")
        try:
            gh, installation_id = app.client_for_repo(meta["repo"])
        except NotInstalled:
            slug = config.env("GITHUB_APP_SLUG")
            hint = f" Install it: https://github.com/apps/{slug}/installations/new" if slug else ""
            return apigw.error(403, f"The PlanGuard GitHub App is not installed on {meta['repo']}.{hint}")
        quota_scope, quota_limit = f"inst:{installation_id}", config.env_int("AI_DAILY_LIMIT", 30)

    private = meta.pop("private")
    meta["analysis_id"] = uuid.uuid4().hex[:16]
    meta["created_at"] = store.utc_now()
    link = f"{dashboard}/#/analysis/{meta['analysis_id']}" if dashboard else ""

    # Benchmark mode: the full authenticated path (OIDC, App lookup, rules, AI budget and cache)
    # runs, but nothing is stored and nothing is written to GitHub, so load tests do not
    # pollute the history, the trend chart or pull requests.
    dry_run = payload.get("dry_run") is True and meta["source"] == "github"
    if dry_run:
        gh, link = None, ""

    if gh and meta.get("sha"):
        safe_call(gh.set_status, meta["repo"], meta["sha"], "pending", i18n.t("status_pending", lang), link)

    plan = payload.get("plan")
    try:
        analysis = engine.analyze(plan, _pricing(), config.env_int("BLOCK_THRESHOLD", 40), lang)
    except engine.PlanError as exc:
        if gh and meta.get("sha"):
            safe_call(gh.set_status, meta["repo"], meta["sha"], "error", i18n.t("status_invalid", lang, error=exc)[:140], link)
        return apigw.error(400, str(exc))

    model = config.env("GEMINI_MODEL", "gemini-flash-latest")
    ai_result, ai_source = ai_budget.explain_with_budget(
        analysis, engine.ai_context(plan, analysis),
        model=model,
        service_key=config.secrets("gemini_api_key")["gemini_api_key"],
        byok_key=config.byok_get(installation_id),
        quota_take=lambda: store.quota_take(table, quota_scope, quota_limit),
        cache_get=lambda k: store.ai_cache_get(table, k),
        cache_put=lambda k, v: store.ai_cache_put(table, k, v),
        explain_fn=functools.partial(ai.explain, fallback_model=config.env("GEMINI_FALLBACK_MODEL")),
    )
    ai.merge(analysis, ai_result, ai_source)

    if not dry_run:
        store.save_plan(config.env("PLANS_BUCKET"), meta["repo"], meta["analysis_id"], plan)
        store.save_analysis(table, meta, analysis, config.env_int("RETENTION_DAYS", 180), private, installation_id)

    github_result = {}
    if gh:
        if meta.get("pr"):
            github_result["comment"] = safe_call(gh.upsert_comment, meta["repo"], meta["pr"],
                                                 report.render_comment(analysis, link))
        if meta.get("sha"):
            state = "failure" if analysis["verdict"] == "block" else "success"
            github_result["status"] = safe_call(gh.set_status, meta["repo"], meta["sha"], state,
                                                report.status_description(analysis), link)

    _emit_metrics(analysis, meta["source"])
    log.info("analysis %s repo=%s score=%s verdict=%s ai=%s", meta["analysis_id"], meta["repo"],
             analysis["score"], analysis["verdict"], ai_source)

    response = {
        "analysis_id": meta["analysis_id"], "url": link, "repo": meta["repo"], "score": analysis["score"],
        "level": analysis["level"], "verdict": analysis["verdict"],
        "monthly_cost_delta": analysis["cost"]["monthly_delta"],
        "findings": len(analysis["findings"]), "headline": report.headline(analysis),
        "ai_source": ai_source, "github": github_result, "dry_run": dry_run,
    }
    if meta["source"] == "manual":
        response["result"] = analysis
    return apigw.response(200, response)
