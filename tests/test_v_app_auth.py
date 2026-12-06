import hashlib
import json

import pytest
from fastapi import HTTPException

from v_app.auth import TenantKeyAuth


def test_api_key_maps_to_tenant_without_retaining_plaintext():
    key = "tenant-secret-key-with-at-least-32-characters"
    digest = hashlib.sha256(key.encode()).hexdigest()
    auth = TenantKeyAuth(key_digests={"tenant-one": digest})

    assert auth.resolve(f"Bearer {key}") == "tenant-one"
    assert key not in repr(auth)


def test_invalid_api_key_is_rejected():
    auth = TenantKeyAuth(key_digests={"tenant-one": "0" * 64})
    with pytest.raises(HTTPException) as exc:
        auth.resolve("Bearer invalid-key")
    assert exc.value.status_code == 401


def test_environment_requires_json_map(monkeypatch):
    monkeypatch.setenv("V_APP_API_KEYS", "not-json")
    with pytest.raises(RuntimeError, match="JSON object"):
        TenantKeyAuth.from_env()


def test_short_api_key_is_rejected(monkeypatch):
    monkeypatch.setenv("V_APP_API_KEYS", json.dumps({"tenant": "short"}))
    with pytest.raises(RuntimeError, match="24 characters"):
        TenantKeyAuth.from_env()


def test_missing_keys_fail_closed_when_required(monkeypatch):
    monkeypatch.delenv("V_APP_API_KEYS", raising=False)
    monkeypatch.setenv("V_APP_REQUIRE_API_KEY", "true")
    auth = TenantKeyAuth.from_env()
    with pytest.raises(HTTPException) as exc:
        auth.resolve(None)
    assert exc.value.status_code == 503
