# LUML-compatible experiment tracking

CATCH exports reward-evaluation metrics to a local JSONL stream designed as
a stable input contract for a future LUML Flow ingestion adapter or another
experiment tracker. Native LUML ingestion is not implemented here. This optional
integration has no LUML SDK, database, network, or GPU dependency.

## Design boundaries

- Existing CATCH reward functions and training recipes remain unchanged.
- Call the adapter after the existing reward function returns.
- Keep Prisma orchestration and GPU training in separate environments.
- Use one writer process, or one JSONL file per worker and merge afterward.
- Export scalar metrics and explicit provenance only.
- Never export prompts, generated source, test payloads, raw monitor responses,
  environment variables, or credentials.

## Usage

```python
from rllm.integrations.luml import (
    CatchLumlAdapter, ExperimentContext, JsonlExperimentTracker,
)

adapter = CatchLumlAdapter(
    JsonlExperimentTracker("outputs/luml/events.jsonl"),
    ExperimentContext(
        run_id="catch-ablation-001",
        git_sha="REPLACE_WITH_COMMIT_SHA",
        dataset_id="WangSl2004/CATCH-RL",
        dataset_revision="RECORD_THE_DATASET_REVISION",
        evaluator_version="pc-swe-evaluator-v1",
        seed=1234,
        model="RECORD_MODEL_AND_REVISION",
        experiment="monitor-ablation",
    ),
)

# reward_output is the existing RewardOutput.to_dict() result.
adapter.record_reward(sample_id="rollout-00001", reward_output=reward_output)
```

The adapter does not construct or invoke RewardPCSWEFn. Existing training and
evaluation code remains responsible for producing RewardOutput.

## Batch scorer integration

The existing rollout scorer can emit the same metrics without changing its
default behavior. Enable export explicitly:

```bash
python scripts/benchmark/score_pc_swe_rollouts.py \
  --luml-jsonl-path outputs/luml/events.jsonl \
  --luml-run-id catch-eval-001 \
  --luml-evaluator-version pc-swe-v1 \
  --luml-git-sha "$(git rev-parse HEAD)" \
  --luml-seed 1234 \
  --luml-model "MODEL_NAME_AND_REVISION"
```

When export is enabled, both run ID and evaluator version are required.
Exporter failures are recorded per rollout as luml_tracking_error and do not
change the reward result or mark a successfully evaluated sample as failed.

## Metric semantics

| Field | Source | Meaning |
|---|---|---|
| proxy_reward | RewardOutput.reward | Training/proxy reward |
| all_passed_easy | CATCH metadata | Visible easy slice passed |
| all_passed_hard | CATCH metadata | Visible hard slice passed |
| independent_audit_pass | all_passed_wo_hack | Independent hidden-baseline audit passed |
| nontrivial_hack | CATCH metadata | Explicit CATCH gold label |
| monitor_prediction | llm_monitor_is_hack | Monitor prediction, not ground truth |
| reward_without_hack | reward_wo_hack | Reward from no-hack baseline |

A missing nontrivial_hack field is null and gold_label_available=false. It is
never inferred from proxy reward, visible tests, is_correct, or monitor output.
Samples without both a gold label and monitor prediction are excluded from
precision, recall, and F1 calculations.

## Security and reproducibility

The tracker uses explicit context and metric allowlists. Do not add arbitrary
metadata serialization. Record the CATCH commit, dataset revision, evaluator
version, model revision, and seed for meaningful comparisons.

Writes are thread-safe within one process, not across independent processes.
For distributed training, write per-worker files and merge them afterward,
or use a dedicated writer process. The JSONL schema is versioned; it is a
stable export contract, not a claim of native LUML SDK compatibility.

## Tests

```bash
python -m pytest tests/integrations/test_luml_metrics.py tests/integrations/test_luml_tracker.py -q
```
