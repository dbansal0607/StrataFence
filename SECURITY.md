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

### Explicit Security Limitations
1. **Application-Level Mediation:** StrataFence mediates all tool calls executed through its `ActionGateway` and `stratafence_sdk`. It does **not** sandbox arbitrary external OS processes, host shells, or third-party agents holding independent credentials.
2. **Demo Endpoints & Administrative Protection:** Public runs are restricted to synthetic sandboxed demo tools. Administrative, policy-mutation, benchmark-trigger, and SDK execution endpoints require `X-StrataFence-Admin-Token` (configured via `STRATAFENCE_ADMIN_TOKEN`).
3. **Tamper-Evident Audit Trail:** Event rows form a per-run SHA-256 hash chain (`prev_hash -> entry_hash`). This detects row modification or deletion under the assumption that a verifier compares against a previously observed chain head; it does not defend against an attacker with root write access to both the SQLite file and all external checkpoints.
4. **No Real Secrets or Sensitive Data:** All scenarios use synthetic documents, synthetic compute pools, and synthetic release artifacts. Never store API keys or raw sensitive payloads in event logs or database tables.

## Reporting Vulnerabilities
Do not open public issues with exploit payloads against live deployments. Report security findings privately to the repository maintainer.
