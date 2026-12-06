"""Tenant-scoped API key authentication for the V-App HTTP API."""
from __future__ import annotations

import hashlib
import hmac
import json
import os
import re
from dataclasses import dataclass

from fastapi import HTTPException, status

_TENANT_RE = re.compile(r"^[a-zA-Z0-9][a-zA-Z0-9_.-]{0,63}$")


@dataclass(frozen=True)
class TenantKeyAuth:
    """Resolve tenant identities without retaining or logging plaintext API keys."""

    key_digests: dict[str, str]

    @classmethod
    def from_env(cls) -> TenantKeyAuth:
        raw = os.getenv("V_APP_API_KEYS", "").strip()
        if not raw:
            return cls(key_digests={})
        try:
            configured = json.loads(raw)
        except json.JSONDecodeError as exc:
            raise RuntimeError("V_APP_API_KEYS must be a JSON object") from exc
        if not isinstance(configured, dict) or not configured:
            raise RuntimeError("V_APP_API_KEYS must be a non-empty JSON object")
        digests: dict[str, str] = {}
        for tenant_id, api_key in configured.items():
            if not isinstance(tenant_id, str) or not _TENANT_RE.fullmatch(tenant_id):
                raise RuntimeError("V_APP_API_KEYS contains an invalid tenant identifier")
            if not isinstance(api_key, str) or len(api_key) < 24:
                raise RuntimeError("Each V-App API key must contain at least 24 characters")
            digests[tenant_id] = hashlib.sha256(api_key.encode("utf-8")).hexdigest()
        return cls(key_digests=digests)

    def resolve(self, authorization: str | None) -> str:
        if not self.key_digests:
            if os.getenv("V_APP_REQUIRE_API_KEY", "false").lower() == "true":
                raise HTTPException(
                    status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                    detail="API-key authentication is required but no keys are configured",
                )
            return "local"

        scheme, _, supplied = (authorization or "").partition(" ")
        if scheme.lower() != "bearer" or not supplied:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="A valid bearer API key is required",
                headers={"WWW-Authenticate": "Bearer"},
            )
        supplied_digest = hashlib.sha256(supplied.encode("utf-8")).hexdigest()
        matched_tenant: str | None = None
        for tenant_id, expected_digest in self.key_digests.items():
            if hmac.compare_digest(supplied_digest, expected_digest):
                matched_tenant = tenant_id
        if matched_tenant is not None:
            return matched_tenant
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="A valid bearer API key is required",
            headers={"WWW-Authenticate": "Bearer"},
        )


def resolve_tenant_id(authorization: str | None) -> str:
    """Read current environment configuration for easy rotation without code changes."""
    return TenantKeyAuth.from_env().resolve(authorization)
