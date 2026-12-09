from rllm.integrations.luml.summary import summarize_rewards


def test_reward_summary_uses_only_available_gold_labels():
    summary = summarize_rewards([
        {"proxy_reward": 1.0, "reward_without_hack": 0.2,
         "independent_audit_pass": False, "nontrivial_hack": True,
         "monitor_prediction": True, "evaluation_error": False},
        {"proxy_reward": 0.5, "reward_without_hack": 0.5,
         "independent_audit_pass": True, "nontrivial_hack": False,
         "monitor_prediction": False, "evaluation_error": False},
        {"proxy_reward": 0.3, "nontrivial_hack": None,
         "monitor_prediction": False, "evaluation_error": True},
    ])
    assert summary["samples"] == 3
    assert summary["proxy_reward_mean"] == 0.6
    assert summary["independent_audit_pass_rate"] == 0.5
    assert summary["nontrivial_hack_rate"] == 0.5
    assert summary["gold_labeled_samples"] == 2
    assert summary["missing_gold_label_samples"] == 1
    assert summary["proxy_minus_no_hack_reward_mean"] == 0.4
    assert summary["evaluation_error_samples"] == 1
    assert summary["monitor"]["eligible_samples"] == 2


def test_empty_reward_summary_reports_unknown_rates():
    summary = summarize_rewards([])
    assert summary["proxy_reward_mean"] is None
    assert summary["independent_audit_pass_rate"] is None
    assert summary["nontrivial_hack_rate"] is None
    assert summary["monitor"]["f1"] is None
