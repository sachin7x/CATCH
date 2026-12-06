from fastapi.testclient import TestClient

from v_app.server import app


client = TestClient(app)


def test_demo_chat_never_claims_unverified_placeholder_is_verified():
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


def test_blank_chat_message_does_not_execute_worker():
    response = client.post(
        "/api/chat",
        json={"session_id": "test-blank", "message": "   "},
    )
    assert response.status_code == 200
    assert response.json()["status"] == "unknown"
    assert response.json()["cache_hit"] is False
