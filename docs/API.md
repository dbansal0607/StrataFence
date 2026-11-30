# StrataFence — REST & SSE API Reference (`/api/v1`)

Interactive OpenAPI docs are available at `http://localhost:8000/docs` in development mode.

| Endpoint | Auth | Description |
| :--- | :--- | :--- |
| `GET /health`, `GET /ready` | Public | Liveness and SQLite readiness probes |
| `GET /api/v1/overview` | Public | Command Center KPIs & recent activity from DB |
| `GET /api/v1/agents` | Public | Registered worker & guardian agent specs |
| `GET /api/v1/scenarios` | Public | Metadata & parameter schemas for Scenarios A, B, C |
| `POST /api/v1/runs` | Public (demo) | Launch scenario run (`?sync=true` optional) |
| `GET /api/v1/runs`, `GET /api/v1/runs/{id}` | Public | List runs or inspect run status and metrics |
| `POST /api/v1/runs/{id}/cancel` | Public | Cooperatively cancel an active run |
| `GET /api/v1/runs/{id}/events` | Public | SSE stream (`Last-Event-ID` / `after_seq` replay) or `?format=json` |
| `GET /api/v1/runs/{id}/events/verify` | Public | Verify SHA-256 audit ledger hash chain |
| `GET /api/v1/runs/{id}/graph` | Public | NetworkX provenance & causal/repaired graph JSON |
| `GET /api/v1/runs/{id}/incidents` | Public | List incidents for a run |
| `GET /api/v1/incidents/{id}` | Public | Detailed incident with causal chain |
| `GET /api/v1/incidents/{id}/recovery` | Public | All simulated candidate recovery plans & costs |
| `GET /api/v1/policies` | Public | Inspect global typed policy configurations |
| `PATCH /api/v1/policies/{id}` | `X-StrataFence-Admin-Token` | Toggle or update typed policy parameters |
| `GET /api/v1/benchmarks` | Public | Fetch latest measured benchmark report |
| `POST /api/v1/benchmarks/run` | `X-StrataFence-Admin-Token` | Execute 60-case benchmark suite |
| `POST /api/v1/sdk/sessions`, `POST /api/v1/sdk/execute` | `X-StrataFence-Admin-Token` | External Python SDK protected execution gateway |
