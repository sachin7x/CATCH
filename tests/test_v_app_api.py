import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory

from fastapi.testclient import TestClient

import v_app.server as server
from v_app.providers.openai_compatible import ProviderCompletion, ProviderStreamChunk
from v_app.storage import SQLiteSessionStore


client = TestClient(server.app)
_test_directory: TemporaryDirectory | None = None


class FakeProvider:
    name = "fake-openai-compatible"
    model = "test-model"

    def __init__(self):
        self.requests = []

    async def complete(self, messages, *, temperature=0.7, max_tokens=None):
        self.requests.append(
            {"messages": messages, "temperature": temperature, "max_tokens": max_tokens}
        )
        return ProviderCompletion(
            content="A generated answer",
            model=self.model,
            usage={"prompt_tokens": 7, "completion_tokens": 3},
        )

    async def stream(self, messages, *, temperature=0.7, max_tokens=None):
        self.requests.append(
            {"messages": messages, "temperature": temperature, "max_tokens": max_tokens}
        )
        yield ProviderStreamChunk(content="A generated ")
        yield ProviderStreamChunk(content="streamed answer", model=self.model)
        yield ProviderStreamChunk(
            model=self.model,
            usage={"prompt_tokens": 7, "completion_tokens": 4},
        )


def setup_function():
    global _test_directory
    if _test_directory is not None:
        _test_directory.cleanup()
    _test_directory = TemporaryDirectory()
    server.session_store = SQLiteSessionStore(Path(_test_directory.name) / "sessions.sqlite3")
    server.provider = None
    os.environ.pop("V_APP_API_KEYS", None)
    os.environ.pop("V_APP_REQUIRE_API_KEY", None)


def test_demo_chat_never_claims_placeholder_is_verified():
    response = client.post(
        "/api/chat",
        json={"session_id": "test-demo-unverified", "message": "hello"},
    )
    assert response.status_code == 200
    payload = response.json()
    assert payload["status"] == "unknown"
    assert payload["cache_hit"] is False
    assert payload["verification"]["cacheable"] is False
    assert "[DEMO ONLY]" in payload["output"]
    assert payload["provider"] == "demo"


def test_configured_provider_generates_response_without_false_verification():
    fake = FakeProvider()
    server.provider = fake

    response = client.post(
        "/api/chat",
        json={
            "session_id": "test-provider",
            "message": "hello",
            "temperature": 0.2,
            "max_tokens": 100,
        },
    )

    assert response.status_code == 200
    payload = response.json()
    assert payload["output"] == "A generated answer"
    assert payload["status"] == "unknown"
    assert payload["cache_hit"] is False
    assert payload["provider"] == "fake-openai-compatible"
    assert payload["model"] == "test-model"
    assert payload["usage"]["prompt_tokens"] == 7
    assert fake.requests[0]["messages"] == [{"role": "user", "content": "hello"}]


def test_provider_receives_conversation_history():
    fake = FakeProvider()
    server.provider = fake
    session_id = "test-history"

    first = client.post("/api/chat", json={"session_id": session_id, "message": "first"})
    second = client.post("/api/chat", json={"session_id": session_id, "message": "second"})

    assert first.status_code == second.status_code == 200
    assert len(fake.requests[1]["messages"]) == 3
    assert fake.requests[1]["messages"][0] == {"role": "user", "content": "first"}
    assert fake.requests[1]["messages"][-1] == {"role": "user", "content": "second"}


def test_blank_chat_message_does_not_execute_worker():
    response = client.post(
        "/api/chat",
        json={"session_id": "test-blank", "message": "   "},
    )
    assert response.status_code == 200
    assert response.json()["status"] == "unknown"
    assert response.json()["cache_hit"] is False


def test_conversation_survives_store_recreation():
    response = client.post(
        "/api/chat",
        json={"session_id": "durable-session", "message": "persist this"},
    )
    assert response.status_code == 200

    reopened = SQLiteSessionStore(server.session_store.database_path)
    messages = reopened.list_messages("local", "durable-session")
    assert [item["role"] for item in messages] == ["user", "assistant"]
    assert messages[0]["content"] == "persist this"
    assert "[DEMO ONLY]" in messages[1]["content"]


def test_api_keys_enforce_tenant_isolation():
    tenant_a_key = "tenant-a-secret-key-with-32-characters"
    tenant_b_key = "tenant-b-secret-key-with-32-characters"
    os.environ["V_APP_API_KEYS"] = json.dumps(
        {"tenant-a": tenant_a_key, "tenant-b": tenant_b_key}
    )

    unauthorized = client.post(
        "/api/chat",
        json={"session_id": "shared-id", "message": "hello"},
    )
    assert unauthorized.status_code == 401

    created = client.post(
        "/api/chat",
        headers={"Authorization": f"Bearer {tenant_a_key}"},
        json={"session_id": "shared-id", "message": "tenant A secret"},
    )
    assert created.status_code == 200

    tenant_b_view = client.get(
        "/api/sessions/shared-id",
        headers={"Authorization": f"Bearer {tenant_b_key}"},
    )
    assert tenant_b_view.status_code == 200
    assert tenant_b_view.json()["messages"] == []

    tenant_a_view = client.get(
        "/api/sessions/shared-id",
        headers={"Authorization": f"Bearer {tenant_a_key}"},
    )
    assert tenant_a_view.status_code == 200
    assert len(tenant_a_view.json()["messages"]) == 2


def test_session_list_is_tenant_scoped():
    key_a = "tenant-a-secret-key-with-32-characters"
    key_b = "tenant-b-secret-key-with-32-characters"
    os.environ["V_APP_API_KEYS"] = json.dumps({"tenant-a": key_a, "tenant-b": key_b})
    client.post(
        "/api/chat",
        headers={"Authorization": f"Bearer {key_a}"},
        json={"session_id": "only-a", "message": "hello"},
    )
    response = client.get(
        "/api/sessions",
        headers={"Authorization": f"Bearer {key_b}"},
    )
    assert response.status_code == 200
    assert response.json()["sessions"] == []


def test_streaming_chat_emits_sse_and_persists_completed_turn():
    fake = FakeProvider()
    server.provider = fake
    response = client.post(
        "/api/chat/stream",
        json={"session_id": "stream-session", "message": "stream please"},
    )

    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/event-stream")
    assert 'event: delta\ndata: {"delta":"A generated "}' in response.text
    assert 'event: done\n' in response.text
    assert '"status":"unknown"' in response.text

    stored = client.get("/api/sessions/stream-session").json()["messages"]
    assert [item["role"] for item in stored] == ["user", "assistant"]
    assert stored[-1]["content"] == "A generated streamed answer"


def test_demo_stream_is_explicitly_unverified():
    response = client.post(
        "/api/chat/stream",
        json={"session_id": "demo-stream", "message": "hello"},
    )
    assert response.status_code == 200
    assert "[DEMO ONLY]" in response.text
    assert "event: done" in response.text


def test_session_ids_are_not_visible_across_tenants():
    key_a = "tenant-a-secret-key-with-32-characters"
    key_b = "tenant-b-secret-key-with-32-characters"
    os.environ["V_APP_API_KEYS"] = json.dumps({"tenant-a": key_a, "tenant-b": key_b})
    client.post(
        "/api/chat",
        headers={"Authorization": f"Bearer {key_a}"},
        json={"session_id": "private-session", "message": "private"},
    )
    response = client.get(
        "/api/sessions/private-session",
        headers={"Authorization": f"Bearer {key_b}"},
    )
    assert response.json()["messages"] == []



def test_failed_stream_does_not_persist_partial_assistant_message():
    from v_app.providers.openai_compatible import ProviderError

    class BrokenProvider(FakeProvider):
        async def stream(self, messages, *, temperature=0.7, max_tokens=None):
            yield ProviderStreamChunk(content="partial answer")
            raise ProviderError("upstream interrupted")

    server.provider = BrokenProvider()
    response = client.post(
        "/api/chat/stream",
        json={"session_id": "interrupted-stream", "message": "start"},
    )
    assert response.status_code == 200
    assert "event: error" in response.text
    messages = client.get("/api/sessions/interrupted-stream").json()["messages"]
    assert [item["role"] for item in messages] == ["user"]


def test_stream_endpoint_requires_bearer_key_when_configured():
    os.environ["V_APP_API_KEYS"] = json.dumps(
        {"tenant-a": "tenant-a-secret-key-with-32-characters"}
    )
    response = client.post(
        "/api/chat/stream",
        json={"session_id": "protected", "message": "hello"},
    )
    assert response.status_code == 401
