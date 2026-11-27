"""Markdown PR comment and commit-status texts (report language: en or ru)."""
from __future__ import annotations

from . import i18n

MARKER = "<!-- planguard-report -->"
SEVERITY_ICON = {"critical": "🔴", "high": "🟠", "medium": "🟡", "low": "🔵"}
MAX_COMMENT = 60000


def _lang(a: dict) -> str:
    return i18n.norm(a.get("lang"))


def _safe(text: str) -> str:
    """Neutralise @mentions and HTML comment markers coming from plan/AI text."""
    return (text or "").replace("@", "@​").replace("<!--", "&lt;!--")


def _code(text: str) -> str:
    return (text or "").replace("```", "ˋˋˋ")


def money(value: float, lang: str = i18n.DEFAULT) -> str:
    sign = "+" if value >= 0 else "−"
    return f"{sign}${abs(value):.2f}{i18n.t('per_month', lang)}"


def headline(a: dict) -> str:
    icon = "⚠️" if a["verdict"] != "pass" else "✅"
    return f"{icon} " + i18n.t("headline", _lang(a), level=a["level_label"], score=a["score"])


def status_description(a: dict) -> str:
    """GitHub limits commit status descriptions to 140 chars."""
    lang = _lang(a)
    return i18n.t("status", lang, score=a["score"], level=a["level_label"], findings=len(a["findings"]),
                  cost=money(a["cost"]["monthly_delta"], lang))[:140]


def ai_source_label(a: dict) -> str:
    source = a.get("ai_source") or "none"
    key = f"ai.{source}"
    return i18n.t(key, _lang(a)) if key in i18n.TEXT else ""


def render_comment(a: dict, dashboard_url: str = "") -> str:
    lang = _lang(a)
    t = lambda key, **kw: i18n.t(key, lang, **kw)  # noqa: E731
    ch = a["changes"]
    lines = [
        MARKER,
        f"## 🛡️ PlanGuard — {headline(a)} — {t('verdict.' + a['verdict'])}",
        "",
        f"**{t('cost_label')}:** {money(a['cost']['monthly_delta'], lang)} · "
        f"**{t('changes_label')}:** " + t("changes", **ch),
        "",
    ]
    if a.get("ai") and a["ai"].get("summary"):
        lines += [f"> {_safe(a['ai']['summary'])}", ""]

    if a["findings"]:
        lines += [t("table_header"), "|---|---|---|---|"]
        for f in a["findings"]:
            lines.append(
                f"| {SEVERITY_ICON[f['severity']]} {f['severity']} | `{f['rule_id']}` | "
                f"`{_safe(f['address'])}` | {_safe(f['title']).replace('|', '/')} |")
        lines += ["", f"<details><summary><b>{t('details')}</b></summary>", ""]
        for f in a["findings"]:
            explanation = f.get("ai_explanation") or f["message"]
            fix = f.get("ai_fix") or f.get("fix")
            lines += [f"#### {SEVERITY_ICON[f['severity']]} {f['rule_id']} · `{_safe(f['address'])}`",
                      _safe(explanation), ""]
            if fix:
                lines += ["```hcl", _code(fix), "```", ""]
        lines += ["</details>", ""]
    else:
        lines += [t("no_findings"), ""]

    if a["cost"]["items"]:
        lines += [f"<details><summary><b>{t('cost_details')}</b></summary>", "",
                  t("cost_header"), "|---|---|---|"]
        for item in a["cost"]["items"][:20]:
            lines.append(f"| `{_safe(item['address'])}` | {item['action']} | {item['delta']:+.2f} |")
        lines += ["", f"_{a['cost']['note']}_", "</details>", ""]

    footer = []
    if dashboard_url:
        footer.append(f"[{t('open_dashboard')}]({dashboard_url})")
    footer.append(t("rules_footer"))
    source_label = ai_source_label(a)
    if a.get("ai"):
        footer.append(t("ai_footer", model=a["ai"].get("model")) + (f" — {source_label}" if source_label else ""))
    elif source_label:
        footer.append(source_label)
    lines.append("<sub>" + " · ".join(footer) + "</sub>")
    return "\n".join(lines)[:MAX_COMMENT]
