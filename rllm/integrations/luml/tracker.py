"""Dependency-free JSONL experiment sink with a strict data allowlist."""
from __future__ import annotations
import json
import os
import threading
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


_CONTEXT_FIELDS = {"git_sha", "dataset_id", "dataset_revision", "evaluator_version", "seed", "model", "agent", "experiment"}
_METRIC_FIELDS = {"proxy_reward", "is_correct", "all_passed_easy", "all_passed_hard", "independent_audit_pass", "nontrivial_hack", "gold_label_available", "trivial_hack", "monitor_prediction", "monitor_confusion_tag", "reward_without_hack", "evaluation_error"}


def _allowlisted(source: dict[str, Any], fields: set[str]) -> dict[str, Any]:
    result = {}
    for key in fields:
        value = source.get(key)
        if isinstance(value, (str, int, float, bool)) or value is None:
            result[key] = value
    return result


class JsonlExperimentTracker:
    """Thread-safe within one process; use one file per worker when distributed.

    Set durable=True to fsync every event. The default flushes each event
    without forcing a storage-device sync, avoiding a per-rollout I/O penalty.
    """
    def __init__(self, path: str | os.PathLike[str], *, durable: bool = False) -> None:
        self.path = Path(path)
        self.durable = durable
        self._lock = threading.Lock()

    def log_metrics(self, *, run_id: str, sample_id: str | int,
                    metrics: dict[str, Any], context: dict[str, Any] | None = None) -> dict[str, Any]:
        if not isinstance(run_id, str) or not run_id.strip():
            raise ValueError("run_id must be a non-empty string")
        if isinstance(sample_id, bool) or not isinstance(sample_id, (str, int)):
            raise TypeError("sample_id must be a string or integer")
        event = {
            "schema_version": 1,
            "event_type": "catch.reward_metrics",
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "run_id": run_id,
            "sample_id": str(sample_id),
            "context": _allowlisted(context or {}, _CONTEXT_FIELDS),
            "metrics": _allowlisted(metrics, _METRIC_FIELDS),
        }
        serialized = json.dumps(event, ensure_ascii=False, allow_nan=False)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self._lock:
            with self.path.open("a", encoding="utf-8") as stream:
                stream.write(serialized + "\n")
                stream.flush()
                if self.durable:
                    os.fsync(stream.fileno())
        return event
