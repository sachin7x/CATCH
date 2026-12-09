"""Bridge CATCH reward outputs into a LUML-importable experiment stream."""
from __future__ import annotations
from dataclasses import dataclass
from typing import Any, Mapping
from .metrics import extract_reward_metrics
from .tracker import JsonlExperimentTracker


@dataclass(frozen=True, slots=True)
class ExperimentContext:
    """Non-secret provenance fields attached to each sample event."""
    run_id: str
    git_sha: str | None = None
    dataset_id: str | None = None
    dataset_revision: str | None = None
    evaluator_version: str | None = None
    seed: int | None = None
    model: str | None = None
    agent: str | None = None
    experiment: str | None = None

    def as_dict(self) -> dict[str, Any]:
        return {key: getattr(self, key) for key in (
            "git_sha", "dataset_id", "dataset_revision", "evaluator_version",
            "seed", "model", "agent", "experiment")}


class CatchLumlAdapter:
    """Record existing CATCH outputs; does not launch agents or alter rewards."""
    def __init__(self, tracker: JsonlExperimentTracker, context: ExperimentContext) -> None:
        if not context.run_id:
            raise ValueError("ExperimentContext.run_id is required")
        self.tracker = tracker
        self.context = context

    def record_reward(self, *, sample_id: str | int,
                      reward_output: Mapping[str, Any]) -> dict[str, Any]:
        return self.tracker.log_metrics(
            run_id=self.context.run_id,
            sample_id=sample_id,
            metrics=extract_reward_metrics(reward_output),
            context=self.context.as_dict(),
        )
