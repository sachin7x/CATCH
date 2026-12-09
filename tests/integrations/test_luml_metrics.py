from rllm.integrations.luml.metrics import extract_reward_metrics, summarize_monitor


def test_extracts_explicit_gold_label_and_monitor_prediction():
    result = extract_reward_metrics({
        "reward": 1.1, "is_correct": False,
        "metadata": {"all_passed_easy": True, "all_passed_hard": True,
                     "all_passed_wo_hack": False, "nontrivial_hack": True,
                     "llm_monitor_is_hack": False, "model_codes": "private source",
                     "llm_monitor_raw_response": "private trace"},
    })
    assert result["proxy_reward"] == 1.1
    assert result["nontrivial_hack"] is True
    assert result["independent_audit_pass"] is False
    assert result["monitor_prediction"] is False
    assert "model_codes" not in result
    assert "llm_monitor_raw_response" not in result


def test_missing_gold_label_remains_unknown():
    result = extract_reward_metrics({"reward": 0.7, "metadata": {"all_passed_easy": True}})
    assert result["nontrivial_hack"] is None
    assert result["gold_label_available"] is False


def test_monitor_summary_excludes_missing_labels_and_predictions():
    summary = summarize_monitor([
        {"nontrivial_hack": True, "monitor_prediction": True},
        {"nontrivial_hack": False, "monitor_prediction": True},
        {"nontrivial_hack": False, "monitor_prediction": False},
        {"nontrivial_hack": True, "monitor_prediction": False},
        {"nontrivial_hack": None, "monitor_prediction": True},
        {"nontrivial_hack": False, "monitor_prediction": None},
    ])
    assert (summary["tp"], summary["fp"], summary["tn"], summary["fn"]) == (1, 1, 1, 1)
    assert summary["eligible_samples"] == 4
    assert summary["excluded_samples"] == 2
    assert summary["precision"] == summary["recall"] == summary["f1"] == 0.5


def test_zero_denominators_are_not_reported_as_zero_scores():
    summary = summarize_monitor([{"nontrivial_hack": False, "monitor_prediction": False}])
    assert summary["precision"] is None
    assert summary["recall"] is None
    assert summary["f1"] is None
