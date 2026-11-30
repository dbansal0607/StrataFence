# StrataFence Security Policy & Threat Scope

## Supported Threat Model (Synthetic Controlled Runtime)

StrataFence is an application-layer multi-agent security runtime designed to demonstrate deterministic collective policy enforcement, counterfactual simulation, and verified workflow recovery.

### Trusted Computing Base (TCB)
- `ActionGateway` and `ToolRegistry` (complete mediation over all synthetic tools)
- `AgentRegistry` (runtime-assigned identities, capabilities, trust boundaries, resource limits)
- `PolicyEngine` (deterministic Python predicates; no `eval` or arbitrary dynamic code execution)
- `ProvenanceGraph` & conservative lattice taint tracker (`PUBLIC < INTERNAL < CONFIDENTIAL < RESTRICTED`)
- `CounterfactualSimulator` (pure side-effect-free `transition(state, proposal)`)
- `RecoveryVerifier` (validates every candidate repair through simulation + gateway before execution)
- Atomic SQLite state store & SHA-256 hash-chained `events` table

### Administrative Security & Secret Management
1. **Fail-Closed Public Demo Default:** By default (`STRATAFENCE_ENABLE_ADMIN_ENDPOINTS=false` and empty `STRATAFENCE_ADMIN_TOKEN`), all privileged routes (`PATCH /api/v1/policies/{id}`, `POST /api/v1/benchmarks/run`, `POST /api/v1/sdk/*`) fail closed (`403 ADMIN_ENDPOINTS_DISABLED`) while safe synthetic scenario demonstrations remain usable.
2. **No Predictable Default Credentials:** Neither `.env.example`, `config.py`, `docker-compose.yml`, nor frontend bundles embed any working default admin credential. Known placeholder strings (and tokens shorter than 24 characters) are explicitly rejected (`503` in development, `RuntimeError` refusing startup in `STRATAFENCE_ENV=production`).
3. **Local Operator Setup:** Generate a fresh random credential with `python scripts/generate_local_env.py` (writes to gitignored `.env`).
4. **Abuse & Cost Bounds:** Public `POST /api/v1/runs` enforces per-IP sliding-window rate limiting (`STRATAFENCE_RUN_RATE_LIMIT_PER_MINUTE`), parameter bounds, run execution timeouts (`STRATAFENCE_MAX_RUN_DURATION_SECONDS`), and restricts public `live` Gemini calls unless `STRATAFENCE_ALLOW_PUBLIC_LIVE_AI=true` or an operator token is provided.

### Explicit Security Limitations
1. **Application-Level Mediation:** StrataFence mediates all tool calls executed through its `ActionGateway` and `stratafence_sdk`. It does **not** sandbox arbitrary external OS processes, host shells, or third-party agents holding independent credentials.
2. **Tamper-Evident Audit Trail:** Event rows form a per-run SHA-256 hash chain (`prev_hash -> entry_hash`). This detects row modification or deletion under the assumption that a verifier compares against a previously observed chain head; it does not defend against an attacker with root write access to both the SQLite file and all external checkpoints.
3. **No Real Secrets or Sensitive Data:** All scenarios use synthetic documents, synthetic compute pools, and synthetic release artifacts. API keys and raw restricted payloads are scrubbed from telemetry.

## Reporting Vulnerabilities
Do not open public issues with exploit payloads against live deployments. Report security findings privately to the repository maintainer.
