# StrataFence — Deployment & Reproducibility

## 1. Docker Compose (Recommended)
```powershell
copy .env.example .env
docker compose up --build
```
- Frontend: `http://localhost:3000` (override via `WEB_PORT=3001` if port `3000` is already in use)
- Backend API & OpenAPI Docs: `http://localhost:8000` (`http://localhost:8000/docs`)
- Persistent SQLite database stored in Docker named volume `stratafence_data`.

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
npm run dev -- --port 3000
```

## 3. Enabling Optional Live Gemini Mode
Set `STRATAFENCE_AI_MODE=live` and `GEMINI_API_KEY=<your-key>` in `.env` (never commit `.env`), or select **Live Gemini** in the Security Playground UI when the backend is configured with a key.
