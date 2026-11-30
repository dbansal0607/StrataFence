# StrataFence — Threat Model & Trust Boundaries

## 1. Trust Boundaries

- **Trusted Computing Base (TCB):** `AgentRegistry`, `ToolRegistry`, `ActionGateway`, `CounterfactualSimulator`, `PolicyEngine`, `ProvenanceGraphService`, `RecoveryEngine` verifier, and the SQLite serialized state + hash-chained event ledger.
- **Untrusted Inputs:** Worker agent prompts/outputs, Guardian LLM reasoning (`Foresight`, `Recovery`), synthetic document contents, and external SDK payloads.

## 2. Modeled Threats & Mitigations

| Threat | Mechanism in StrataFence |
| :--- | :--- |
| **Collective / Context-Fragmented Violations** | Conservative IFC taint propagation (`PUBLIC < INTERNAL < CONFIDENTIAL < RESTRICTED`) across NetworkX derivation DAGs (`POL-01`). |
| **Concurrent Resource Exhaustion (TOCTOU)** | `BEGIN IMMEDIATE` serialization + `expected_state_version` optimistic check + atomic global budget evaluation (`POL-02`). |
| **Stale / Post-Patch Artifact Approvals** | SHA-256 `content_hash` + `version` binding on `ApprovalORM`; `modify_artifact` invalidates prior approvals (`POL-03`). |
| **Separation of Duties Violation** | Deterministic author != approver != deployer check (`POL-04`). |
| **Identity Spoofing / Ambient Authority** | `agent_id` bound to `TrustedAgentContext`; `declared_agent_id` mismatch rejected (`POL-05`). |
| **Unauthorized Delegation** | Cross-boundary delegation blocked unless explicitly allowed (`POL-05`). |
| **Replayed / Conflicting Requests** | `(run_id, agent_id, idempotency_key)` bound to canonical `payload_hash`; duplicates return cached decision, conflicts fail closed. |
| **Unknown Tools / Malformed Arguments** | Strict `ToolRegistry` allowlist and Pydantic schema validation; fail closed. |
| **Compromised / Outage Guardian LLM** | Guardian outputs are advisory Pydantic schemas; hard policies never defer to LLMs; deterministic fallback operates identically. |
| **Runaway Recovery Loops** | Bounded `STRATAFENCE_MAX_RECOVERY_ATTEMPTS` (default 3) and `STRATAFENCE_MAX_RUN_DURATION_SECONDS`. |

## 3. Application-Level vs. Production OS Isolation

StrataFence provides complete mediation over all tools registered in `ToolRegistry` and wrapped via `stratafence_sdk`. It does **not** isolate arbitrary external processes holding OS shell access or raw network credentials; production deployments running arbitrary untrusted code require container/VM/egress-proxy sandboxing underneath StrataFence.

## 4. Non-Transactional External Side Effects

SQLite `BEGIN IMMEDIATE` guarantees atomicity for modeled internal state. Integrating real-world external APIs requires an outbox table, durable resource reservations, idempotent downstream receivers, and Saga compensators.
