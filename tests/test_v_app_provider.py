import asyncio
from types import SimpleNamespace

import pytest

from v_app.providers.openai_compatible import (
    OpenAICompatibleProvider,
    ProviderError,
    provider_from_env,
)


class FakeCompletions:
    def __init__(self, response):
        self.response = response
        self.request = None

    async def create(self, **kwargs):
        self.request = kwargs
        return self.response


class FakeClient:
    def __init__(self, response):
        self.chat = SimpleNamespace(
            completions=FakeCompletions(response),
        )


def test_provider_sends_chat_request_and_returns_usage():
    response = SimpleNamespace(
        model="served-model",
        choices=[SimpleNamespace(message=SimpleNamespace(content="Hello from model"))],
        usage=SimpleNamespace(model_dump=lambda **_: {"prompt_tokens": 5, "completion_tokens": 4}),
    )
    client = FakeClient(response)
    provider = OpenAICompatibleProvider(
        base_url="http://127.0.0.1:8000/v1/",
        model="configured-model",
        client=client,
    )

    result = asyncio.run(
        provider.complete(
            [{"role": "user", "content": "hello"}],
            temperature=0.2,
            max_tokens=100,
        )
    )

    assert result.content == "Hello from model"
    assert result.model == "served-model"
    assert result.usage == {"prompt_tokens": 5, "completion_tokens": 4}
    assert client.chat.completions.request["model"] == "configured-model"
    assert client.chat.completions.request["temperature"] == 0.2
    assert client.chat.completions.request["max_tokens"] == 100
    assert provider.base_url == "http://127.0.0.1:8000/v1"


def test_provider_rejects_empty_completion():
    response = SimpleNamespace(
        model="configured-model",
        choices=[SimpleNamespace(message=SimpleNamespace(content="  "))],
        usage=None,
    )
    provider = OpenAICompatibleProvider(
        base_url="http://localhost:11434/v1",
        model="local-model",
        client=FakeClient(response),
    )

    with pytest.raises(ProviderError, match="no text content"):
        asyncio.run(provider.complete([{"role": "user", "content": "hello"}]))


def test_provider_from_env_requires_endpoint_and_model(monkeypatch):
    monkeypatch.delenv("V_APP_BASE_URL", raising=False)
    monkeypatch.delenv("V_APP_MODEL", raising=False)
    assert provider_from_env() is None
