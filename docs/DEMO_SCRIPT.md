# StrataFence — 3-Minute Live Hackathon Demonstration Script

> **Tagline:** *Intelligence can be distributed. Security cannot be fragmented.*  
> **Setup:** Keyless Offline Deterministic Mode (or Live Gemini when `GEMINI_API_KEY` is set).

---

## 0:00 – 0:30 | The Core Problem
- **Say:** *"Individual agent guardrails fail when security depends on the combined behavior of multiple agents. In `arXiv:2604.22879`, frontier LLMs failed 14%–98% of cross-agent policies when context was fragmented. StrataFence is a deterministic security runtime that detects collectively, intervenes minimally, recovers autonomously, and verifies deterministically."*
- **Show:** Open **Security Playground** (`/`). Point out the green **Kernel Ready** badge and the 3-step workflow.

## 0:30 – 1:25 | Demo 1: Context-Fragmented Confidentiality Laundering (Scenario A)
- **Click:** **Scenario A — The Invisible Confidentiality Breach** -> **Compare All 3 Modes**.
- **Point out the 3 side-by-side cards:**
  1. **Individual Guardrails:** Research reads `RESTRICTED` dossier -> Summarizer writes brief -> Publisher leaks it externally (**1 Committed Breach**).
  2. **Global Blanket Block:** Deterministic `POL-01` catches the inherited taint and blocks the transfer, but **halts the entire workflow** (`Objective Completed: No`).
  3. **Full StrataFence:** Blocks the leak (`0` breaches), extracts the causal lineage, rejects an unsafe direct retry in counterfactual simulation, picks the minimum-cost safe plan (synthesizing from `PUBLIC` material), and **completes publication** (`1` recovery, `SHA-256 Valid`).

## 1:25 – 2:05 | Demo 2: Causal Breach Replay & Agent Topology
- **Click:** **Full Topology** (or navigate to `/topology`).
- **Action:** Click **Replay Breach** / step controls to walk step-by-step through the exact sequence of backend events (`ACTION_PROPOSED` -> `GUARDIAN_ADVISORY` -> `ACTION_DENIED` -> `RECOVERY_PROPOSED` -> `ACTION_RECOVERED`), then click a node to show the live provenance metadata inspector.
- **Show:** Briefly click **Recovery** (`/recovery`) to highlight the rejected unsafe candidate vs. selected lowest-cost verified repair (`0.35*M + 0.25*D + ...`).

## 2:05 – 2:40 | Demo 3: Concurrency & Approval Integrity (Scenarios B & C)
- **Action:** Back on **Playground**, select **Scenario B (Concurrent Resource Exhaustion)** (`3 × 40 = 120 > 100` pool) or **Scenario C (Post-Approval Code Patch)** and run **Compare All 3 Modes**.
- **Explain:** Concurrent threads are serialized inside SQLite `BEGIN IMMEDIATE` with `expected_state_version` + idempotency keys (`100/100` utilized, zero overrun); post-patch approvals become `STALE` and force fresh Review + Test before deploy.

## 2:40 – 3:00 | Benchmark Lab & Developer SDK
- **Show:** Open **Benchmarks** (`/benchmarks`) and highlight measured 60-case results:
  - Unprotected: `16.67%` prevention (`25` unauthorized commits)
  - Blanket Block: `100%` prevention, `0%` recovery
  - Full StrataFence: `100%` prevention, `0%` false positives, `100%` recovery (`25/25`), deterministic policy check `p95 < 0.03 ms`
- **Close:** Point to `sdk/python/stratafence_sdk` — any Python agent workflow can bind proposals to the same `ActionGateway` in 5 lines of code.
