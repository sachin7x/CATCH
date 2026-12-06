from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

from .cache import VerifiedCache
from .models import ExecutionClass, Task
from .policy import Policy
from .runtime import AgentRuntime
from .verifier import ConservativeIndependentVerifier

ROOT = Path(__file__).resolve().parent.parent
WEB = ROOT / "web"
app = FastAPI(title="Open Agent App", version="0.2.1")
runtime = AgentRuntime(cache=VerifiedCache(), policy=Policy())
# This in-memory session store is deliberately demo-only and is not durable.
sessions: dict[str, list[dict[str, str]]] = {}


class ChatRequest(BaseModel):
    session_id: str = Field(default="default", min_length=1, max_length=128)
    message: str = Field(min_length=1, max_length=20000)


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok", "mode": "demo-unverified"}


@app.get("/architecture")
def architecture() -> dict:
    return {
        "control_plane": ["policy", "cache", "routing", "recovery"],
        "agent_plane": ["CATCH agents", "tools", "models", "realtime"],
        "evidence_plane": ["trajectory", "trace", "visible_verifier", "independent_verifier"],
        "cache_rule": "Only independently VERIFIED, provenance-compatible, non-side-effect results are reusable.",
        "demo_mode": "No model provider or task-specific independent verifier is configured.",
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
def chat(payload: ChatRequest) -> dict:
    message = payload.message.strip()
    if not message:
        return {"status": "unknown", "output": "Please enter a message.", "cache_hit": False, "verifier": "input-policy"}

    sid = payload.session_id
    task = Task(
        task_id=f"{sid}:{len(sessions.get(sid, []))}",
        input=message,
        model="demo-unconfigured",
        model_revision="none",
        code_revision="phase2",
        tool_revision="v1",
        execution_class=ExecutionClass.READ_ONLY,
    )
    # No reference answer exists in demo mode. Fail closed rather than claiming success.
    result = runtime.execute(task, demo_worker, ConservativeIndependentVerifier())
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
    }


@app.get("/api/sessions/{session_id}")
def session(session_id: str) -> dict:
    return {"session_id": session_id, "messages": sessions.get(session_id, [])}
