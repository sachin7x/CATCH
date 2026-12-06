# Local demo and model configuration

Run: `python -m v_app`

Open http://127.0.0.1:8080/web/index.html.

## Connect a model

The application accepts any OpenAI-compatible Chat Completions endpoint, including vLLM, Ollama's OpenAI-compatible API, and compatible inference gateways.

Set these environment variables before starting the server:

| Variable | Required | Purpose |
|---|---|---|
| `V_APP_BASE_URL` | Yes, to enable a provider | Base URL including `/v1`, for example `http://127.0.0.1:8000/v1` |
| `V_APP_MODEL` | Yes, to enable a provider | Model identifier accepted by the endpoint |
| `V_APP_API_KEY` | No | Provider key; local endpoints can omit it |
| `V_APP_PROVIDER_TIMEOUT` | No | Request timeout in seconds, default `60` |
| `V_APP_MODEL_REVISION` | No | Model revision used in task provenance |
| `V_APP_CODE_REVISION` | No | Application revision used in task provenance |

Keep API keys in the process environment or a secret manager. Do not commit them to the repository.

The provider adapter supports non-streaming Chat Completions in this milestone. Conversation history is kept in process memory and only the latest 20 messages are sent to the model. Sessions are lost on restart and are not suitable for multi-user production use.

## Verification boundary

Natural-language chat does not have a generic correctness oracle. Provider responses are therefore returned with status `unknown`, not `verified`, and are not written to the reusable verified cache. A task-specific independent verifier must be configured before an output can be marked `verified`.

If no model endpoint and model are configured, the API returns an explicit `[DEMO ONLY]` placeholder. It does not pretend to be a connected assistant.

The microphone button uses the browser SpeechRecognition API and routes recognized text through the same chat endpoint. It is browser speech-to-text, not a realtime model session. Realtime audio transport is a later adapter.

Do not use this demo for multi-user or production workloads.
