"""Markdown PR comment and commit-status texts."""
from __future__ import annotations

from .ai import SOURCES as AI_SOURCES

MARKER = "<!-- planguard-report -->"
SEVERITY_ICON = {"critical": "🔴", "high": "🟠", "medium": "🟡", "low": "🔵"}
VERDICT_TEXT = {
    "block": "⛔ merge заблокирован",
    "warn": "⚠️ можно применять с осторожностью",
    "pass": "✅ можно применять",
}
MAX_COMMENT = 60000


def _safe(text: str) -> str:
    """Neutralise @mentions and HTML comment markers coming from plan/AI text."""
    return (text or "").replace("@", "@​").replace("<!--", "&lt;!--")


def _code(text: str) -> str:
    return (text or "").replace("```", "ˋˋˋ")


def _money(value: float) -> str:
    sign = "+" if value >= 0 else "−"
    return f"{sign}${abs(value):.2f}/мес"


def headline(a: dict) -> str:
    icon = "⚠️" if a["verdict"] != "pass" else "✅"
    return f"{icon} Риск: {a['level_label']} ({a['score']}/100)"


def status_description(a: dict) -> str:
    """GitHub limits commit status descriptions to 140 chars."""
    text = f"Риск {a['score']}/100 ({a['level_label']}), {len(a['findings'])} находок, {_money(a['cost']['monthly_delta'])}"
    return text[:140]


def render_comment(a: dict, dashboard_url: str = "") -> str:
    ch = a["changes"]
    lines = [
        MARKER,
        f"## 🛡️ PlanGuard — {headline(a)} — {VERDICT_TEXT[a['verdict']]}",
        "",
        f"**Ожидаемая стоимость:** {_money(a['cost']['monthly_delta'])} · "
        f"**Изменения:** +{ch['create']} создать, ~{ch['update']} изменить, "
        f"±{ch['replace']} пересоздать, −{ch['delete']} удалить",
        "",
    ]
    if a.get("ai") and a["ai"].get("summary"):
        lines += [f"> {_safe(a['ai']['summary'])}", ""]

    if a["findings"]:
        lines += ["| | Правило | Ресурс | Проблема |", "|---|---|---|---|"]
        for f in a["findings"]:
            lines.append(
                f"| {SEVERITY_ICON[f['severity']]} {f['severity']} | `{f['rule_id']}` | "
                f"`{_safe(f['address'])}` | {_safe(f['title']).replace('|', '/')} |")
        lines += ["", "<details><summary><b>Объяснения и предложения исправлений</b></summary>", ""]
        for f in a["findings"]:
            explanation = f.get("ai_explanation") or f["message"]
            fix = f.get("ai_fix") or f.get("fix")
            lines += [f"#### {SEVERITY_ICON[f['severity']]} {f['rule_id']} · `{_safe(f['address'])}`",
                      _safe(explanation), ""]
            if fix:
                lines += ["```hcl", _code(fix), "```", ""]
        lines += ["</details>", ""]
    else:
        lines += ["Рисков не найдено. 🎉", ""]

    if a["cost"]["items"]:
        lines += ["<details><summary><b>Стоимость по ресурсам</b></summary>", "",
                  "| Ресурс | Действие | Δ $/мес |", "|---|---|---|"]
        for item in a["cost"]["items"][:20]:
            lines.append(f"| `{_safe(item['address'])}` | {item['action']} | {item['delta']:+.2f} |")
        lines += ["", f"_{a['cost']['note']}_", "</details>", ""]

    footer = []
    if dashboard_url:
        footer.append(f"[Открыть в дашборде]({dashboard_url})")
    footer.append("риски найдены детерминированными правилами")
    source_label = AI_SOURCES.get(a.get("ai_source") or "", "")
    if a.get("ai"):
        footer.append(f"объяснения: {a['ai'].get('model')}" + (f" — {source_label}" if source_label else ""))
    elif source_label:
        footer.append(source_label)
    lines.append("<sub>" + " · ".join(footer) + "</sub>")
    return "\n".join(lines)[:MAX_COMMENT]
