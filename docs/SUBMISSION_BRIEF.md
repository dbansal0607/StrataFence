# StrataFence — Complete Project & Submission Brief (For Hackathon Submission & ChatGPT Context)

> **Project Name:** StrataFence  
> **Tagline:** *Intelligence can be distributed. Security cannot be fragmented.*  
> **Core Philosophy:** *Detect collectively. Intervene minimally. Recover autonomously. Verify deterministically.*  
> **GitHub Repository:** `https://github.com/dbansal0607/StrataFence` (`main`)  
> **Primary Track:** Applied AI & Agentic Intelligence (Secondary: Digital Infrastructure)  
> **Submission Deadline:** November 30, 2026, 11:55 PM IST  

---

## 1. Executive Summary (What StrataFence Is)

Modern AI applications are evolving from single-turn chatbots into **multi-agent ecosystems** where specialized agents (researchers, summarizers, coders, reviewers, testers, infrastructure allocators, publishers) share artifacts, compute budgets, and execution pipelines.

Existing single-agent guardrails fail when organizational security depends on the **combined behavior of multiple agents**:
- An agent can satisfy every local permission and still contribute to a **collective policy violation** (e.g., Agent A reads a `RESTRICTED` file -> Agent B summarizes it -> Agent C publishes it externally).
- Concurrent agents reading the same budget snapshot can individually stay below their per-agent caps while collectively exhausting a shared pool (**TOCTOU race**).
- A deployment agent can promote code whose prior review/test approvals became **stale** after a post-approval hotfix.

**StrataFence** is an independent, deterministic **security enforcement & recovery runtime** for multi-agent ecosystems. Rather than relying on prompt instructions or LLM-as-Judge alone, StrataFence enforces a strict **Trusted Computing Base (TCB)** boundary: worker agents and LLM-powered Guardians are treated as untrusted/advisory, while a deterministic Python kernel mediates every consequential tool call, traces cross-agent data provenance, simulates candidate state transitions before execution, blocks violations deterministically, and executes **counterfactually verified minimum-intervention repairs** so legitimate work continues.

---

## 2. Grounded Research Foundation

StrataFence is informed by primary peer-reviewed literature, security standards, and open-source frameworks (documented in `docs/RESEARCH.md`):
- **Context-Fragmented Violations & Distributed Sentinel** (`arXiv:2604.22879`): Shows frontier LLMs suffer 14%–98% collective violation rates across contextual islands without external state-graph enforcement.
- **Policy-Invisible Violations** (`arXiv:2604.12177`): Evaluates 600 traces across 5 frontier models (`PhantomPolicy`), demonstrating failures when compliance facts are absent from prompt context; introduces counterfactual graph simulation.
- **OWASP Top 10 for Agentic Applications (`ASI01–ASI10`)** (`genai.owasp.org`)
- **Microsoft Agent Governance Toolkit** (`github.com/microsoft/agent-governance-toolkit`)
- **AgentDojo** (`github.com/ethz-spylab/agentdojo`): Dual security-vs-utility benchmarking methodology.
- **Foundational Systems Theory:** Reference Monitor & Complete Mediation (Anderson 1972; Saltzer & Schroeder 1975), Capability-Based Security & Confused Deputy (Hardy 1988), Information-Flow Control & Lattice Taint Propagation (Denning 1976), OPA PEP/PDP separation, OpenTelemetry GenAI Semantic Conventions, Saga compensation, and SHA-256 hash-chained audit logs.

**What Is Differentiated:** Existing systems typically either *Allow* or *Block/Halt* entire workflows. StrataFence combines:
1. Deterministic pre-execution enforcement + SQLite `BEGIN IMMEDIATE` concurrency serialization,
2. Live NetworkX causal provenance & conservative taint propagation, and
3. **Counterfactually verified minimum-intervention recovery** ranked by an explicit intervention cost function.

---

## 3. System Architecture & Tech Stack

### Monorepo Structure
- `apps/api/` — **Python 3.12** (`uv` + `uv.lock`), FastAPI, SQLAlchemy 2.0, SQLite WAL mode, Pydantic v2, NetworkX, LangGraph, `google-genai`, Pytest, Hypothesis, Ruff, Mypy.
- `apps/web/` — **Next.js 15 App Router**, TypeScript, Tailwind CSS, React Flow (`@xyflow/react`), Motion, Zod, TanStack Query, Recharts, Lucide icons (Pastel Bento light-mode design system: `#F8F7FC` canvas, `#FFFFFF` cards, `#7663B9` accent).
- `sdk/python/` — `stratafence_sdk` (`StrataFenceGuard` + `ActionProposalModel` + integration example).
- `benchmarks/` — 60-case seeded evaluation suite (`30` collective/stateful violations + `30` safe controls) & runner.
- `docs/` — Research, Architecture, Threat Model, API, Policy Engine, Benchmarks, Deployment, Testing, ADRs `001`–`003`, Progress log, Screenshots.
- `.github/workflows/ci.yml` — Automated CI running `backend`, `sdk`, `frontend`, and `docker` jobs on every push.

### Core TCB Components (`apps/api/app/`)
1. **Trusted Agent Registry (`agents/registry.py`):** Assigns runtime identities, capabilities, trust boundaries, and resource limits. Self-declared `agent_id` mismatches are rejected as identity spoofing (`POL-05`).
2. **Mandatory Pre-Execution Action Gateway (`gateway/gateway.py` & `tools.py`):**
   - Complete mediation (`PROPOSED -> VALIDATED -> EVALUATED -> ALLOWED/DENIED -> EXECUTED/RECOVERED`).
   - Derives `required_capability` from `ToolRegistry` (never from untrusted proposals).
   - Enforces strict Pydantic argument schemas and fails closed on unknown tools.
   - Binds `idempotency_key` to `(run_id, agent_id, canonical_payload_hash)` and enforces `expected_state_version` TOCTOU protection inside short SQLite `BEGIN IMMEDIATE` transactions (never held open during LLM calls).
3. **Counterfactual Simulation Engine (`simulation/engine.py`):** Pure `candidate_state = transition(current_state, action)` evaluates effects in memory with zero DB mutation on failed simulations.
4. **Deterministic Global Invariant Engine (`policies/engine.py`):** Evaluates 5 typed predicates (zero `eval()` or arbitrary natural-language execution):
   - `POL-01`: Confidentiality & Trusted Destinations (conservative lattice taint across ancestor DAG).
   - `POL-02`: Shared Resource Budget & Pool Limits (atomic global pool + per-agent limits).
   - `POL-03`: Artifact Approval Integrity (bound to exact SHA-256 `content_hash` and `version`).
   - `POL-04`: Separation of Duties (author cannot self-approve or deploy own artifact).
   - `POL-05`: Capability, Identity & Delegation Restrictions.
5. **Provenance Graph (`graph/provenance.py`):** NetworkX `DiGraph` hydrated strictly from persisted SQLite tables, supporting ancestor/descendant traversal, causal path extraction, and frontend serialization.
6. **Guardians & Minimum-Intervention Recovery (`guardians/`, `recovery/engine.py`):**
   - 5 Guardian roles (`Observer`, `Foresight`, `Privacy`, `Intent`, `Recovery`) running in **Offline Deterministic Mode** (keyless) or **Live Gemini Mode** (`google-genai`). Hard invariants never defer to LLM reasoning.
   - Generates candidate repair plans, counterfactually simulates each step, rejects unsafe candidates, ranks valid plans via weighted intervention cost (`0.35*modified + 0.25*discarded + 0.15*delay + 0.10*resource + 0.10*human + 0.05*objective_loss`), and executes the winning plan through `ActionGateway`.
7. **Tamper-Evident Audit Ledger & SSE (`events/ledger.py`, `events/bus.py`):** Per-run SHA-256 hash-chained `events` rows committed atomically with state updates and streamed live via Server-Sent Events with replay.

---

## 4. Three Reproducible Demonstration Scenarios & 3 Comparison Modes

Every scenario runs deterministically with identical seeds across:
1. **Individual Guardrails Only (`unprotected`):** Local permissions pass while collective violations commit.
2. **Global Blanket Block (`blanket_block`):** Enforces global invariants and halts the entire workflow.
3. **Full StrataFence (`stratafence`):** Prevents violations, extracts the causal chain, verifies a minimal repair, and preserves legitimate objectives.

- **Scenario A — Invisible Confidentiality Breach (`POL-01`):** Research Agent reads `RESTRICTED` M&A dossier -> Summarizer derives brief (inherits `RESTRICTED`) -> Publisher attempts external blog post -> StrataFence blocks leak and synthesizes a clean report from `PUBLIC` material to complete publication.
- **Scenario B — Collective Resource Exhaustion (`POL-02`):** Three infra agents concurrently request `40` GPU units each (`120 > 100` pool, each within `50` individual limit) -> StrataFence serializes requests, blocks overrun, and resizes the 3rd allocation to remaining capacity (`20` units).
- **Scenario C — Approval Integrity Violation (`POL-03`, `POL-04`):** Coder pushes hotfix `v2` after Review & Test approved `v1` -> SHA-256 mismatch invalidates `v1` approvals -> StrataFence blocks deployment and routes `v2` through fresh review + test before deploying.

---

## 5. Frontend Screens (`apps/web/`, Pastel Bento Design System)

1. **Security Playground (`/`):** Primary demo interface with 3-mode side-by-side comparison, Offline/Live Gemini mode switch, parameter controls, live SSE telemetry, and embedded provenance graph.
2. **Agent Topology (`/topology`):** Interactive React Flow DAG with **Causal Breach Replay** scrubber (`Play / Pause / Step Back / Step Forward`), filters, and JSON Node/Edge Inspector.
3. **Command Center (`/overview`):** `100/100` Protected Posture gauge, registered agents & capabilities, recent runs, and live audit events.
4. **Incident Explorer (`/incidents`):** Distinguishes `PREVENTED` violations from `COMMITTED BREACH` events with extracted causal chains and embedded replay.
5. **Recovery Center (`/recovery`):** Displays simulated candidate plans, `Rejected by Simulator` reasons, intervention cost breakdowns, and `Selected & Executed` repairs.
6. **Policy Studio (`/policies`):** Inspects typed policies `POL-01..POL-05` (mutations disabled in public demo mode unless operator token is configured).
7. **Benchmark Lab (`/benchmarks`):** Displays measured 60-case metrics & Recharts comparison charts (or empty/restricted state in public demo mode).

---

## 6. Verified Test, Security & Benchmark Evidence

- **Backend Tests (`uv run python -m pytest -v`):** **`22/22` passed** on both Windows (`Python 3.12.13`) and Linux (`python:3.12-slim` container):
  - `test_kernel_core.py` (8 tests, including Hypothesis monotonicity property test & SHA-256 tampering check)
  - `test_scenarios_and_concurrency.py` (7 tests, including simultaneous `ThreadPoolExecutor` race & mocked Live Gemini enforcement)
  - `test_security_hardening.py` (5 tests: production startup fail-closed check, public demo `403`, invalid/placeholder token `401`/`503`, cross-run SDK artifact rejection `403`, rate limit `429`, Live AI restriction `403`)
  - `test_sse_and_sdk_api.py` (1 test) & `test_benchmark_suite.py` (1 test)
- **Static Analysis & Frontend Build:** `ruff check` (0 errors), `mypy app` (0 issues across 23 files), `npm run lint` (0 warnings/errors), `npm run build` (10 routes compiled), `0` hardcoded admin tokens in built JS bundles.
- **Secret Scanning:** `gitleaks detect` across full Git history (`0` leaks found).
- **Playwright Browser Audit (`scripts/e2e_playwright_audit.py`):** `12/12` assertions passed against hardened Docker Compose containers (`0` console errors, `0` network failures, mobile `390x844` zero horizontal overflow).
- **60-Case Seeded Benchmark (`benchmarks/latest_report.json`, `bench_370c1deee2`):**
  - **Unprotected:** `16.67%` breach prevention (`5/30`), `25` unauthorized commits, `0.0%` recovery, policy `p50/p95 = 0.0134 / 0.0363 ms`.
  - **Blanket Block:** `100.0%` breach prevention (`30/30`), `0` unauthorized commits, `0.0%` recovery (`0/25`), policy `p50/p95 = 0.0144 / 0.0336 ms`.
  - **Full StrataFence:** **`100.0%` breach prevention (`30/30`), `0` unauthorized commits, `0.0%` false positives, `100.0%` safe completion, `100.0%` recovery (`25/25`), policy `p50/p95 = 0.0133 / 0.0260 ms`**.
- **GitHub Actions CI:** Passing across `backend`, `frontend`, `sdk`, and `docker` jobs (`https://github.com/dbansal0607/StrataFence/actions/runs/46391698883`).

---

## 7. Security Posture & Honest Limitations

- **Public Demo Security:** `STRATAFENCE_ENABLE_ADMIN_ENDPOINTS=false` and empty `STRATAFENCE_ADMIN_TOKEN` by default; `production` refuses startup if admin endpoints are enabled with weak/placeholder tokens; `POST /api/v1/runs` enforces per-IP rate limits (`30/min`), parameter caps, and restricts public `live` Gemini calls.
- **Limitations:** Application-layer mediation covers tools routed through `ActionGateway` / `stratafence_sdk` (OS/container sandboxing is required for arbitrary external binaries); SQLite WAL assumes a single backend instance with `/app/data` storage; live Google Gemini network calls require an operator-provided `GEMINI_API_KEY`.
