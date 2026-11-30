# StrataFence — Testing & Verification Guide

## Backend Test Suite (`apps/api/tests/`)

- `test_kernel_core.py`: Taint persistence across derivation, public transfer allowance, fail-closed unknown tools/malformed args/spoofed identities, idempotency replay & conflict rejection, pure counterfactual simulation (zero DB mutation on failure), SHA-256 hash-chain tamper detection, run isolation, and Hypothesis property test for conservative lattice monotonicity.
- `test_scenarios_and_concurrency.py`: Scenarios A, B, and C across all three protection modes, simultaneous `ThreadPoolExecutor` race on shared compute budget (`expected_state_version=0`), LLM outage/failure resilience, mocked Live Gemini autonomous proposal enforcement, and FastAPI REST checks.
- `test_security_hardening.py`: Production startup rejection of missing/weak/placeholder admin tokens, `STRATAFENCE_ENABLE_ADMIN_ENDPOINTS=false` fail-closed public demo checks, invalid/placeholder token rejection (`401`/`503`), cross-run SDK artifact rejection (`403`), public Live Gemini restriction (`403`), per-IP rate limiting (`429`), and secret non-disclosure in `/api/v1/overview`.
- `test_sse_and_sdk_api.py`: Operator-authorized policy `PATCH`, SDK session & execution gateway flow, and JSON event replay.
- `test_benchmark_suite.py`: End-to-end validation of the 60-case seeded benchmark against engineering targets.

Run locally on Windows (from `apps/api/`):
```powershell
uv run ruff check app tests
uv run mypy app
uv run python -m pytest -v
```

## Frontend & Browser Verification (`apps/web/` & Playwright)
```powershell
cd apps/web
npm run lint
npm run build
```
End-to-end Playwright audit (against running Docker or local server):
```powershell
apps\api\.venv\Scripts\python.exe scripts\e2e_playwright_audit.py http://127.0.0.1:3002
```
