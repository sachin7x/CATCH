# CATCH 2.0 Architecture

**Status:** Architecture proposal  
**Branch:** `architecture/catch-2.0`  
**Baseline:** `feat/v-app-streaming-persistence-auth` at `1e4676e92f6b9a9446988add89c044fd0b7cc0be`  
**Scope:** Evolve CATCH into a research, inference, and agent-execution platform without weakening the original reward-hacking testbed.

## 1. Product boundary

CATCH remains the research system for studying reward hacking in coding RL. V-App becomes the product/runtime surface that exposes inference, agents, experiments, evidence, and evaluation workflows.

Do not turn the original CATCH evaluator into a generic chat verifier. Keep these domains distinct:

- **Research core:** task construction, hackable training reward, independent/unhackable audit, RL training integrations, trajectory analysis, reward-hacking metrics.
- **Platform runtime (V-App):** API, identity, provider routing, conversation/session lifecycle, agent orchestration, tool execution, policy enforcement.
- **Verification and evidence:** task-specific verifiers, immutable evidence references, independent audit results, verifier disagreement analysis.
- **Product surface:** model catalogue, API usage, experiment views, traces, admin controls.

The Unquant reference is an interface/product inspiration: OpenAI-compatible APIs, model discovery, streaming, tool calling, provider abstraction, and concurrency-aware service behavior. It is not a mandate to copy pricing, unlimited-use claims, or infrastructure.

## 2. Target architecture

### Control plane
Owns tenants, projects, API credentials, roles, policies, model catalogue, routing policy, quotas, concurrency limits, and approvals.

### Inference plane
Owns provider adapters and model execution. Initial adapters should cover OpenAI-compatible Chat Completions endpoints (including Unquant-style endpoints, vLLM, and Ollama-compatible gateways). Add Responses API and provider-native adapters behind explicit capability interfaces rather than pretending all endpoints are identical.

Required capabilities:
- model discovery and normalized model metadata;
- streaming and non-streaming generation;
- tool-call normalization;
- provider health, timeout, retry, and bounded failover;
- per-tenant concurrency and usage accounting;
- capability declarations (vision, tools, reasoning controls, context window).

### Agent execution plane
Owns agent runs, tool registry, job lifecycle, and sandbox workers. Generated code and untrusted tools must never execute inside the FastAPI/API process. Start with a separately deployed, least-privilege worker boundary and disposable containers; harden with stronger isolation (gVisor, Firecracker, or equivalent) before running hostile workloads. CATCH's own README explicitly warns that timeouts and memory limits are not a security sandbox.

### Verification and evidence plane
Owns verifier selection, verifier execution, evidence capture, provenance, disagreement handling, and replay. A model under evaluation must not control the independent verifier or its inputs. Every verifier result records verifier identity/version, policy version, task/data revision, execution environment, evidence digests, and outcome.

### Data and observability plane
Use PostgreSQL for multi-tenant transactional data, object storage for large artifacts/trajectories, and Redis only where shared ephemeral coordination is needed (queues, concurrency leases, rate-limit counters). Add structured audit events, metrics, traces, and experiment metadata. Keep SQLite as a local-development adapter, not the production multi-instance source of truth.

## 3. Current implementation review

Reviewed the V-App implementation and tests on the baseline branch, including `v_app/server.py`, `auth.py`, `models.py`, `runtime.py`, `storage.py`, `providers/openai_compatible.py`, and related API/auth/provider/storage tests.

| Area | Existing foundation | Gap / consequence | Priority |
|---|---|---|---|
| HTTP API | FastAPI chat, sessions, health, architecture endpoints | Chat-centric API; no versioned inference/model/agent/experiment resource model | P1 |
| Provider | Async OpenAI-compatible Chat Completions, streaming, usage | Single provider configured from environment; no model catalogue, capability negotiation, routing, health or bounded failover | P1 |
| Authentication | Bearer keys mapped to tenant IDs; plaintext keys not retained | Static env map, no key IDs/scopes/expiry/revocation, organization/project roles, quotas or rate limits | P1 |
| Persistence | Tenant-scoped SQLite composite keys, WAL, private file permissions | Single-node file database; no production Postgres adapter or migration framework | P1 |
| Verification | Visible + independent verifier contract; conservative default; verified-only cache | Chat path passes conservative verifiers and correctly stays UNKNOWN; no task-specific verifier registry exposed in V-App | P0 |
| Evidence | Evidence dataclass and metadata fields | No durable evidence/artifact ledger or provenance/replay API demonstrated | P0 |
| Streaming | SSE deltas and terminal done/error events | Deltas are delivered before final verification; consumers must treat them as provisional. Interrupted/error streams need explicit run state and recovery | P1 |
| Execution policy | Execution classes and approval requirement for side effects/secrets/deploy | No isolated worker boundary demonstrated in V-App | P0 |
| Operations | Basic health endpoint and provider error handling | No readiness/dependency checks, metrics/traces, audit events, admission control or operator controls | P1 |

### Specific implementation observations

1. `v_app/server.py` constructs provider, SQLite store, cache, and runtime as module-level globals. This is workable for a prototype but complicates lifecycle management, test isolation, multi-provider routing, and deployment configuration.
2. `TenantKeyAuth.from_env()` parses the full environment key map during request authentication. It supports simple tenant separation but not lifecycle-managed credentials, key scopes, revocation, or project-level access.
3. `_verification()` invokes the runtime with conservative verifiers. The tests correctly assert that ordinary model chat remains `unknown`; this is not a defect to “fix” by trusting the model. Add task-specific verifiers for tasks with objective checks.
4. The stream endpoint emits generated deltas before the final verification result. The protocol and UI must label streamed content provisional until the terminal verification event arrives.
5. The user message is persisted before provider completion. Provider failure can therefore leave an incomplete turn; represent turns/runs with explicit states such as queued, running, completed, failed, cancelled, and verification_pending.
6. SQLite tenant scoping is a useful baseline and should be retained in the interface contract. Production migration must preserve tenant predicates and composite ownership constraints.

## 4. Core invariants

1. A model response is `UNKNOWN` until an applicable independent verifier establishes a result.
2. The evaluated model cannot modify, select, or supply trusted evidence to its independent verifier.
3. Verifier disagreement fails closed and is retained as a first-class event.
4. Only independently verified, provenance-compatible, side-effect-free results may enter the reusable verified cache.
5. Untrusted generated code never runs in the API process or with ambient host credentials.
6. Tenant/project ownership is enforced in every query, artifact lookup, job, cache namespace, and event.
7. Secrets are referenced through scoped secret handles; they are not copied into prompts or untrusted execution environments by default.
8. Every experiment is reproducible from model, prompt, dataset, code, tool, verifier, policy, and environment revisions.
9. Streaming tokens are provisional until the run's terminal state and verification outcome are known.
10. External side effects, secret access, and production deployments require explicit policy authorization and auditable approval.

## 5. Canonical domain model

Introduce explicit domain objects before expanding endpoints:

- **Tenant / Project / Membership:** isolation and authorization boundaries.
- **APIKey:** key ID, tenant/project, scopes, created/expiry/revocation timestamps, hashed secret.
- **Provider / Model / ModelCapability:** provider endpoint reference, model identifier, capability and limit metadata, health state.
- **InferenceRequest / Run:** immutable request config, status, provider/model revision, timestamps, usage and failure reason.
- **Agent / Tool / ToolGrant:** versioned agent definition, tool schema, allowed scopes and execution class.
- **Task / Experiment / Evaluation:** task and dataset versions, training/evaluation configuration, run membership, metrics.
- **Verifier / VerificationResult:** verifier implementation/version, status, evidence references, disagreement metadata.
- **EvidenceArtifact / Trajectory:** immutable object reference, digest, provenance, retention classification.
- **AuditEvent:** actor, tenant/project, action, resource, policy decision, correlation ID, timestamp.

Do not make all of these microservices. Implement them as modular packages and clear interfaces first.

## 6. API evolution

Keep the existing endpoints temporarily compatible. Add versioned resources in stages:

- `GET /v1/models` and `GET /v1/providers`
- `POST /v1/chat/completions` (OpenAI-compatible facade)
- `POST /v1/responses` only when Responses semantics are genuinely supported
- `POST /v1/agent-runs`, `GET /v1/agent-runs/{id}`, run events/cancellation
- `GET /v1/experiments`, `POST /v1/experiments`, evaluation/metrics endpoints
- `GET /v1/verifications/{id}` and evidence metadata endpoints

Do not expose arbitrary artifact URLs or raw secret values. Use scoped, expiring artifact access.

## 7. Delivery sequence

### Phase 0: Stabilize and specify
- Preserve the existing stacked PR chain; do not merge or rewrite it as part of this architecture branch.
- Define package boundaries, API contracts, domain schemas, threat model, and migration strategy.
- Add explicit run lifecycle semantics and provider/verifier interfaces.

### Phase 1: Inference gateway
- Provider registry and model catalogue.
- Capability-aware routing and provider health.
- OpenAI-compatible chat facade, streaming semantics, request IDs, usage accounting.
- Per-tenant quotas/concurrency and bounded retries.

### Phase 2: Secure agent execution
- Agent-run state machine and durable queue.
- Isolated worker service with resource limits, network policy, filesystem isolation, and no ambient secrets.
- Tool grants and approval gates for side effects.

### Phase 3: Verification and evidence
- Task-specific verifier registry.
- Evidence artifact store with content digests and provenance.
- Independent verifier isolation, disagreement analysis, replay, and audit trail.
- CATCH benchmark adapters that preserve hackable-reward vs independent-audit semantics.

### Phase 4: Production data and operations
- PostgreSQL adapter and schema migrations.
- Object storage for artifacts and trajectories.
- Redis only for shared ephemeral coordination where justified.
- OpenTelemetry traces, metrics, structured logs, readiness checks, backup/restore tests.

### Phase 5: Research and commercial interface
- Experiment registry, comparison dashboards, model/provider administration.
- Usage and quota views, API key lifecycle, project roles.
- Reproducibility export and evidence/trajectory inspection.

## 8. Explicit non-goals for the first release

- No Kubernetes requirement before a measured need.
- No premature microservice split for every domain object.
- No “verified chat” badge based on an LLM judge or the generating model's own claims.
- No promise of unlimited inference or unmetered usage.
- No automatic external side effects or production deployments.
- No replacement of CATCH's original RL/reward-hacking research pipeline with a generic agent framework.

## 9. First implementation milestone

The first code milestone should be a small, reviewable vertical slice:

1. Provider registry + `GET /v1/models`.
2. Request/run IDs and explicit run lifecycle.
3. A verifier registry with one deterministic task-specific verifier.
4. Durable run/evidence metadata interfaces, initially backed by the current local adapters.
5. Tests proving tenant isolation, provisional streaming semantics, verifier disagreement, and verified-cache rules.

This milestone establishes the platform seams without prematurely committing to a large infrastructure footprint.
