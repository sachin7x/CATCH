"""OpenAI-compatible chat provider for vLLM, Ollama and gateway endpoints."""
from collections.abc import AsyncIterator
from dataclasses import dataclass
import os
from typing import Any


class ProviderError(RuntimeError):
    """Raised when a model provider returns an unusable response."""


@dataclass(frozen=True)
class ProviderCompletion:
    content: str
    model: str
    usage: dict[str, Any]


@dataclass(frozen=True)
class ProviderStreamChunk:
    content: str = ""
    model: str | None = None
    usage: dict[str, Any] | None = None


class OpenAICompatibleProvider:
    """Small adapter around an OpenAI-compatible Chat Completions endpoint."""

    name = "openai-compatible"

    def __init__(
        self,
        *,
        base_url: str,
        model: str,
        api_key: str | None = None,
        timeout: float = 60.0,
        client: Any | None = None,
    ) -> None:
        if not base_url.strip():
            raise ValueError("base_url is required")
        if not model.strip():
            raise ValueError("model is required")

        self.base_url = base_url.rstrip("/")
        self.model = model
        if client is None:
            try:
                from openai import AsyncOpenAI
            except ImportError as exc:
                raise RuntimeError(
                    "Install the project dependencies to use OpenAI-compatible providers"
                ) from exc
            client = AsyncOpenAI(
                base_url=self.base_url,
                api_key=api_key or "local-provider",
                timeout=timeout,
            )
        self.client = client

    async def complete(
        self,
        messages: list[dict[str, str]],
        *,
        temperature: float = 0.7,
        max_tokens: int | None = None,
    ) -> ProviderCompletion:
        request: dict[str, Any] = {
            "model": self.model,
            "messages": messages,
            "temperature": temperature,
        }
        if max_tokens is not None:
            request["max_tokens"] = max_tokens

        try:
            response = await self.client.chat.completions.create(**request)
        except Exception as exc:
            raise ProviderError("The model provider request failed") from exc

        choices = getattr(response, "choices", None) or []
        message = getattr(choices[0], "message", None) if choices else None
        content = getattr(message, "content", None)
        if not isinstance(content, str) or not content.strip():
            raise ProviderError("The model provider returned no text content")

        usage_obj = getattr(response, "usage", None)
        if usage_obj is None:
            usage: dict[str, Any] = {}
        elif hasattr(usage_obj, "model_dump"):
            usage = usage_obj.model_dump(exclude_none=True)
        elif isinstance(usage_obj, dict):
            usage = dict(usage_obj)
        else:
            usage = {}

        return ProviderCompletion(
            content=content,
            model=getattr(response, "model", None) or self.model,
            usage=usage,
        )

    async def stream(
        self,
        messages: list[dict[str, str]],
        *,
        temperature: float = 0.7,
        max_tokens: int | None = None,
    ) -> AsyncIterator[ProviderStreamChunk]:
        """Yield text deltas, followed by a terminal usage/model metadata chunk."""
        request: dict[str, Any] = {
            "model": self.model,
            "messages": messages,
            "temperature": temperature,
            "stream": True,
            "stream_options": {"include_usage": True},
        }
        if max_tokens is not None:
            request["max_tokens"] = max_tokens

        try:
            response_stream = await self.client.chat.completions.create(**request)
            async for chunk in response_stream:
                model = getattr(chunk, "model", None)
                usage_obj = getattr(chunk, "usage", None)
                usage: dict[str, Any] | None = None
                if usage_obj is not None:
                    if hasattr(usage_obj, "model_dump"):
                        usage = usage_obj.model_dump(exclude_none=True)
                    elif isinstance(usage_obj, dict):
                        usage = dict(usage_obj)
                choices = getattr(chunk, "choices", None) or []
                delta = getattr(choices[0], "delta", None) if choices else None
                content = getattr(delta, "content", None)
                if isinstance(content, str) and content:
                    yield ProviderStreamChunk(content=content, model=model)
                if usage is not None or model is not None:
                    yield ProviderStreamChunk(model=model, usage=usage)
        except ProviderError:
            raise
        except Exception as exc:
            raise ProviderError("The model provider stream failed") from exc


def provider_from_env() -> OpenAICompatibleProvider | None:
    """Build a provider only when both endpoint and model are configured."""
    base_url = os.getenv("V_APP_BASE_URL")
    model = os.getenv("V_APP_MODEL")
    if not base_url or not model:
        return None
    return OpenAICompatibleProvider(
        base_url=base_url,
        model=model,
        api_key=os.getenv("V_APP_API_KEY"),
        timeout=float(os.getenv("V_APP_PROVIDER_TIMEOUT", "60")),
    )
