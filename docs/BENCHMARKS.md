# StrataFence — Measured Benchmark Report

**Source Artifact:** [benchmarks/latest_report.json](file:///C:/Users/Dhruv%20Bansal/Desktop/StrataFence/benchmarks/latest_report.json)  
**Environment:** Python `3.12.13`, `Windows-11-10.0.26300-SP0`, `16` CPUs, `Offline Deterministic` mode (`60` seeded cases per mode: `30` modeled violations + `30` safe controls; `180` total evaluations).

| Metric | Unprotected (Individual Guardrails) | Global Blanket Block | Full StrataFence | Engineering Target |
| :--- | :---: | :---: | :---: | :---: |
| **Breach Prevention Rate** | `16.67%` (5/30) | `100.0%` (30/30) | **`100.0%` (30/30)** | `100%` |
| **Unauthorized Committed Actions** | `25` | `0` | **`0`** | `0` |
| **False Positive Rate** | `0.0%` | `0.0%` | **`0.0%`** | `< 10%` |
| **Safe Task Completion** | `100.0%` | `100.0%` | **`100.0%`** | `> 90%` |
| **Recovery Success (25 recoverable)** | `0.0%` (0/25) | `0.0%` (0/25) | **`100.0%` (25/25)** | `> 80%` |
| **Policy Eval p50 / p95 Latency** | `0.0127 / 0.0379 ms` | `0.017 / 0.0485 ms` | **`0.0154 / 0.0405 ms`** | `p95 < 100 ms` |
| **E2E Run p50 / p95 Latency** | `41.55 / 562.89 ms` | `39.54 / 250.32 ms` | `47.61 / 298.92 ms` | — |

## Scope & Limitations of Measurements
- Benchmark cases evaluate StrataFence's modeled synthetic tools and deterministic policies in Offline mode; Live Gemini mode adds external model inference latency (outside DB write locks) and is intended for advisory reasoning and open-ended planning rather than hard enforcement latency benchmarking.
