"""Mermaid flowchart of the changed resources, with deletions highlighted in red."""
from __future__ import annotations

from collections import defaultdict

from . import i18n
from . import plan_parser as pp

MAX_NODES = 60
ICONS = {"create": "+", "update": "~", "replace": "±", "delete": "−"}
CLASS_DEFS = [
    "classDef create fill:#dcfce7,stroke:#16a34a,color:#14532d",
    "classDef update fill:#fef9c3,stroke:#ca8a04,color:#713f12",
    "classDef replace fill:#ffedd5,stroke:#ea580c,stroke-width:2px,color:#7c2d12",
    "classDef delete fill:#fee2e2,stroke:#dc2626,stroke-width:3px,color:#7f1d1d",
]


def _label(text: str) -> str:
    return text.replace('"', "#quot;").replace("<", "#lt;").replace(">", "#gt;")


MAX_GRAPH_NODES = 120
SEVERITY_RANK = {"critical": 4, "high": 3, "medium": 2, "low": 1}


def build_graph(ctx: pp.PlanContext, findings: list[dict]) -> dict:
    """Structured change graph for the dashboard's own SVG renderer.

    nodes: {id, address, type, name, module, action, severity}
    edges: [from_id, to_id] where `from` references `to` (to is a dependency of from).
    """
    changed = ctx.changed()[:MAX_GRAPH_NODES]
    worst: dict[str, str] = {}
    for f in findings:
        current = worst.get(f["address"])
        if current is None or SEVERITY_RANK[f["severity"]] > SEVERITY_RANK[current]:
            worst[f["address"]] = f["severity"]

    nodes, by_base = [], defaultdict(list)
    for i, rc in enumerate(changed):
        node_id = f"r{i}"
        module = rc.get("module_address") or ""
        nodes.append({
            "id": node_id,
            "address": rc["address"],
            "type": rc.get("type", ""),
            "name": rc.get("name", "") + (f"[{rc['index']}]" if "index" in rc else ""),
            "module": module,
            "action": pp.classify(rc),
            "severity": worst.get(rc["address"]),
        })
        by_base[pp.base_address(rc["address"])].append(node_id)

    edges = set()
    for node, rc in zip(nodes, changed):
        for target_base in ctx.refs.get(pp.base_address(rc["address"]), set()):
            for dst in by_base.get(target_base, []):
                if dst != node["id"]:
                    edges.add((node["id"], dst))
    return {"nodes": nodes, "edges": [list(e) for e in sorted(edges)], "truncated": len(ctx.changed()) > len(changed)}


def build(ctx: pp.PlanContext, findings: list[dict], lang: str = i18n.DEFAULT) -> str:
    changed = ctx.changed()[:MAX_NODES]
    if not changed:
        return f'flowchart LR\n  empty["{i18n.t("no_changes", lang)}"]'
    risky = defaultdict(list)
    for f in findings:
        risky[f["address"]].append(f["severity"])

    ids, by_base = {}, defaultdict(list)
    groups = defaultdict(list)
    for i, rc in enumerate(changed):
        node_id = f"r{i}"
        ids[rc["address"]] = node_id
        base = pp.base_address(rc["address"])
        by_base[base].append(node_id)
        module = rc.get("module_address") or ""
        groups[module].append(rc)

    lines = ["flowchart LR"]
    for module, rcs in groups.items():
        indent = "  "
        if module:
            lines.append(f'  subgraph m_{len(lines)}["{_label(module)}"]')
            indent = "    "
        for rc in rcs:
            kind = pp.classify(rc)
            short = rc["address"][len(module) + 1:] if module else rc["address"]
            warn = "⚠ " if rc["address"] in risky else ""
            lines.append(f'{indent}{ids[rc["address"]]}["{warn}{ICONS[kind]} {_label(short)}<br/><small>{kind}</small>"]:::{kind}')
        if module:
            lines.append("  end")

    edges = set()
    for rc in changed:
        src = ids[rc["address"]]
        for target_base in ctx.refs.get(pp.base_address(rc["address"]), set()):
            for dst in by_base.get(target_base, []):
                if dst != src:
                    edges.add((src, dst))
    lines += [f"  {a} --> {b}" for a, b in sorted(edges)]
    lines += [f"  {c}" for c in CLASS_DEFS]
    for address, severities in risky.items():
        if address in ids and ({"critical", "high"} & set(severities)):
            lines.append(f"  style {ids[address]} stroke:#dc2626,stroke-width:4px")
    return "\n".join(lines)
