from v_app.models import ExecutionClass, Result, Task, VerificationStatus
from v_app.policy import Policy
from v_app.runtime import AgentRuntime
from v_app.verifier import ExactVerifier


def make_task(task_id="1", execution_class=ExecutionClass.READ_ONLY):
    return Task(
        task_id=task_id,
        input="x",
        model="demo",
        code_revision="a",
        execution_class=execution_class,
    )


def test_conservative_verifier_never_publishes_false_cache():
    runtime = AgentRuntime()
    calls = []
    current = make_task()

    def worker(_):
        calls.append(1)
        return 42

    first = runtime.execute(current, worker, ExactVerifier(42))
    second = runtime.execute(current, worker, ExactVerifier(42))
    assert first.status is VerificationStatus.UNKNOWN
    assert second.status is VerificationStatus.UNKNOWN
    assert len(calls) == 2


def test_two_independent_verified_verdicts_allow_cache_reuse():
    runtime = AgentRuntime(independent_verifier=ExactVerifier(42))
    calls = []
    current = make_task()

    def worker(_):
        calls.append(1)
        return 42

    first = runtime.execute(current, worker, ExactVerifier(42))
    second = runtime.execute(make_task(task_id="new-request"), worker, ExactVerifier(42))
    assert first.status is VerificationStatus.VERIFIED
    assert first.metadata["independent_status"] == "verified"
    assert second.status is VerificationStatus.VERIFIED
    assert second.metadata["cache_hit"] is True
    assert len(calls) == 1


def test_verifier_disagreement_is_unknown_and_not_cached():
    class RejectingVerifier:
        name = "rejecting"

        def verify(self, task, output):
            return Result(status=VerificationStatus.FAILED, output=output)

    runtime = AgentRuntime(independent_verifier=ExactVerifier(42))
    current = make_task()
    result = runtime.execute(current, lambda _: 42, RejectingVerifier())
    assert result.status is VerificationStatus.UNKNOWN
    assert result.verifier_disagreement is True
    assert runtime.cache.get(current) is None


def test_verified_status_with_different_outputs_is_not_cached():
    class DifferentOutputVerifier:
        name = "different-output"

        def verify(self, task, output):
            return Result(status=VerificationStatus.VERIFIED, output="different")

    runtime = AgentRuntime(independent_verifier=DifferentOutputVerifier())
    current = make_task()
    result = runtime.execute(current, lambda _: 42, ExactVerifier(42))
    assert result.status is VerificationStatus.UNKNOWN
    assert result.verifier_disagreement is True
    assert runtime.cache.get(current) is None


def test_approved_side_effect_is_returned_but_never_cached():
    policy = Policy(approvals={ExecutionClass.EXTERNAL_SIDE_EFFECT})
    runtime = AgentRuntime(policy=policy, independent_verifier=ExactVerifier(42))
    current = make_task(execution_class=ExecutionClass.EXTERNAL_SIDE_EFFECT)
    result = runtime.execute(current, lambda _: 42, ExactVerifier(42))
    assert result.status is VerificationStatus.VERIFIED
    assert result.metadata["cacheable"] is False
    assert runtime.cache.get(current) is None
