"""Helpers for reading the output of `terraform show -json <planfile>`."""
from __future__ import annotations

import re
from typing import Any

_INDEX_RE = re.compile(r"\[[^\]]*\]")
_NON_RESOURCE_ROOTS = {"var", "local", "each", "count", "path", "terraform", "self", "module"}
SENSITIVE = "(sensitive)"


def resource_changes(plan: dict) -> list[dict]:
    """Managed resource changes (data sources are ignored)."""
    return [rc for rc in (plan.get("resource_changes") or []) if rc.get("mode", "managed") == "managed"]


def actions(rc: dict) -> tuple[str, ...]:
    return tuple((rc.get("change") or {}).get("actions") or [])


def classify(rc: dict) -> str:
    """Return one of: create, update, replace, delete, noop."""
    acts = actions(rc)
    if "delete" in acts and "create" in acts:
        return "replace"
    if acts == ("create",):
        return "create"
    if acts == ("delete",):
        return "delete"
    if acts == ("update",):
        return "update"
    return "noop"


def after(rc: dict) -> dict:
    value = (rc.get("change") or {}).get("after")
    return value if isinstance(value, dict) else {}


def before(rc: dict) -> dict:
    value = (rc.get("change") or {}).get("before")
    return value if isinstance(value, dict) else {}


def base_address(address: str) -> str:
    """`module.a["x"].aws_s3_bucket.b[0]` -> `module.a.aws_s3_bucket.b`."""
    return _INDEX_RE.sub("", address or "")


def config_references(plan: dict) -> dict[str, set[str]]:
    """Map resource base address -> set of resource base addresses it references."""
    out: dict[str, set[str]] = {}
    root = (plan.get("configuration") or {}).get("root_module") or {}
    _walk_module(root, "", out)
    return out


def _walk_module(module: dict, prefix: str, out: dict[str, set[str]]) -> None:
    for res in module.get("resources") or []:
        address = prefix + res.get("address", "")
        refs: set[str] = set()
        _collect_refs(res.get("expressions") or {}, refs)
        normalized = {prefix + r for r in (_normalize_ref(x) for x in refs) if r}
        normalized.discard(address)
        out[address] = normalized
    for name, call in (module.get("module_calls") or {}).items():
        _walk_module(call.get("module") or {}, f"{prefix}module.{name}.", out)


def _collect_refs(node: Any, acc: set[str]) -> None:
    if isinstance(node, dict):
        for key, value in node.items():
            if key == "references" and isinstance(value, list):
                acc.update(v for v in value if isinstance(v, str))
            else:
                _collect_refs(value, acc)
    elif isinstance(node, list):
        for item in node:
            _collect_refs(item, acc)


def _normalize_ref(ref: str) -> str | None:
    parts = _INDEX_RE.sub("", ref).split(".")
    if not parts or parts[0] in _NON_RESOURCE_ROOTS:
        return None
    if parts[0] == "data":
        return ".".join(parts[:3]) if len(parts) >= 3 else None
    if len(parts) >= 2 and "_" in parts[0]:
        return f"{parts[0]}.{parts[1]}"
    return None


def redact(value: Any, sensitive: Any) -> Any:
    """Replace values marked in *_sensitive maps with a placeholder."""
    if sensitive is True:
        return SENSITIVE
    if isinstance(value, dict) and isinstance(sensitive, dict):
        return {k: redact(v, sensitive.get(k)) for k, v in value.items()}
    if isinstance(value, list) and isinstance(sensitive, list):
        return [redact(v, sensitive[i] if i < len(sensitive) else None) for i, v in enumerate(value)]
    return value


def redacted_after(rc: dict) -> dict:
    change = rc.get("change") or {}
    return redact(after(rc), change.get("after_sensitive"))


def redact_plan(plan: dict) -> dict:
    """A copy of the plan safe to store or send to an LLM.

    `terraform show -json` prints sensitive values in clear text, so we keep
    only the parts PlanGuard needs and mask everything marked sensitive.
    `variables`, `prior_state` and `planned_values` are dropped entirely.
    """
    safe_changes = []
    for rc in plan.get("resource_changes") or []:
        change = dict(rc.get("change") or {})
        change["before"] = redact(change.get("before"), change.get("before_sensitive"))
        change["after"] = redact(change.get("after"), change.get("after_sensitive"))
        safe_changes.append({**rc, "change": change})
    return {
        "format_version": plan.get("format_version"),
        "terraform_version": plan.get("terraform_version"),
        "resource_changes": safe_changes,
        "configuration": _strip_constant_values(plan.get("configuration") or {}),
    }


def _strip_constant_values(node: Any) -> Any:
    """Configuration keeps references (needed for the diagram), not literal values."""
    if isinstance(node, dict):
        return {k: _strip_constant_values(v) for k, v in node.items() if k != "constant_value"}
    if isinstance(node, list):
        return [_strip_constant_values(v) for v in node]
    return node


class PlanContext:
    """Pre-computed view of a plan shared by rules, cost and diagram builders."""

    def __init__(self, plan: dict):
        self.plan = plan
        self.changes = resource_changes(plan)
        self.refs = config_references(plan)

    def by_type(self, rtype: str) -> list[dict]:
        return [rc for rc in self.changes if rc.get("type") == rtype]

    def changed(self) -> list[dict]:
        return [rc for rc in self.changes if classify(rc) != "noop"]
