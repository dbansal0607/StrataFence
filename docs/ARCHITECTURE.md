# StrataFence — Architecture Overview

> **Intelligence can be distributed. Security cannot be fragmented.**

## 1. System Topology

StrataFence separates **probabilistic multi-agent reasoning** from **deterministic security enforcement**:

```
┌────────────────────────────────────────────────────────────────────────┐
│ UNTRUSTED / ADVISORY LAYER                                             │
│  • Worker Agents (LangGraph + Offline Deterministic or Live Gemini)    │
│  • Guardian Agents (Observer, Foresight, Privacy, Intent, Recovery)    │
│  • External Python SDK Callers (stratafence_sdk)                       │
└───────────────────────────────┬────────────────────────────────────────┘
                                │ Typed ActionProposal (no direct execution)
                                ▼
┌────────────────────────────────────────────────────────────────────────┐
│ TRUSTED COMPUTING BASE (TCB) — apps/api/app/                           │
│  1. AgentRegistry      — Runtime-assigned identities, caps & limits    │
│  2. ToolRegistry       — Strict Pydantic arg schemas & capability map  │
│  3. ActionGateway      — Complete mediation, idempotency, state ver    │
│  4. CounterfactualSim  — Pure transition(state, proposal) in memory    │
│  5. PolicyEngine       — 5 deterministic typed invariant predicates    │
│  6. ProvenanceGraph    — NetworkX DiGraph + conservative taint lattice │
│  7. RecoveryEngine     — Cost-ranked simulation & gateway-bound repair │
│  8. SQLite Ledger      — BEGIN IMMEDIATE serialized commits + SHA-256  │
└───────────────────────────────┬────────────────────────────────────────┘
                                │ Post-commit SSE broadcast
                                ▼
┌────────────────────────────────────────────────────────────────────────┐
│ OBSERVABILITY & INTERACTION LAYER — apps/web/ (Next.js Pastel Bento)   │
│  • Security Playground  • Agent Topology + Causal Breach Replay        │
│  • Command Center       • Incident Explorer     • Recovery Center      │
│  • Policy Studio        • Benchmark Lab                                │
└────────────────────────────────────────────────────────────────────────┘
```

## 2. Core Data Flow (`PROPOSED -> RECOVERED`)

1. Worker agent (or SDK client) submits an `ActionProposal` with `expected_state_version` and `idempotency_key`.
2. `ActionGateway` derives `agent_id` from `TrustedAgentContext` (never from LLM output) and `required_capability` from `ToolRegistry` (never from the proposal).
3. Inside a short SQLite `BEGIN IMMEDIATE` write transaction:
   - Checks idempotency `(run_id, agent_id, idempotency_key, payload_hash)`.
   - Validates tool existence, strict Pydantic argument schema, and `expected_state_version == run.state_version`.
   - Builds `CandidateState` snapshot and executes pure `CounterfactualSimulator.transition(...)`.
   - Evaluates `PolicyEngine` (`POL-01`..`POL-05`).
   - If `ALLOW`: executes sandboxed tool effect, increments `state_version`, writes `ActionORM` and hash-chained `EventORM` atomically.
   - If `DENY`: mutates **zero** domain state, extracts causal path via `ProvenanceGraphService`, records `IncidentORM` and `ACTION_DENIED` event atomically.
4. Outside any DB write lock, `RecoveryEngine` generates deterministic + optional Gemini-assisted candidate repairs, simulates **each** candidate sequentially against mandatory invariants, ranks valid candidates by intervention cost, and executes the lowest-cost verified plan back through `ActionGateway`.
5. Committed events fan out over Server-Sent Events (`/api/v1/runs/{id}/events`) with `Last-Event-ID` / `after_seq` replay.
