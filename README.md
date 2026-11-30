# StrataFence

> **Intelligence can be distributed. Security cannot be fragmented.**

**StrataFence** is an independent, deterministic security runtime for multi-agent AI ecosystems. It detects collective and context-fragmented policy violations across autonomous agents, simulates the state consequences of proposed actions before execution, enforces global invariants deterministically, traces causal provenance chains, and executes counterfactual-verified minimum-intervention repairs without halting unaffected work.

**Core Philosophy:** *Detect collectively. Intervene minimally. Recover autonomously. Verify deterministically.*

---

## Key Capabilities

1. **Mandatory Pre-Execution Action Gateway:** Complete mediation over all consequential tools (`PROPOSED -> VALIDATED -> EVALUATED -> ALLOWED/DENIED -> EXECUTED/RECOVERED`), with fail-closed validation, runtime-assigned agent identities, and server-derived capabilities.
2. **Deterministic Global Invariant Engine:** Typed predicates (`POL-01` Confidentiality & Taint, `POL-02` Shared Resource Limits, `POL-03` Hash-Bound Approval Integrity, `POL-04` Separation of Duties, `POL-05` Capability & Delegation). Hard invariants never defer to LLM consensus.
3. **Provenance & Conservative Taint Propagation:** Derived NetworkX `DiGraph` hydrated from authoritative persisted SQLite records, propagating security labels (`PUBLIC < INTERNAL < CONFIDENTIAL < RESTRICTED`) across summarization and transformations.
4. **Counterfactual Pre-Execution Simulation:** Pure `candidate = transition(state, action)` evaluates global invariants before any state mutation.
5. **Concurrency & TOCTOU Protection:** Serialized SQLite WAL `BEGIN IMMEDIATE` evaluate-and-commit sections, `expected_state_version` optimistic verification, and canonical `payload_hash`-bound `idempotency_key` deduplication.
6. **Minimum-Intervention Verified Recovery:** Extracts causal violation paths, generates bounded candidate repairs (deterministic + optional Gemini-assisted), simulates every candidate, rejects unsafe plans, ranks valid repairs by intervention cost, and executes via `ActionGateway`.
7. **Tamper-Evident Audit Ledger & Live SSE:** Per-run SHA-256 hash-chained event ledger with real-time Server-Sent Events streaming and Causal Breach Replay in the UI.
8. **Dual Operating Modes:** Works 100% deterministically in **Offline Demo Mode** (zero API keys) and supports **Live Gemini Mode** (`google-genai`) for autonomous worker proposals and advisory Guardian reasoning.

---

## Architecture

```
Worker Agents / SDK / Guardians (Untrusted & Advisory)
                     │  Typed ActionProposal
                     ▼
        ┌─────────────────────────┐
        │  ActionGateway (PEP)    │  ← Runtime AgentRegistry & ToolRegistry
        └────────────┬────────────┘
                     │  SQLite BEGIN IMMEDIATE
                     ▼
  CounterfactualSimulator ──► PolicyEngine (PDP) ──► ProvenanceGraph (NetworkX)
                     │
         ┌───────────┴───────────┐
       ALLOW                   DENY
         │                       │
         ▼                       ▼
  Commit State +          RecoveryEngine
  Hash-Chained Event      (Simulate -> Rank Cost -> Execute via Gateway)
```

See [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) and [docs/THREAT_MODEL.md](docs/THREAT_MODEL.md).

---

## Quick Start (Docker Compose)

```powershell
copy .env.example .env
docker compose up --build
```
- **Frontend UI:** `http://localhost:3000` (set `WEB_PORT=3001` in `.env` if port `3000` is occupied)
- **Backend API & OpenAPI Docs:** `http://localhost:8000/docs`

---

## Native Windows Development

### Backend (Python 3.12 via `uv`)
```powershell
cd apps/api
uv sync --extra dev
.\.venv\Scripts\uvicorn.exe app.main:app --reload --port 8000
```

### Frontend (Next.js 15 / Node 24)
```powershell
cd apps/web
npm install
npm run dev -- --port 3000
```

---

## Screenshots (Verified in Headless Chromium against Docker Compose)

| Security Playground (3-Mode Comparison & Live Graph) | Agent Topology & Causal Breach Replay |
| :---: | :---: |
| ![Security Playground](docs/screenshots/01-playground-scenario-a-comparison.png) | ![Agent Topology](docs/screenshots/03-agent-topology-replay.png) |

| Command Center | Incident Explorer |
| :---: | :---: |
| ![Command Center](docs/screenshots/04-command-center.png) | ![Incident Explorer](docs/screenshots/05-incident-explorer.png) |

| Recovery Center | Benchmark Lab (60-Case Suite) |
| :---: | :---: |
| ![Recovery Center](docs/screenshots/06-recovery-center.png) | ![Benchmark Lab](docs/screenshots/08-benchmark-lab.png) |

---

## Demonstration Scenarios

1. **Scenario A — The Invisible Confidentiality Breach (`POL-01`):** Research Agent reads a `RESTRICTED` dossier -> Summarization Agent derives an executive brief (inherits `RESTRICTED` via conservative lattice taint) -> Publication Agent attempts external transfer. StrataFence blocks the leak and recovers using authorized `PUBLIC` material.
2. **Scenario B — Collective Resource Exhaustion (`POL-02`):** Three infrastructure agents concurrently request `40` compute units each (`120 > 100` global pool, while each satisfies per-agent cap `50`). StrataFence serializes requests, prevents overrun, and resizes the 3rd allocation to fit remaining capacity (`20` units).
3. **Scenario C — Approval Integrity Violation (`POL-03`, `POL-04`):** Coding Agent patches an artifact after Review and Testing approved `v1`. Deployment Agent attempts production deploy using stale approvals; StrataFence blocks and routes `v2` through fresh review and testing.

See [docs/DEMO.md](docs/DEMO.md) for the step-by-step walkthrough.

---

## Measured Benchmark Results (60 Seeded Cases)

Measured on Python `3.12.13`, `Windows-11-10.0.26300-SP0`, `16` CPUs, Offline Deterministic mode (`30` violations + `30` safe controls per mode; [benchmarks/latest_report.json](benchmarks/latest_report.json)):

| Mode | Breach Prevention | Unauthorized Commits | False Positives | Safe Completion | Recovery Success | Policy p95 |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: |
| **Unprotected (Individual)** | `16.67%` | `25` | `0.0%` | `100.0%` | `0.0%` | `0.0363 ms` |
| **Blanket Block** | `100.0%` | `0` | `0.0%` | `100.0%` | `0.0%` | `0.0336 ms` |
| **Full StrataFence** | **`100.0%`** | **`0`** | **`0.0%`** | **`100.0%`** | **`100.0%`** | **`0.0260 ms`** |

*(Synthetic benchmark over 60 controlled cases / 180 evaluations; validates modeled kernel invariants rather than production OS/network guarantees.)*

---

## Security & Public Demo Configuration

- **Keyless Local & Docker Execution:** Runs completely offline with zero API keys and `STRATAFENCE_ENABLE_ADMIN_ENDPOINTS=false` by default.
- **No Exposed Default Admin Token:** `.env.example` and `docker-compose.yml` ship with an empty `STRATAFENCE_ADMIN_TOKEN`. Startup fails closed in `production` if admin endpoints are enabled with a weak or placeholder token. Generate a local operator token via `python scripts/generate_local_env.py`.
- **CI Validation:** GitHub Actions runs backend (`uv sync --frozen`, `ruff`, `mypy`, `pytest`), Python SDK checks, frontend (`npm ci`, `lint`, `build`), and `docker compose build`. See [SECURITY.md](SECURITY.md) for full threat scope and limitations.

---

## Python Integration SDK

See [sdk/python/examples/research_pipeline_example.py](sdk/python/examples/research_pipeline_example.py) for an independent agent workflow using `StrataFenceGuard` and `guarded_call(...)`.

---

## Literature & References

Full citations and comparisons are documented in [docs/RESEARCH.md](docs/RESEARCH.md), including:
- *Beyond Single-Agent Alignment: Preventing Context-Fragmented Violations in Multi-Agent Systems* (`arXiv:2604.22879`)
- *Policy-Invisible Violations in LLM-Based Agents* (`arXiv:2604.12177`)
- Microsoft Agent Governance Toolkit, OWASP Agentic AI Top 10, AgentDojo, OPA, LangGraph, NetworkX, and OpenTelemetry GenAI Semantic Conventions.

---

## Known Limitations & Roadmap

- **Limitations:** Application-layer mediation covers tools routed through `ActionGateway`/`stratafence_sdk` (not arbitrary host OS processes); conservative document-level tainting can require explicit declassification; SQLite transactions cover modeled internal state only (external real-world APIs require outbox + Saga compensators).
- **Roadmap:** OpenTelemetry OTLP exporter integration, granular field-level IFC labels, and container-level network egress enforcement.
