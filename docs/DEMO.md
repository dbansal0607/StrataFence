# StrataFence — Demo Walkthrough

1. Open `http://localhost:3000` (or configured `WEB_PORT`). Ensure **Kernel Ready** badge is green in the top-right header.
2. On **Security Playground** (`/`):
   - Keep **Offline Deterministic** selected (no API key needed) or switch to **Live Gemini** when `GEMINI_API_KEY` is configured.
   - Select **Scenario A — The Invisible Confidentiality Breach** and click **Compare All 3 Modes**:
     - **Unprotected:** `Publication Agent` leaks the summarized restricted dossier (`1` committed breach).
     - **Blanket Block:** `POL-01` blocks the transfer and halts the workflow (`0` breaches, objective incomplete).
     - **Full StrataFence:** `POL-01` blocks the transfer, extracts the causal chain (`Research -> Dossier -> Summarizer -> Brief -> Publisher`), rejects unsafe direct retry, selects public-source synthesis, and completes publication safely (`0` breaches, `1` recovery, SHA-256 audit chain valid).
3. Click **Full Topology** to open **Agent Topology** (`/topology`) and use the **Replay Breach** scrubber to step through events `1..N` and inspect causal vs. repaired edges.
4. Repeat **Compare All 3 Modes** for **Scenario B (Concurrent Resource Exhaustion)** and **Scenario C (Approval Integrity Violation)**.
5. Visit **Incident Explorer** (`/incidents`), **Recovery Center** (`/recovery`), **Policy Studio** (`/policies`), and **Benchmark Lab** (`/benchmarks`).
