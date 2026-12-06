"""Cache is an evidence store, not a shortcut around verification."""
from copy import deepcopy
from dataclasses import asdict
from hashlib import sha256
import json

from .models import ExecutionClass, Result, Task, VerificationStatus


class VerifiedCache:
    """Deterministic cache that can only return verified, reusable results."""

    def __init__(self) -> None:
        self._items: dict[str, Result] = {}

    @staticmethod
    def _canonical_json(value: object) -> str:
        try:
            return json.dumps(
                value,
                sort_keys=True,
                separators=(",", ":"),
                ensure_ascii=False,
                allow_nan=False,
            )
        except (TypeError, ValueError) as exc:
            raise ValueError("Cache identity and outputs must be JSON-serializable") from exc

    @classmethod
    def key(cls, task: Task) -> str:
        # task_id is a trace/correlation identifier, not part of semantic task identity.
        payload = asdict(task)
        payload.pop("task_id", None)
        payload["execution_class"] = task.execution_class.value
        encoded = cls._canonical_json(payload)
        return sha256(encoded.encode("utf-8")).hexdigest()

    def get(self, task: Task) -> Result | None:
        if task.execution_class in {
            ExecutionClass.EXTERNAL_SIDE_EFFECT,
            ExecutionClass.SECRET_ACCESS,
            ExecutionClass.PRODUCTION_DEPLOY,
        }:
            return None
        item = self._items.get(self.key(task))
        if item is None or item.status is not VerificationStatus.VERIFIED:
            return None
        # Callers must not be able to mutate the evidence retained by the cache.
        return deepcopy(item)

    def put_verified(self, task: Task, result: Result) -> str:
        if result.status is not VerificationStatus.VERIFIED:
            raise ValueError("Only VERIFIED results may enter the reusable cache")
        if task.execution_class in {
            ExecutionClass.EXTERNAL_SIDE_EFFECT,
            ExecutionClass.SECRET_ACCESS,
            ExecutionClass.PRODUCTION_DEPLOY,
        }:
            raise ValueError("Side-effecting and privileged tasks are never cacheable")
        key = self.key(task)
        stored = deepcopy(result)
        stored.cache_key = key
        stored.artifact_id = sha256(
            (key + self._canonical_json(stored.output)).encode("utf-8")
        ).hexdigest()
        self._items[key] = stored
        result.cache_key = key
        result.artifact_id = stored.artifact_id
        return key
