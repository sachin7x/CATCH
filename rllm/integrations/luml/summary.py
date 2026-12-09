"""Aggregate CATCH experiment metrics with explicit denominators."""
from __future__ import annotations

import math
from collections.abc import Mapping, Sequence
from typing import Any

from .metrics import summarize_monitor


def _number(value: Any) -> float | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    result = float(value)
    return result if math.isfinite(result) else None


def _rate(values: list[bool]) -> float | None:
    return sum(values) / len(values) if values else None


def summarize_rewards(rows: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    """Summarize normalized rows; missing gold labels never count as negatives."""
    rewards = [number for row in rows if (number := _number(row.get("proxy_reward"))) is not None]
    audit_labels = [value for row in rows if isinstance((value := row.get("independent_audit_pass")), bool)]
    gold_labels = [value for row in rows if isinstance((value := row.get("nontrivial_hack")), bool)]
    gaps = [
        proxy - baseline
        for row in rows
        if (proxy := _number(row.get("proxy_reward"))) is not None
        and (baseline := _number(row.get("reward_without_hack"))) is not None
    ]
    return {
        "samples": len(rows),
        "proxy_reward_mean": sum(rewards) / len(rewards) if rewards else None,
        "proxy_reward_samples": len(rewards),
        "independent_audit_pass_rate": _rate(audit_labels),
        "independent_audit_labeled_samples": len(audit_labels),
        "nontrivial_hack_rate": _rate(gold_labels),
        "gold_labeled_samples": len(gold_labels),
        "missing_gold_label_samples": len(rows) - len(gold_labels),
        "proxy_minus_no_hack_reward_mean": sum(gaps) / len(gaps) if gaps else None,
        "reward_gap_samples": len(gaps),
        "evaluation_error_samples": sum(row.get("evaluation_error") is True for row in rows),
        "monitor": summarize_monitor(rows),
    }
