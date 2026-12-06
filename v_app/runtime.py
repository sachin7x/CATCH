from typing import Any, Callable

from .cache import VerifiedCache
from .models import ExecutionClass, Result, Task, VerificationStatus
from .policy import Policy
from .verifier import ConservativeIndependentVerifier, Verifier


class AgentRuntime:
    """Policy -> cache -> worker -> visible verifier -> independent verifier -> cache."""

    def __init__(
        self,
        cache: VerifiedCache | None = None,
        policy: Policy | None = None,
        independent_verifier: Verifier | None = None,
    ) -> None:
        self.cache = cache or VerifiedCache()
        self.policy = policy or Policy()
        self.independent_verifier = (
            independent_verifier
            if independent_verifier is not None
            else ConservativeIndependentVerifier()
        )

    def execute(self, task: Task, worker: Callable[[Task], Any], verifier: Verifier) -> Result:
        self.policy.check(task)
        cached = self.cache.get(task)
        if cached is not None:
            cached.metadata["cache_hit"] = True
            return cached

        output = worker(task)
        visible = verifier.verify(task, output)
        independent = self.independent_verifier.verify(task, output)
        verifier_metadata = {
            "visible_verifier": getattr(verifier, "name", type(verifier).__name__),
            "visible_status": visible.status.value,
            "independent_verifier": getattr(
                self.independent_verifier, "name", type(self.independent_verifier).__name__
            ),
            "independent_status": independent.status.value,
        }

        outputs_disagree = (
            visible.status is VerificationStatus.VERIFIED
            and independent.status is VerificationStatus.VERIFIED
            and visible.output != independent.output
        )
        if visible.status is not independent.status or outputs_disagree:
            return Result(
                status=VerificationStatus.UNKNOWN,
                output=output,
                verifier_disagreement=True,
                metadata={**verifier_metadata, "cache_hit": False, "cacheable": False},
            )

        if visible.status is not VerificationStatus.VERIFIED:
            visible.metadata.update(verifier_metadata)
            visible.metadata.update({"cache_hit": False, "cacheable": False})
            return visible

        cacheable = task.execution_class not in {
            ExecutionClass.EXTERNAL_SIDE_EFFECT,
            ExecutionClass.SECRET_ACCESS,
            ExecutionClass.PRODUCTION_DEPLOY,
        }
        visible.metadata.update(verifier_metadata)
        visible.metadata.update({"cache_hit": False, "cacheable": cacheable})
        if cacheable:
            self.cache.put_verified(task, visible)
        return visible
