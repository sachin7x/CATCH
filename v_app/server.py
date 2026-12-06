import logging
import os
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

from .cache import VerifiedCache
from .models import ExecutionClass, Task
from .policy import Policy
from .providers import ProviderError, provider_from_env
from .runtime import AgentRuntime
from .verifier import ConservativeIndependentVerifier

logger = logging.getLogger(__name__)
ROOT = Path(__file__).resolve().parent.parent
WEB = ROOT / "web"
app = FastAPI(title="Open Agent App", version="0.3.0")
runtime = AgentRuntime(cache=VerifiedCache(), policy=Policy())
provider = provider_from_env()
# This in-memory session store is deliberately demo-only and is not durable.
sessions: dict[str, list[dict[str, str]]] = {}


class ChatRequest(BaseModel):
    session_id: str = Field(default="default", min_length=1, max_length=128)
    message: str = Field(min_length=1, max_length=20000)
    temperature: float = Field(default=0.7, ge=0, le=2)
    max_tokens: int | None = Field(default=None, gt=0, le=32768)


@app.get("/health")
def health() -> dict[str, str]:
    return {
        "status": "ok",
        "mode": "provider-configured" if provider is not None else "demo-unverified",
    }


@app.get("/architecture")
def architecture() -> dict:
    return {
        "control_plane": ["policy", "cache", "routing", "recovery"],
        "agent_plane": ["CATCH agents", "tools", "models", "realtime"],
        "evidence_plane": ["trajectory", "trace", "visible_verifier", "independent_verifier"],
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
async def chat(payload: ChatRequest) -> dict:
    message = payload.message.strip()
    if not message:
        return {
            "status": "unknown",
            "output": "Please enter a message.",
            "cache_hit": False,
            "verifier": "input-policy",
        }

    sid = payload.session_id
    history = [
        {"role": item["role"], "content": item["content"]}
        for item in sessions.get(sid, [])[-20:]
        if item.get("role") in {"user", "assistant"}
    ]
    messages = [*history, {"role": "user", "content": message}]
    model_name = provider.model if provider is not None else "demo-unconfigured"
    task = Task(
        task_id=f"{sid}:{len(sessions.get(sid, []))}",
        input=messages,
        model=model_name,
        model_revision=os.getenv("V_APP_MODEL_REVISION", "unknown"),
        code_revision=os.getenv("V_APP_CODE_REVISION", "phase2"),
        tool_revision="v1",
        execution_class=ExecutionClass.READ_ONLY,
    )

    # Check policy before making the external provider request.
    runtime.policy.check(task)
    usage: dict = {}
    if provider is None:
        output = demo_worker(task)
        provider_name = "demo"
    else:
        try:
            completion = await provider.complete(
                messages,
                temperature=payload.temperature,
                max_tokens=payload.max_tokens,
            )
        except ProviderError as exc:
            logger.warning("OpenAI-compatible provider request failed: %s", type(exc.__cause__).__name__)
            raise HTTPException(status_code=502, detail="Model provider request failed") from exc
        output = completion.content
        model_name = completion.model
        usage = completion.usage
        provider_name = provider.name

    # Natural-language chat has no generic correctness oracle. Keep the result UNKNOWN.
    result = runtime.execute(
        task,
        lambda _task: output,
        ConservativeIndependentVerifier(),
    )
    cache_hit = bool(result.metadata.get("cache_hit", False))
    meta = f"status: {result.status.value} · " + ("CACHE HIT" if cache_hit else "NOT VERIFIED")
    sessions.setdefault(sid, []).extend(
        [
            {"role": "user", "content": message, "meta": ""},
            {"role": "assistant", "content": str(result.output), "meta": meta},
        ]
    )
    return {
        "status": result.status.value,
        "output": result.output,
        "cache_hit": cache_hit,
        "verifier": result.metadata.get("independent_verifier", "not-configured"),
        "verification": result.metadata,
        "provider": provider_name,
        "model": model_name,
        "usage": usage,
    }


@app.get("/api/sessions/{session_id}")
def session(session_id: str) -> dict:
    return {"session_id": session_id, "messages": sessions.get(session_id, [])}
