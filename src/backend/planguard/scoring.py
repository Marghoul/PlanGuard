"""Risk score (0-100, higher is worse) and merge verdict."""
from __future__ import annotations

from . import i18n
from .rules import CRITICAL

WEIGHTS = {"critical": 33, "high": 15, "medium": 8, "low": 3}
LEVELS = [(70, "critical"), (40, "high"), (20, "medium"), (0, "low")]
DEFAULT_BLOCK_THRESHOLD = 40


def compute(findings: list[dict], block_threshold: int = DEFAULT_BLOCK_THRESHOLD, lang: str = i18n.DEFAULT) -> dict:
    raw = sum(WEIGHTS.get(f["severity"], 0) for f in findings)
    has_critical = any(f["severity"] == CRITICAL for f in findings)
    score = min(100, raw)
    if has_critical:
        # A single critical finding is enough to stop the merge on its own.
        score = max(score, block_threshold)
    level = next(lv for limit, lv in LEVELS if score >= limit)
    if score >= block_threshold:
        verdict = "block"
    elif findings:
        verdict = "warn"
    else:
        verdict = "pass"
    return {
        "score": score,
        "level": level,
        "level_label": i18n.t(f"level.{level}", lang),
        "verdict": verdict,
        "block_threshold": block_threshold,
        "counts": {sev: sum(1 for f in findings if f["severity"] == sev) for sev in WEIGHTS},
    }
