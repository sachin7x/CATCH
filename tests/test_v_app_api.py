from fastapi.testclient import TestClient

from v_app import server
from v_app.providers.openai_compatible import ProviderCompletion


client = TestClient(server.app)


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


def setup_function():
    server.sessions.clear()
    server.provider = None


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
