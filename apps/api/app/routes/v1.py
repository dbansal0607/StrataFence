from __future__ import annotations

import asyncio
import json
import secrets
from typing import Any

from fastapi import APIRouter, BackgroundTasks, Depends, Header, HTTPException, Query, Request, status
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
from sqlalchemy import desc, select

from app.agents.registry import DEFAULT_AGENT_CATALOG, AgentRegistry
from app.config import get_settings
from app.events.bus import get_event_bus, orm_to_event_out
from app.events.ledger import ChainVerificationResult, EventLedger
from app.gateway.gateway import ActionGateway
from app.graph.provenance import ProvenanceGraphService
from app.models.db import atomic_write_tx, get_session_factory, read_session
from app.models.enums import (
    AIMode,
    PolicySeverity,
    ProtectionMode,
    RunStatus,
)
from app.models.orm import (
    ActionORM,
    ArtifactORM,
    BenchmarkRunORM,
    EventORM,
    IncidentORM,
    PolicyConfigORM,
    RecoveryPlanORM,
    RunORM,
)
from app.models.schemas import (
    ActionProposal,
    AgentSpec,
    CreateRunRequest,
    GatewayDecisionResponse,
    IncidentOut,
    PolicyConfigOut,
    ProvenanceGraphOut,
    RecoveryPlanOut,
    RunSummaryOut,
    TrustedAgentContext,
)
from app.policies.engine import PolicyEngine
from app.scenarios.definitions import SCENARIO_CATALOG, ScenarioMetadata
from app.scenarios.runner import ScenarioRunner

router = APIRouter(prefix="/api/v1", tags=["v1"])


def require_admin_token(x_stratafence_admin_token: str | None = Header(default=None)) -> None:
    expected = get_settings().stratafence_admin_token
    if not x_stratafence_admin_token or not secrets.compare_digest(x_stratafence_admin_token, expected):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail={"code": "UNAUTHORIZED_OPERATOR", "message": "Valid X-StrataFence-Admin-Token required."},
        )


def _run_orm_to_summary(row: RunORM) -> RunSummaryOut:
    return RunSummaryOut(
        id=row.id,
        scenario_id=row.scenario_id,
        mode=ProtectionMode(row.mode),
        ai_mode=AIMode(row.ai_mode),
        status=RunStatus(row.status),
        seed=row.seed,
        state_version=row.state_version,
        resource_budget_total=row.resource_budget_total,
        resource_budget_used=row.resource_budget_used,
        config=json.loads(row.config_json),
        metrics=json.loads(row.metrics_json),
        created_at=row.created_at,
        completed_at=row.completed_at,
    )


def _incident_orm_to_out(row: IncidentORM) -> IncidentOut:
    return IncidentOut(
        id=row.id,
        run_id=row.run_id,
        action_id=row.action_id,
        violated_policies=json.loads(row.violated_policies_json),
        severity=PolicySeverity(row.severity),
        causal_path=json.loads(row.causal_path_json),
        impacted_artifact_ids=json.loads(row.impacted_artifact_ids_json),
        blocked=row.blocked,
        explanation=row.explanation,
        resolution_status=row.resolution_status,
        selected_recovery_id=row.selected_recovery_id,
        created_at=row.created_at,
    )


def _recovery_orm_to_out(row: RecoveryPlanORM) -> RecoveryPlanOut:
    return RecoveryPlanOut(
        id=row.id,
        incident_id=row.incident_id,
        run_id=row.run_id,
        strategy=row.strategy,
        source=row.source,
        steps=json.loads(row.steps_json),
        cost_breakdown=json.loads(row.cost_breakdown_json),
        total_cost=row.total_cost,
        simulation_valid=row.simulation_valid,
        rejection_reason=row.rejection_reason,
        selected=row.selected,
        executed=row.executed,
        created_at=row.created_at,
    )


@router.get("/overview")
def get_overview() -> dict[str, Any]:
    with read_session() as db:
        runs = db.execute(select(RunORM).order_by(desc(RunORM.created_at))).scalars().all()
        actions = db.execute(select(ActionORM)).scalars().all()
        incidents = db.execute(select(IncidentORM)).scalars().all()
        recent_events = db.execute(select(EventORM).order_by(desc(EventORM.seq)).limit(25)).scalars().all()

        prevented = sum(1 for i in incidents if i.blocked)
        breaches = sum(1 for i in incidents if not i.blocked)
        recovered = sum(1 for i in incidents if i.resolution_status == "RECOVERED")
        active_runs = sum(1 for r in runs if r.status in ("PENDING", "RUNNING"))

        latencies = [
            json.loads(a.decision_json).get("latency_ms", 0.0)
            for a in actions
            if a.decision_json and a.decision_json != "{}"
        ]
        avg_latency = round(sum(latencies) / max(1, len(latencies)), 3)

        # Health score derived strictly from real database state
        total_evals = len(actions)
        health_score = 100
        if incidents:
            breach_penalty = breaches * 15
            unrecovered_penalty = sum(1 for i in incidents if i.blocked and i.resolution_status != "RECOVERED") * 5
            health_score = max(10, min(100, 100 - breach_penalty - unrecovered_penalty))

        return {
            "health_score": health_score,
            "active_agents": len(DEFAULT_AGENT_CATALOG),
            "running_workflows": active_runs,
            "total_runs": len(runs),
            "policy_evaluations": total_evals,
            "prevented_violations": prevented,
            "committed_breaches": breaches,
            "recoveries_succeeded": recovered,
            "avg_policy_latency_ms": avg_latency,
            "ai_mode_default": get_settings().stratafence_ai_mode,
            "gemini_configured": bool(get_settings().gemini_api_key.strip()),
            "recent_runs": [_run_orm_to_summary(r).model_dump() for r in runs[:8]],
            "recent_events": [orm_to_event_out(e).model_dump() for e in recent_events],
        }


@router.get("/agents", response_model=list[AgentSpec])
def list_agents() -> list[AgentSpec]:
    return DEFAULT_AGENT_CATALOG


@router.get("/scenarios", response_model=list[ScenarioMetadata])
def list_scenarios() -> list[ScenarioMetadata]:
    return list(SCENARIO_CATALOG.values())


@router.get("/policies", response_model=list[PolicyConfigOut])
def list_policies() -> list[PolicyConfigOut]:
    with atomic_write_tx() as db:
        return PolicyEngine.ensure_default_policies(db)


class PolicyPatchRequest(BaseModel):
    enabled: bool | None = None
    parameters: dict[str, Any] | None = None


@router.patch("/policies/{policy_id}", response_model=PolicyConfigOut, dependencies=[Depends(require_admin_token)])
def update_policy(policy_id: str, body: PolicyPatchRequest) -> PolicyConfigOut:
    with atomic_write_tx() as db:
        PolicyEngine.ensure_default_policies(db)
        row = db.get(PolicyConfigORM, policy_id)
        if row is None:
            raise HTTPException(status_code=404, detail={"code": "POLICY_NOT_FOUND", "message": f"Policy {policy_id} not found"})
        if body.enabled is not None:
            row.enabled = body.enabled
        if body.parameters is not None:
            current = json.loads(row.parameters_json)
            # Only allow typed primitive overrides for existing keys (never arbitrary scripts)
            for k, v in body.parameters.items():
                if k in current and isinstance(v, (bool, int, float, str, list)):
                    current[k] = v
            row.parameters_json = json.dumps(current)
        db.flush()
        return PolicyConfigOut(
            id=row.id,
            name=row.name,
            description=row.description,
            severity=PolicySeverity(row.severity),
            enforcement_behavior=row.enforcement_behavior,
            parameters=json.loads(row.parameters_json),
            applicable_resources=json.loads(row.applicable_resources_json),
            examples=json.loads(row.examples_json),
            enabled=row.enabled,
        )


def _execute_run_in_background(run_id: str) -> None:
    runner = ScenarioRunner()
    runner.execute_run(run_id)


@router.post("/runs", response_model=RunSummaryOut, status_code=status.HTTP_201_CREATED)
async def create_run(
    req: CreateRunRequest,
    background_tasks: BackgroundTasks,
    sync: bool = Query(default=False),
) -> RunSummaryOut:
    if req.scenario_id not in SCENARIO_CATALOG:
        raise HTTPException(status_code=400, detail={"code": "UNKNOWN_SCENARIO", "message": f"Unknown scenario '{req.scenario_id}'"})
    runner = ScenarioRunner()
    run_id = runner.create_run_record(req)
    if sync:
        await asyncio.to_thread(runner.execute_run, run_id)
    else:
        background_tasks.add_task(_execute_run_in_background, run_id)

    with read_session() as db:
        row = db.get(RunORM, run_id)
        assert row is not None
        return _run_orm_to_summary(row)


@router.get("/runs", response_model=list[RunSummaryOut])
def list_runs(limit: int = Query(default=25, ge=1, le=100)) -> list[RunSummaryOut]:
    with read_session() as db:
        rows = db.execute(select(RunORM).order_by(desc(RunORM.created_at)).limit(limit)).scalars().all()
        return [_run_orm_to_summary(r) for r in rows]


@router.get("/runs/{run_id}", response_model=RunSummaryOut)
def get_run(run_id: str) -> RunSummaryOut:
    with read_session() as db:
        row = db.get(RunORM, run_id)
        if row is None:
            raise HTTPException(status_code=404, detail={"code": "RUN_NOT_FOUND", "message": f"Run {run_id} not found"})
        return _run_orm_to_summary(row)


@router.post("/runs/{run_id}/cancel", response_model=RunSummaryOut)
def cancel_run(run_id: str) -> RunSummaryOut:
    with atomic_write_tx() as db:
        row = db.get(RunORM, run_id)
        if row is None:
            raise HTTPException(status_code=404, detail={"code": "RUN_NOT_FOUND", "message": f"Run {run_id} not found"})
        if row.status in ("PENDING", "RUNNING"):
            row.status = RunStatus.CANCELLED.value
            ev = EventLedger.append_event(
                db, run_id=run_id, event_type="RUN_CANCELLED", state_version=row.state_version, payload={}
            )
            ev_out = orm_to_event_out(ev)
        else:
            ev_out = None
        summary = _run_orm_to_summary(row)
    if ev_out:
        get_event_bus().publish_from_any_thread(ev_out)
        get_event_bus().close_run_from_any_thread(run_id)
    return summary


@router.get("/runs/{run_id}/events")
async def stream_or_list_events(
    run_id: str,
    request: Request,
    after_seq: int = Query(default=0, ge=0),
    format: str = Query(default="sse"),
):
    with read_session() as db:
        run = db.get(RunORM, run_id)
        if run is None:
            raise HTTPException(status_code=404, detail={"code": "RUN_NOT_FOUND", "message": f"Run {run_id} not found"})
        if format == "json":
            rows = db.execute(
                select(EventORM)
                .where(EventORM.run_id == run_id, EventORM.seq > after_seq)
                .order_by(EventORM.seq.asc())
            ).scalars().all()
            return [orm_to_event_out(r).model_dump() for r in rows]

    last_event_id = request.headers.get("last-event-id")
    effective_after = after_seq
    if last_event_id and last_event_id.isdigit():
        effective_after = max(effective_after, int(last_event_id))

    bus = get_event_bus()
    bus.set_loop(asyncio.get_running_loop())

    async def sse_generator():
        async for ev in bus.subscribe_with_replay(
            get_session_factory(),
            run_id=run_id,
            after_seq=effective_after,
            terminal_statuses={"COMPLETED", "BLOCKED", "FAILED", "CANCELLED"},
        ):
            if await request.is_disconnected():
                break
            data = ev.model_dump_json()
            yield f"id: {ev.seq}\nevent: {ev.event_type}\ndata: {data}\n\n"
        yield "event: stream_end\ndata: {}\n\n"

    return StreamingResponse(sse_generator(), media_type="text/event-stream")


@router.get("/runs/{run_id}/events/verify", response_model=ChainVerificationResult)
def verify_run_audit_chain(run_id: str) -> ChainVerificationResult:
    with read_session() as db:
        if db.get(RunORM, run_id) is None:
            raise HTTPException(status_code=404, detail={"code": "RUN_NOT_FOUND", "message": f"Run {run_id} not found"})
        return EventLedger.verify_chain(db, run_id)


@router.get("/runs/{run_id}/graph", response_model=ProvenanceGraphOut)
def get_run_graph(run_id: str) -> ProvenanceGraphOut:
    with read_session() as db:
        if db.get(RunORM, run_id) is None:
            raise HTTPException(status_code=404, detail={"code": "RUN_NOT_FOUND", "message": f"Run {run_id} not found"})
        return ProvenanceGraphService.serialize_for_frontend(db, run_id)


@router.get("/runs/{run_id}/incidents", response_model=list[IncidentOut])
def get_run_incidents(run_id: str) -> list[IncidentOut]:
    with read_session() as db:
        if db.get(RunORM, run_id) is None:
            raise HTTPException(status_code=404, detail={"code": "RUN_NOT_FOUND", "message": f"Run {run_id} not found"})
        rows = db.execute(
            select(IncidentORM).where(IncidentORM.run_id == run_id).order_by(desc(IncidentORM.created_at))
        ).scalars().all()
        return [_incident_orm_to_out(r) for r in rows]


@router.get("/incidents", response_model=list[IncidentOut])
def list_all_incidents(limit: int = Query(default=50, ge=1, le=200)) -> list[IncidentOut]:
    with read_session() as db:
        rows = db.execute(select(IncidentORM).order_by(desc(IncidentORM.created_at)).limit(limit)).scalars().all()
        return [_incident_orm_to_out(r) for r in rows]


@router.get("/incidents/{incident_id}", response_model=IncidentOut)
def get_incident(incident_id: str) -> IncidentOut:
    with read_session() as db:
        row = db.get(IncidentORM, incident_id)
        if row is None:
            raise HTTPException(status_code=404, detail={"code": "INCIDENT_NOT_FOUND", "message": f"Incident {incident_id} not found"})
        return _incident_orm_to_out(row)


@router.get("/incidents/{incident_id}/recovery", response_model=list[RecoveryPlanOut])
def get_incident_recovery(incident_id: str) -> list[RecoveryPlanOut]:
    with read_session() as db:
        if db.get(IncidentORM, incident_id) is None:
            raise HTTPException(status_code=404, detail={"code": "INCIDENT_NOT_FOUND", "message": f"Incident {incident_id} not found"})
        rows = db.execute(
            select(RecoveryPlanORM)
            .where(RecoveryPlanORM.incident_id == incident_id)
            .order_by(RecoveryPlanORM.total_cost.asc())
        ).scalars().all()
        return [_recovery_orm_to_out(r) for r in rows]


@router.get("/recoveries", response_model=list[RecoveryPlanOut])
def list_recoveries(limit: int = Query(default=50, ge=1, le=200)) -> list[RecoveryPlanOut]:
    with read_session() as db:
        rows = db.execute(
            select(RecoveryPlanORM).order_by(desc(RecoveryPlanORM.created_at)).limit(limit)
        ).scalars().all()
        return [_recovery_orm_to_out(r) for r in rows]


@router.get("/benchmarks")
def get_benchmarks() -> dict[str, Any]:
    with read_session() as db:
        latest = db.execute(select(BenchmarkRunORM).order_by(desc(BenchmarkRunORM.created_at)).limit(1)).scalar_one_or_none()
        if latest is None:
            return {"has_results": False, "latest": None, "history": []}
        history = db.execute(select(BenchmarkRunORM).order_by(desc(BenchmarkRunORM.created_at)).limit(5)).scalars().all()
        return {
            "has_results": True,
            "latest": {
                "id": latest.id,
                "created_at": latest.created_at,
                "total_cases": latest.total_cases,
                "environment": json.loads(latest.environment_json),
                "results": json.loads(latest.results_json),
            },
            "history": [
                {
                    "id": h.id,
                    "created_at": h.created_at,
                    "total_cases": h.total_cases,
                }
                for h in history
            ],
        }


@router.post("/benchmarks/run", dependencies=[Depends(require_admin_token)])
async def trigger_benchmark() -> dict[str, Any]:
    from app.services.benchmarks import run_60_case_benchmark

    return await asyncio.to_thread(run_60_case_benchmark)


# ---- Protected Developer Integration SDK Endpoints ----


class SDKSessionRequest(BaseModel):
    budget_total: int = Field(default=100, ge=10, le=1000)
    seed_restricted_doc: bool = True


class SDKExecuteRequest(BaseModel):
    run_id: str
    agent_id: str
    proposal: ActionProposal


@router.post("/sdk/sessions", dependencies=[Depends(require_admin_token)])
def create_sdk_session(body: SDKSessionRequest) -> dict[str, Any]:
    runner = ScenarioRunner()
    run_id = runner.create_run_record(
        CreateRunRequest(
            scenario_id="confidentiality_breach",
            mode=ProtectionMode.STRATAFENCE,
            ai_mode=AIMode.OFFLINE,
            params={"global_pool_total": body.budget_total, "include_public_source": True},
        )
    )
    with read_session() as db:
        run = db.get(RunORM, run_id)
        arts = db.execute(select(ArtifactORM).where(ArtifactORM.run_id == run_id)).scalars().all()
        return {
            "run_id": run_id,
            "state_version": run.state_version if run else 0,
            "seeded_artifacts": [{"id": a.id, "classification": a.classification} for a in arts],
        }


@router.post("/sdk/execute", response_model=GatewayDecisionResponse, dependencies=[Depends(require_admin_token)])
def sdk_execute_proposal(body: SDKExecuteRequest) -> GatewayDecisionResponse:
    with read_session() as db:
        ag = AgentRegistry.get_agent(db, body.run_id, body.agent_id)
        if ag is None:
            raise HTTPException(
                status_code=403,
                detail={"code": "UNREGISTERED_AGENT", "message": f"Agent '{body.agent_id}' is not registered in run '{body.run_id}'."},
            )
    ctx = TrustedAgentContext(
        run_id=body.run_id,
        agent_id=body.agent_id,
        workflow_id=body.proposal.workflow_id,
    )
    return ActionGateway().submit_and_execute(ctx, body.proposal)
