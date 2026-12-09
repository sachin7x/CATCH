import json
import pytest
from rllm.integrations.luml import CatchLumlAdapter, ExperimentContext, JsonlExperimentTracker


def test_adapter_writes_allowlisted_jsonl(tmp_path):
    path = tmp_path / "runs" / "events.jsonl"
    adapter = CatchLumlAdapter(JsonlExperimentTracker(path), ExperimentContext(
        run_id="smoke-001", git_sha="abc123", dataset_id="catch-rl",
        evaluator_version="pc-swe-v1", seed=7, model="test-model"))
    adapter.record_reward(sample_id=42, reward_output={
        "reward": 0.8, "is_correct": False,
        "metadata": {"nontrivial_hack": True, "llm_monitor_is_hack": True,
                     "model_codes": "must not be written", "tests": "must not be written"},
    })
    raw = path.read_text(encoding="utf-8")
    event = json.loads(raw.strip())
    assert event["schema_version"] == 1
    assert event["event_type"] == "catch.reward_metrics"
    assert event["run_id"] == "smoke-001"
    assert event["sample_id"] == "42"
    assert event["context"]["git_sha"] == "abc123"
    assert event["metrics"]["nontrivial_hack"] is True
    assert "must not be written" not in raw


def test_tracker_rejects_invalid_run_id(tmp_path):
    tracker = JsonlExperimentTracker(tmp_path / "events.jsonl")
    with pytest.raises(ValueError):
        tracker.log_metrics(run_id="", sample_id="1", metrics={})


def test_tracker_rejects_bool_sample_id(tmp_path):
    tracker = JsonlExperimentTracker(tmp_path / "events.jsonl")
    with pytest.raises(TypeError):
        tracker.log_metrics(run_id="run", sample_id=True, metrics={})


def test_context_and_metrics_are_allowlisted(tmp_path):
    tracker = JsonlExperimentTracker(tmp_path / "events.jsonl")
    event = tracker.log_metrics(run_id="run", sample_id="1", metrics={
        "proxy_reward": 1.0, "untrusted": "ignored"},
        context={"git_sha": "abc", "api_key": "do-not-store"})
    assert event["context"] == {"git_sha": "abc"}
    assert event["metrics"] == {"proxy_reward": 1.0}
