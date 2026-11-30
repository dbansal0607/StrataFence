# AGENTS.md — StrataFence Engineering Conventions

This file provides persistent instructions and architectural invariants for agentic coding sessions in this repository.

## Core Architecture & Non-Negotiable Invariants

1. **Trusted Computing Base (TCB) Boundary:**
   - Worker agents, LLM outputs, external content, and Guardian AI models are **untrusted/advisory**.
   - Only the deterministic enforcement kernel (`apps/api/app/kernel/`, `policies/`, `gateway/`, `graph/`, `simulation/`, `recovery/verifier.py`) may authorize or reject actions.
   - **Never** let LLM consensus, risk scores, or guardian suggestions override a hard policy predicate.

2. **Transaction & Authorization Correctness:**
   - **Never** hold a SQLite write transaction (`BEGIN IMMEDIATE`) open during LLM inference or external network calls.
   - Reload authoritative state and revalidate all applicable policies inside the final atomic evaluate-and-commit transaction.
   - Derive `agent_id` from trusted execution context (`AgentSessionContext`), never from self-declared proposal text.
   - Derive `required_capability` from trusted `ToolRegistry` metadata, never from untrusted proposals.
   - Bind `idempotency_key` to `(run_id, agent_id, canonical_payload_hash)`. Reject conflicting payload reuse with `409 Conflict` / `IDEMPOTENCY_CONFLICT`.
   - Enforce `run_id` isolation on every artifact, resource, approval, and event lookup.
   - Bind approvals to exact `(artifact_id, artifact_hash, artifact_version, scope, approver_agent_id)`.
   - Route **every** recovery operation through the same mandatory `ActionGateway`.
   - Modeled state changes and append-only hash-chained `events` rows must commit in the same SQLite transaction.
   - NetworkX provenance graphs are derived representations rebuilt/hydrated from authoritative persisted records, never an unverified source of truth.

3. **Runtime & Stack Conventions:**
   - **Backend:** Python 3.12 (`uv` + `pyproject.toml` + `uv.lock`), FastAPI, SQLAlchemy 2.0, SQLite WAL mode, Pydantic v2, NetworkX, LangGraph, `google-genai`, Pytest, Hypothesis.
   - **Frontend:** Next.js App Router, TypeScript, Tailwind CSS, React Flow (`@xyflow/react`), Motion, Zod, TanStack Query, Recharts.
   - **Design System:** Pastel Bento light-mode (`#F8F7FC` background, `#FFFFFF` cards, `#7663B9` accent, `#29243D` primary text). Never switch to dark-mode terminal aesthetics.

4. **Verification Discipline:**
   - Run `pytest` after every backend milestone.
   - Keep `docs/PROGRESS.md` synchronized with actual verified outcomes.
   - Never fabricate metrics, citations, or test passes.
