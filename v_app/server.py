import json
import logging
import os
from pathlib import Path
from typing import Any

from fastapi import Depends, FastAPI, Header, HTTPException
from fastapi.responses import FileResponse, StreamingResponse
from pydantic import BaseModel, Field

from .auth import resolve_tenant_id
from .cache import VerifiedCache
from .models import ExecutionClass, Task
from .policy import Policy
from .providers import ProviderError, provider_from_env
from .runtime import AgentRuntime
from .storage import SQLiteSessionStore
from .verifier import ConservativeIndependentVerifier

logger = logging.getLogger(__name__)
ROOT = Path(__file__).resolve().parent.parent
WEB = ROOT / "web"
app = FastAPI(title="Open Agent App", version="0.4.0")
runtime = AgentRuntime(cache=VerifiedCache(), policy=Policy())
provider = provider_from_env()
session_store = SQLiteSessionStore()


class ChatRequest(BaseModel):
    session_id: str = Field(default="default", min_length=1, max_length=128)
    message: str = Field(min_length=1, max_length=20000)
    temperature: float = Field(default=0.7, ge=0, le=2)
    max_tokens: int | None = Field(default=None, gt=0, le=32768)


def get_tenant_id(authorization: str | None = Header(default=None)) -> str:
    return resolve_tenant_id(authorization)


def _history(tenant_id: str, session_id: str) -> list[dict[str, str]]:
    return [
        {"role": item["role"], "content": item["content"]}
        for item in session_store.list_messages(tenant_id, session_id, limit=20)
        if item.get("role") in {"user", "assistant"}
    ]


def _task(tenant_id: str, session_id: str, messages: list[dict[str, str]]) -> Task:
    model_name = provider.model if provider is not None else "demo-unconfigured"
    return Task(
        task_id=f"{tenant_id}:{session_id}",
        input=messages,
        model=model_name,
        model_revision=os.getenv("V_APP_MODEL_REVISION", "unknown"),
        code_revision=os.getenv("V_APP_CODE_REVISION", "phase3"),
        tool_revision="v1",
        execution_class=ExecutionClass.READ_ONLY,
    )


def _verification(task: Task, output: str) -> dict[str, Any]:
    result = runtime.execute(
        task,
        lambda _task: output,
        ConservativeIndependentVerifier(),
    )
    return {
        "status": result.status.value,
        "cache_hit": bool(result.metadata.get("cache_hit", False)),
        "verifier": result.metadata.get("independent_verifier", "not-configured"),
        "metadata": result.metadata,
    }


def _sse(event: str, payload: dict[str, Any]) -> str:
    return f"event: {event}\ndata: {json.dumps(payload, separators=(',', ':'), ensure_ascii=False)}\n\n"


@app.get("/health")
def health() -> dict[str, str]:
    return {
        "status": "ok",
        "mode": "provider-configured" if provider is not None else "demo-unverified",
        "authentication": (
            "required"
            if os.getenv("V_APP_API_KEYS")
            or os.getenv("V_APP_REQUIRE_API_KEY", "false").lower() == "true"
            else "local-development"
        ),
        "storage": "sqlite",
    }


@app.get("/architecture")
def architecture() -> dict:
    return {
        "control_plane": ["policy", "cache", "routing", "recovery", "tenant-auth"],
        "agent_plane": ["CATCH agents", "tools", "models", "realtime"],
        "evidence_plane": ["trajectory", "trace", "visible_verifier", "independent_verifier"],
        "persistence_plane": ["sqlite-conversations", "tenant-isolation"],
        "transport": ["json-chat", "server-sent-events"],
        "cache_rule": "Only independently VERIFIED, provenance-compatible, non-side-effect results are reusable.",
        "provider": provider.name if provider is not None else None,
        "demo_mode": provider is None,
        "verification_rule": "Chat completions remain UNKNOWN until a task-specific independent verifier is configured.",
    }


@app.get("/web/{path:path}")
def web(path: str):
    target = (WEB / path).resolve()
    if not str(target).startswith(str(WEB.resolve())) or not target.is_file():
        target = WEB / "index.html"
    return FileResponse(target)


def demo_worker(task: Task) -> str:
    del task
    return (
        "[DEMO ONLY] No model provider is configured. This is a placeholder response, "
        "not a model completion, and it has not been independently verified."
    )


@app.post("/api/chat")
async def chat(payload: ChatRequest, tenant_id: str = Depends(get_tenant_id)) -> dict:
    message = payload.message.strip()
    if not message:
        return {
            "status": "unknown",
            "output": "Please enter a message.",
            "cache_hit": False,
            "verifier": "input-policy",
        }

    history = _history(tenant_id, payload.session_id)
    messages = [*history, {"role": "user", "content": message}]
    task = _task(tenant_id, payload.session_id, messages)
    runtime.policy.check(task)
    session_store.append_message(tenant_id, payload.session_id, "user", message)

    usage: dict[str, Any] = {}
    if provider is None:
        output = demo_worker(task)
        provider_name = "demo"
        model_name = task.model
    else:
        try:
            completion = await provider.complete(
                messages,
                temperature=payload.temperature,
                max_tokens=payload.max_tokens,
            )
        except ProviderError as exc:
            logger.warning(
                "OpenAI-compatible provider request failed: %s",
                type(exc.__cause__).__name__,
            )
            raise HTTPException(status_code=502, detail="Model provider request failed") from exc
        output = completion.content
        model_name = completion.model
        usage = completion.usage
        provider_name = provider.name

    verification = _verification(task, output)
    session_store.append_message(
        tenant_id,
        payload.session_id,
        "assistant",
        output,
        metadata={
            "status": verification["status"],
            "provider": provider_name,
            "model": model_name,
            "usage": usage,
            "verification": verification["metadata"],
        },
    )
    return {
        "status": verification["status"],
        "output": output,
        "cache_hit": verification["cache_hit"],
        "verifier": verification["verifier"],
        "verification": verification["metadata"],
        "provider": provider_name,
        "model": model_name,
        "usage": usage,
        "session_id": payload.session_id,
    }


@app.post("/api/chat/stream")
async def chat_stream(
    payload: ChatRequest, tenant_id: str = Depends(get_tenant_id)
) -> StreamingResponse:
    message = payload.message.strip()
    if not message:
        raise HTTPException(status_code=422, detail="Message must not be blank")

    history = _history(tenant_id, payload.session_id)
    messages = [*history, {"role": "user", "content": message}]
    task = _task(tenant_id, payload.session_id, messages)
    runtime.policy.check(task)
    session_store.append_message(tenant_id, payload.session_id, "user", message)

    async def event_stream():
        output_parts: list[str] = []
        usage: dict[str, Any] = {}
        model_name = task.model
        provider_name = provider.name if provider is not None else "demo"
        try:
            if provider is None:
                demo_output = demo_worker(task)
                output_parts.append(demo_output)
                yield _sse("delta", {"delta": demo_output})
            else:
                async for chunk in provider.stream(
                    messages,
                    temperature=payload.temperature,
                    max_tokens=payload.max_tokens,
                ):
                    if chunk.content:
                        output_parts.append(chunk.content)
                        yield _sse("delta", {"delta": chunk.content})
                    if chunk.model:
                        model_name = chunk.model
                    if chunk.usage is not None:
                        usage = chunk.usage

            output = "".join(output_parts)
            if not output.strip():
                raise ProviderError("The model provider returned no streamed text")
            verification = _verification(task, output)
            session_store.append_message(
                tenant_id,
                payload.session_id,
                "assistant",
                output,
                metadata={
                    "status": verification["status"],
                    "provider": provider_name,
                    "model": model_name,
                    "usage": usage,
                    "verification": verification["metadata"],
                },
            )
            yield _sse(
                "done",
                {
                    "status": verification["status"],
                    "session_id": payload.session_id,
                    "provider": provider_name,
                    "model": model_name,
                    "usage": usage,
                    "verification": verification["metadata"],
                },
            )
        except ProviderError as exc:
            logger.warning(
                "OpenAI-compatible provider stream failed: %s",
                type(exc.__cause__).__name__,
            )
            yield _sse("error", {"detail": "Model provider stream failed"})

    return StreamingResponse(
        event_stream(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


@app.get("/api/sessions")
def list_sessions(
    limit: int = 50, tenant_id: str = Depends(get_tenant_id)
) -> dict:
    return {"sessions": session_store.list_sessions(tenant_id, limit=limit)}


@app.get("/api/sessions/{session_id}")
def session(
    session_id: str, tenant_id: str = Depends(get_tenant_id)
) -> dict:
    return {
        "session_id": session_id,
        "messages": session_store.list_messages(tenant_id, session_id),
    }
