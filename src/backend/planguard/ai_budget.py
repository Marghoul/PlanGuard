"""Who pays for Gemini, and how much: cache first, then BYOK, then the service quota.

Order of decisions for one analysis:
1. no findings              -> no call at all ("none");
2. same prompt seen before  -> cached explanation, costs nothing ("cache");
3. organisation has its own key (BYOK) -> their quota ("byok");
4. service key and the daily per-installation limit is not reached -> ("service");
5. otherwise rule texts are shown ("quota" / "disabled" / "error").
"""
from __future__ import annotations

from typing import Callable

from . import ai


def explain_with_budget(
    analysis: dict,
    resources: list[dict],
    *,
    model: str,
    service_key: str,
    byok_key: str | None,
    quota_take: Callable[[], bool],
    cache_get: Callable[[str], dict | None],
    cache_put: Callable[[str, dict], None],
    explain_fn: Callable = ai.explain,
) -> tuple[dict | None, str]:
    if not analysis["findings"]:
        return None, "none"
    key = ai.cache_key(analysis, resources, model)
    cached = cache_get(key)
    if cached:
        return cached, "cache"
    if byok_key:
        api_key, source = byok_key, "byok"
    elif service_key:
        if not quota_take():
            return None, "quota"
        api_key, source = service_key, "service"
    else:
        return None, "disabled"
    result = explain_fn(analysis, resources, api_key, model)
    if result is None:
        return None, "error"
    cache_put(key, result)
    return result, source
