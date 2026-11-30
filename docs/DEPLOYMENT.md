# StrataFence — Deployment & Reproducibility

## 1. Docker Compose (Recommended — Zero Hardcoded `localhost`)
```powershell
copy .env.example .env
docker compose up --build
```
- **Frontend UI:** `http://localhost:3000` (override via `WEB_PORT=3001` if port `3000` is occupied)
- **Backend API & OpenAPI Docs:** `http://localhost:8000/docs`
- **Remote / LAN / Proxy Networking:** By default (`NEXT_PUBLIC_API_URL=proxy`), the Next.js frontend routes all browser API and SSE requests through its runtime `/api/backend/[...path]` App Router proxy to `STRATAFENCE_INTERNAL_API_URL` (set to `http://api:8000` inside `docker-compose.yml`). Visitors from any host or remote URL communicate over the frontend's origin with zero hardcoded `localhost` calls.
- **Persistent Volume:** SQLite WAL database is persisted in Docker volume `stratafence_data:/app/data`.

## 2. Native Windows Development Workflow
Backend (Python 3.12 via `uv`):
```powershell
cd apps/api
uv sync --extra dev
.\.venv\Scripts\uvicorn.exe app.main:app --reload --port 8000
```

Frontend (Node 24 / npm):
```powershell
cd apps/web
npm install
$env:STRATAFENCE_INTERNAL_API_URL="http://127.0.0.1:8000"
npm run dev -- --port 3000
```

## 3. Public Cloud Deployment Readiness & Secure Admin Setup (No Paid Provisioning Performed)
Both `apps/api/Dockerfile` (non-root `stratafence`, Python 3.12) and `apps/web/Dockerfile` (non-root `nextjs`, Next.js standalone) are ready for Render, Fly.io, Railway, or Google Cloud Run:
- **Public Demo Default (Recommended for Open Hackathon Links):** Leave `STRATAFENCE_ENABLE_ADMIN_ENDPOINTS=false` and `STRATAFENCE_ALLOW_PUBLIC_LIVE_AI=false`. Visitors can run all 3 offline scenarios, inspect topology/replay/incidents/recoveries, and view policies/benchmarks read-only without exposing policy mutation, benchmark triggers, or Gemini API spend.
- **Operator-Enabled Production:** Set `STRATAFENCE_ENV=production`, `STRATAFENCE_ENABLE_ADMIN_ENDPOINTS=true`, and generate a `>=24`-character random `STRATAFENCE_ADMIN_TOKEN` (`python -c "import secrets; print(secrets.token_urlsafe(32))"`). Startup fails closed if `STRATAFENCE_ADMIN_TOKEN` is missing, weak, or a known placeholder.
- **Local Operator Setup Helper:** Run `python scripts/generate_local_env.py` to create a gitignored `.env` with a fresh random local admin token.
- **Frontend Service (`apps/web/Dockerfile`):** Set `NEXT_PUBLIC_API_URL=proxy` and runtime `STRATAFENCE_INTERNAL_API_URL=https://<your-api-internal-or-public-url>`.
- **SQLite Persistence Limitation:** Single-writer SQLite WAL assumes a single backend replica with an attached persistent volume (`/app/data`); horizontal multi-replica scaling requires migrating to PostgreSQL with `SERIALIZABLE` / advisory locking.

## 4. Enabling Optional Live Gemini Mode
Set `STRATAFENCE_AI_MODE=live` and `GEMINI_API_KEY=<your-key>` in `.env` (never commit `.env`), or select **Live Gemini** in the Security Playground UI when the backend is configured with a key.
