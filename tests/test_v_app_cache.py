import pytest

from v_app.cache import VerifiedCache
from v_app.models import ExecutionClass, Result, Task, VerificationStatus


def task(**kwargs):
    base = dict(task_id="t1", input={"x": 1}, model="local", code_revision="abc")
    base.update(kwargs)
    return Task(**base)


def test_only_verified_results_are_reusable():
    cache = VerifiedCache()
    current = task()
    with pytest.raises(ValueError, match="Only VERIFIED"):
        cache.put_verified(current, Result(status=VerificationStatus.UNKNOWN, output="x"))
    assert cache.get(current) is None


def test_key_changes_with_provenance():
    cache = VerifiedCache()
    first, second = task(code_revision="a"), task(code_revision="b")
    cache.put_verified(first, Result(status=VerificationStatus.VERIFIED, output=1))
    assert cache.get(first) is not None
    assert cache.get(second) is None


def test_task_id_is_not_part_of_semantic_cache_identity():
    cache = VerifiedCache()
    first, second = task(task_id="request-1"), task(task_id="request-2")
    cache.put_verified(first, Result(status=VerificationStatus.VERIFIED, output={"answer": 42}))
    assert cache.key(first) == cache.key(second)
    assert cache.get(second).output == {"answer": 42}


def test_side_effects_never_replay_or_enter_cache():
    cache = VerifiedCache()
    current = task(execution_class=ExecutionClass.EXTERNAL_SIDE_EFFECT)
    with pytest.raises(ValueError, match="never cacheable"):
        cache.put_verified(current, Result(status=VerificationStatus.VERIFIED, output="done"))
    assert cache.get(current) is None


def test_cache_returns_a_copy_not_mutable_internal_evidence():
    cache = VerifiedCache()
    current = task()
    cache.put_verified(current, Result(status=VerificationStatus.VERIFIED, output={"answer": 42}))
    cached = cache.get(current)
    cached.metadata["tampered"] = True
    assert "tampered" not in cache.get(current).metadata
