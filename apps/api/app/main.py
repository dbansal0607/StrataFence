from __future__ import annotations

from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy import select, text

from app.config import get_settings
from app.events.ledger import EventLedger
from app.models.db import atomic_write_tx, init_db, read_session
from app.models.enums import RunStatus
from app.models.orm import RunORM, utc_now
from app.policies.engine import PolicyEngine
from app.routes.v1 import router as v1_router


@asynccontextmanager
async def lifespan(_app: FastAPI):
    settings = get_settings()
    settings.validate_security_posture()
    init_db()
    with atomic_write_tx() as db:
        PolicyEngine.ensure_default_policies(db)
        # Mark any orphaned PENDING/RUNNING runs from prior server shutdowns so active count stays accurate
        stale_runs = (
            db.execute(select(RunORM).where(RunORM.status.in_([RunStatus.PENDING.value, RunStatus.RUNNING.value])))
            .scalars()
            .all()
        )
        for run in stale_runs:
            run.status = RunStatus.FAILED.value
            run.completed_at = utc_now()
            EventLedger.append_event(
                db,
                run_id=run.id,
                event_type="RUN_INTERRUPTED",
                state_version=run.state_version,
                payload={"reason": "Marked interrupted on server startup recovery"},
            )
    yield


settings = get_settings()

app = FastAPI(
    title="StrataFence Security Runtime API",
    version="1.0.0",
    description="Deterministic multi-agent security enforcement, counterfactual simulation, and verified recovery.",
    lifespan=lifespan,
    docs_url="/docs" if settings.stratafence_env != "production" else None,
    redoc_url="/redoc" if settings.stratafence_env != "production" else None,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.exception_handler(HTTPException)
async def http_exception_handler(_request: Request, exc: HTTPException):
    detail = exc.detail if isinstance(exc.detail, dict) else {"code": "HTTP_ERROR", "message": str(exc.detail)}
    return JSONResponse(status_code=exc.status_code, content={"error": detail})


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok", "service": "stratafence-api"}


@app.get("/ready")
def ready() -> dict[str, str]:
    with read_session() as db:
        db.execute(text("SELECT 1"))
    return {"status": "ready"}


app.include_router(v1_router)
