# V-App local run and deployment configuration

Run: `python -m v_app`

Open http://127.0.0.1:8080/web/index.html.

## Model provider

The application accepts OpenAI-compatible Chat Completions endpoints, including vLLM, Ollama's OpenAI-compatible API, and compatible inference gateways.

| Variable | Required | Purpose |
|---|---|---|
| `V_APP_BASE_URL` | To enable a provider | Base URL including `/v1` |
| `V_APP_MODEL` | To enable a provider | Model identifier accepted by the endpoint |
| `V_APP_API_KEY` | No | Provider credential |
| `V_APP_PROVIDER_TIMEOUT` | No | Provider timeout in seconds, default `60` |
| `V_APP_MODEL_REVISION` | No | Model revision included in task provenance |
| `V_APP_CODE_REVISION` | No | Application revision included in task provenance |

## Streaming

`POST /api/chat/stream` returns Server-Sent Events with `delta`, `done`, and `error` events. The response uses `text/event-stream`; clients should send the same JSON body as `POST /api/chat`.

The server persists the user turn before generation and persists the assistant turn only after a stream completes. Interrupted or failed streams therefore do not create a fabricated completed assistant message.

## Persistent conversations

Conversation messages are stored in SQLite. The default database path is:

`~/.local/share/catch-vapp/conversations.sqlite3`

Override it with `V_APP_DB_PATH`. SQLite uses WAL mode, parameterized statements, and tenant/session composite keys. Back up the database file and its WAL state using a SQLite-aware backup procedure.

Endpoints:
- `GET /api/sessions` lists the authenticated tenant's sessions.
- `GET /api/sessions/{session_id}` reads messages for that tenant and session.
- `POST /api/chat` sends a non-streaming turn.
- `POST /api/chat/stream` sends a streaming turn.

## Tenant API keys

Configure tenant API keys with the `V_APP_API_KEYS` environment variable as a JSON object mapping tenant IDs to API keys:

```sh
export V_APP_API_KEYS='{"acme":"replace-with-a-long-random-secret-at-least-24-characters","beta":"another-long-random-secret-at-least-24-characters"}'
```

Send the key using `Authorization: Bearer <api-key>`. API keys must be at least 24 characters. The application hashes configured keys in memory and compares digests in constant time. Plaintext keys are not stored in SQLite or logged.

When keys are configured, requests without a valid key receive HTTP 401. Session reads and listings are tenant-scoped. If no keys are configured, the server uses the `local` development tenant for local testing. Set `V_APP_REQUIRE_API_KEY=true` to fail closed when keys are absent. Put keys in a secret manager or protected process environment, never in source control.

This is an initial API-key authentication layer, not a full customer key-management product. Rotation currently means updating the environment and restarting the process. It does not yet provide per-key revocation, scopes, rate limits, quotas, or billing.

## Verification boundary and production limits

Natural-language chat has no generic correctness oracle. Model responses are returned with status `unknown`, not `verified`, and are not written to the reusable verified cache. A task-specific independent verifier is required before an output can be marked `verified`.

Sessions are persisted, but this milestone does not include production-grade database migrations, multi-region replication, connection pooling, per-tenant encryption, rate limiting, billing, or a full key lifecycle. Deploy behind TLS and a trusted reverse proxy; restrict database file permissions and backups. Do not expose the local demo directly to the public internet.
