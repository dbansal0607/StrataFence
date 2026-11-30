# StrataFence — Testing & Verification Guide

## Backend Test Suite (`apps/api/tests/`)

- `test_kernel_core.py`: Taint persistence across derivation, public transfer allowance, fail-closed unknown tools/malformed args/spoofed identities, idempotency replay & conflict rejection, pure counterfactual simulation (zero DB mutation on failure), SHA-256 hash-chain tamper detection, run isolation, and Hypothesis property test for conservative lattice monotonicity.
- `test_scenarios_and_concurrency.py`: Scenarios A, B, and C across all three protection modes, simultaneous `ThreadPoolExecutor` race on shared compute budget (`expected_state_version=0`), LLM outage/failure resilience, and FastAPI REST + admin-token authorization checks.
- `test_benchmark_suite.py`: End-to-end validation of the 60-case seeded benchmark against engineering targets.

Run locally on Windows (from `apps/api/`):
```powershell
.\.venv\Scripts\python.exe -m pytest -v
.\.venv\Scripts\ruff.exe check app tests
```

## Frontend Verification (`apps/web/`)
```powershell
npm run lint
npm run build
```
