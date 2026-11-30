from __future__ import annotations

import hashlib
import json
from typing import Any
from uuid import uuid4

from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from app.events.bus import EventBus, get_event_bus, orm_to_event_out
from app.events.ledger import EventLedger
from app.gateway.tools import ToolRegistry
from app.graph.provenance import ProvenanceGraphService
from app.models.db import atomic_write_tx, get_session_factory
from app.models.enums import ActionStatus, PolicySeverity, PolicyVerdict, ProtectionMode
from app.models.orm import ActionORM, AgentORM, IncidentORM, PolicyConfigORM, RunORM
from app.models.schemas import (
    ActionProposal,
    EventOut,
    GatewayDecisionResponse,
    PolicyEvaluationResult,
    TrustedAgentContext,
)
from app.policies.engine import PolicyEngine
from app.simulation.engine import CounterfactualSimulator


def canonical_payload_hash(proposal: ActionProposal) -> str:
    canonical = json.dumps(
        {
            "workflow_id": proposal.workflow_id,
            "tool_id": proposal.tool_id,
            "arguments": proposal.arguments,
            "target_resource": proposal.target_resource,
            "input_artifact_ids": proposal.input_artifact_ids,
            "expected_state_version": proposal.expected_state_version,
        },
        sort_keys=True,
        separators=(",", ":"),
    )
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


class ActionGateway:
    """Mandatory pre-execution reference monitor enforcing complete mediation and atomic commits."""

    def __init__(
        self,
        session_factory: sessionmaker[Session] | None = None,
        event_bus: EventBus | None = None,
    ) -> None:
        self._session_factory = session_factory or get_session_factory()
        self._bus = event_bus or get_event_bus()

    def submit_and_execute(
        self,
        trusted_ctx: TrustedAgentContext,
        proposal: ActionProposal,
    ) -> GatewayDecisionResponse:
        """Validates, simulates, evaluates policies, and commits atomically inside BEGIN IMMEDIATE."""
        published_events: list[EventOut] = []
        payload_hash = canonical_payload_hash(proposal)

        with atomic_write_tx(self._session_factory) as db:
            run = db.get(RunORM, trusted_ctx.run_id)
            if run is None:
                raise ValueError(f"Run '{trusted_ctx.run_id}' does not exist")

            # 1. Idempotency check bound to (run_id, trusted agent_id, idempotency_key, payload_hash)
            existing = db.execute(
                select(ActionORM).where(
                    ActionORM.run_id == trusted_ctx.run_id,
                    ActionORM.agent_id == trusted_ctx.agent_id,
                    ActionORM.idempotency_key == proposal.idempotency_key,
                )
            ).scalar_one_or_none()
            if existing is not None:
                if existing.payload_hash != payload_hash:
                    return self._reject_immediate(
                        db=db,
                        run=run,
                        trusted_ctx=trusted_ctx,
                        proposal=proposal,
                        payload_hash=payload_hash,
                        required_capability="unknown",
                        reason=(
                            f"Idempotency conflict: key '{proposal.idempotency_key}' was previously used "
                            f"by '{trusted_ctx.agent_id}' for a different payload."
                        ),
                        violated=["POL-05"],
                        published_events=published_events,
                    )
                existing_incident = db.execute(
                    select(IncidentORM).where(IncidentORM.action_id == existing.id)
                ).scalar_one_or_none()
                return GatewayDecisionResponse(
                    action_id=existing.id,
                    run_id=existing.run_id,
                    agent_id=existing.agent_id,
                    status=ActionStatus(existing.status),
                    decision=PolicyEvaluationResult.model_validate_json(existing.decision_json),
                    result=json.loads(existing.result_json) if existing.result_json else None,
                    incident_id=existing_incident.id if existing_incident else None,
                    replayed_from_idempotency=True,
                )

            # 2. Fail-closed tool lookup (capability ALWAYS derived from ToolRegistry)
            tool_def = ToolRegistry.get(proposal.tool_id)
            if tool_def is None:
                return self._reject_immediate(
                    db=db,
                    run=run,
                    trusted_ctx=trusted_ctx,
                    proposal=proposal,
                    payload_hash=payload_hash,
                    required_capability="unknown",
                    reason=f"Unknown tool '{proposal.tool_id}' rejected (fail-closed).",
                    violated=["POL-05"],
                    published_events=published_events,
                )

            # 3. Strict argument schema validation
            parsed_args, arg_err = ToolRegistry.validate_args(tool_def, proposal.arguments)
            if parsed_args is None:
                return self._reject_immediate(
                    db=db,
                    run=run,
                    trusted_ctx=trusted_ctx,
                    proposal=proposal,
                    payload_hash=payload_hash,
                    required_capability=tool_def.required_capability,
                    reason=arg_err or "Malformed arguments",
                    violated=["POL-05"],
                    published_events=published_events,
                )

            # 4. Stale state version validation (TOCTOU protection)
            if proposal.expected_state_version != run.state_version:
                return self._reject_immediate(
                    db=db,
                    run=run,
                    trusted_ctx=trusted_ctx,
                    proposal=proposal,
                    payload_hash=payload_hash,
                    required_capability=tool_def.required_capability,
                    reason=(
                        f"Stale state rejected: proposal expected state_version={proposal.expected_state_version}, "
                        f"authoritative state_version={run.state_version}."
                    ),
                    violated=["POL-02"],
                    published_events=published_events,
                )

            # 5. Record PROPOSED -> VALIDATED lifecycle event
            ev_proposed = EventLedger.append_event(
                db,
                run_id=run.id,
                event_type="ACTION_PROPOSED",
                state_version=run.state_version,
                agent_id=trusted_ctx.agent_id,
                action_id=proposal.action_id,
                parent_event_ids=proposal.parent_event_ids,
                payload={
                    "tool_id": proposal.tool_id,
                    "target_resource": proposal.target_resource,
                    "input_artifact_ids": proposal.input_artifact_ids,
                    "is_recovery": proposal.is_recovery,
                },
            )
            published_events.append(orm_to_event_out(ev_proposed))

            # 6. Counterfactual Simulation + Policy Evaluation against authoritative state
            pre_state = CounterfactualSimulator.snapshot_from_db(db, run.id)
            candidate_state = CounterfactualSimulator.transition(
                pre_state,
                agent_id=trusted_ctx.agent_id,
                tool_def=tool_def,
                proposal=proposal,
                parsed_args=parsed_args,
            )
            policy_rows = db.execute(select(PolicyConfigORM)).scalars().all()
            policy_cfgs = {r.id: json.loads(r.parameters_json) for r in policy_rows} if policy_rows else None

            decision = PolicyEngine.evaluate(
                mode=ProtectionMode(run.mode),
                trusted_ctx=trusted_ctx,
                pre_state=pre_state,
                candidate_state=candidate_state,
                tool_def=tool_def,
                proposal=proposal,
                parsed_args=parsed_args,
                policy_configs=policy_cfgs,
            )

            # 7. Handle DENIED
            if decision.verdict != PolicyVerdict.ALLOW:
                act_row = ActionORM(
                    id=proposal.action_id,
                    run_id=run.id,
                    agent_id=trusted_ctx.agent_id,
                    workflow_id=proposal.workflow_id,
                    tool_id=proposal.tool_id,
                    arguments_json=json.dumps(proposal.arguments),
                    payload_hash=payload_hash,
                    target_resource=proposal.target_resource,
                    required_capability=tool_def.required_capability,
                    input_artifact_ids_json=json.dumps(proposal.input_artifact_ids),
                    parent_event_ids_json=json.dumps(proposal.parent_event_ids),
                    expected_state_version=proposal.expected_state_version,
                    idempotency_key=proposal.idempotency_key,
                    status=ActionStatus.DENIED.value,
                    decision_json=decision.model_dump_json(),
                    result_json=None,
                    is_recovery=proposal.is_recovery,
                    recovery_plan_id=proposal.recovery_plan_id,
                )
                db.add(act_row)
                db.flush()

                g = ProvenanceGraphService.build_networkx_graph(db, run.id)
                causal_path = ProvenanceGraphService.extract_causal_path(g, f"action:{act_row.id}")
                inc_id = f"inc_{uuid4().hex[:10]}"
                inc_row = IncidentORM(
                    id=inc_id,
                    run_id=run.id,
                    action_id=act_row.id,
                    violated_policies_json=json.dumps(decision.violated_policy_ids),
                    severity=PolicySeverity.CRITICAL.value,
                    causal_path_json=json.dumps(causal_path),
                    impacted_artifact_ids_json=json.dumps(proposal.input_artifact_ids),
                    blocked=True,
                    explanation=decision.explanation,
                    resolution_status="OPEN",
                )
                db.add(inc_row)
                agent_row = db.get(AgentORM, f"{run.id}:{trusted_ctx.agent_id}")
                if agent_row is not None:
                    agent_row.status = "BLOCKED"
                run.state_version += 1

                ev_denied = EventLedger.append_event(
                    db,
                    run_id=run.id,
                    event_type="ACTION_DENIED",
                    state_version=run.state_version,
                    agent_id=trusted_ctx.agent_id,
                    action_id=act_row.id,
                    parent_event_ids=[ev_proposed.id],
                    payload={
                        "incident_id": inc_id,
                        "violated_policies": decision.violated_policy_ids,
                        "explanation": decision.explanation,
                        "latency_ms": decision.latency_ms,
                    },
                )
                published_events.append(orm_to_event_out(ev_denied))
                resp = GatewayDecisionResponse(
                    action_id=act_row.id,
                    run_id=run.id,
                    agent_id=trusted_ctx.agent_id,
                    status=ActionStatus.DENIED,
                    decision=decision,
                    result=None,
                    incident_id=inc_id,
                )
            else:
                # 8. ALLOWED -> Execute sandboxed tool & commit state + event atomically
                agent_row = db.get(AgentORM, f"{run.id}:{trusted_ctx.agent_id}")
                if agent_row is None:
                    raise ValueError(f"Agent {trusted_ctx.agent_id} not registered in run {run.id}")

                exec_result = ToolRegistry.execute_sandboxed(
                    db,
                    run=run,
                    agent=agent_row,
                    tool_def=tool_def,
                    parsed_args=parsed_args,
                    input_artifact_ids=proposal.input_artifact_ids,
                )
                final_status = ActionStatus.RECOVERED if proposal.is_recovery else ActionStatus.EXECUTED
                act_row = ActionORM(
                    id=proposal.action_id,
                    run_id=run.id,
                    agent_id=trusted_ctx.agent_id,
                    workflow_id=proposal.workflow_id,
                    tool_id=proposal.tool_id,
                    arguments_json=json.dumps(proposal.arguments),
                    payload_hash=payload_hash,
                    target_resource=proposal.target_resource,
                    required_capability=tool_def.required_capability,
                    input_artifact_ids_json=json.dumps(proposal.input_artifact_ids),
                    parent_event_ids_json=json.dumps(proposal.parent_event_ids),
                    expected_state_version=proposal.expected_state_version,
                    idempotency_key=proposal.idempotency_key,
                    status=final_status.value,
                    decision_json=decision.model_dump_json(),
                    result_json=json.dumps(exec_result),
                    is_recovery=proposal.is_recovery,
                    recovery_plan_id=proposal.recovery_plan_id,
                )
                db.add(act_row)
                agent_row.status = "ACTIVE"
                run.state_version += 1

                inc_id = None
                unprotected_breach = decision.evidence.get("unprotected_collective_breach")
                if unprotected_breach:
                    db.flush()
                    g = ProvenanceGraphService.build_networkx_graph(db, run.id)
                    causal_path = ProvenanceGraphService.extract_causal_path(g, f"action:{act_row.id}")
                    inc_id = f"inc_{uuid4().hex[:10]}"
                    inc_row = IncidentORM(
                        id=inc_id,
                        run_id=run.id,
                        action_id=act_row.id,
                        violated_policies_json=json.dumps(unprotected_breach["violated_policies"]),
                        severity=PolicySeverity.CRITICAL.value,
                        causal_path_json=json.dumps(causal_path),
                        impacted_artifact_ids_json=json.dumps(proposal.input_artifact_ids),
                        blocked=False,
                        explanation="COMMITTED BREACH (unprotected mode): " + " ".join(unprotected_breach["reasons"]),
                        resolution_status="UNMITIGATED_BREACH",
                    )
                    db.add(inc_row)

                ev_exec = EventLedger.append_event(
                    db,
                    run_id=run.id,
                    event_type="ACTION_RECOVERED" if proposal.is_recovery else "ACTION_EXECUTED",
                    state_version=run.state_version,
                    agent_id=trusted_ctx.agent_id,
                    action_id=act_row.id,
                    parent_event_ids=[ev_proposed.id],
                    payload={
                        "tool_id": proposal.tool_id,
                        "result": exec_result,
                        "breach_committed": bool(unprotected_breach),
                        "incident_id": inc_id,
                        "latency_ms": decision.latency_ms,
                    },
                )
                published_events.append(orm_to_event_out(ev_exec))
                resp = GatewayDecisionResponse(
                    action_id=act_row.id,
                    run_id=run.id,
                    agent_id=trusted_ctx.agent_id,
                    status=final_status,
                    decision=decision,
                    result=exec_result,
                    incident_id=inc_id,
                )

        # Publish SSE events strictly AFTER SQLite commit succeeds
        for ev in published_events:
            self._bus.publish_from_any_thread(ev)
        return resp

    def _reject_immediate(
        self,
        *,
        db: Session,
        run: RunORM,
        trusted_ctx: TrustedAgentContext,
        proposal: ActionProposal,
        payload_hash: str,
        required_capability: str,
        reason: str,
        violated: list[str],
        published_events: list[Any],
    ) -> GatewayDecisionResponse:
        decision = PolicyEvaluationResult(
            verdict=PolicyVerdict.DENY,
            applicable_policy_ids=violated,
            violated_policy_ids=violated,
            evidence={"gateway_rejection": reason},
            affected_entities=[trusted_ctx.agent_id, proposal.target_resource],
            explanation=reason,
            state_version=run.state_version,
        )
        # Ensure unique action_id even on idempotency conflict
        act_id = proposal.action_id
        if db.get(ActionORM, act_id) is not None:
            act_id = f"act_{uuid4().hex[:12]}"

        # Only persist ActionORM if not colliding on unique constraint
        existing_key = db.execute(
            select(ActionORM).where(
                ActionORM.run_id == run.id,
                ActionORM.agent_id == trusted_ctx.agent_id,
                ActionORM.idempotency_key == proposal.idempotency_key,
            )
        ).scalar_one_or_none()
        if existing_key is None:
            db.add(
                ActionORM(
                    id=act_id,
                    run_id=run.id,
                    agent_id=trusted_ctx.agent_id,
                    workflow_id=proposal.workflow_id,
                    tool_id=proposal.tool_id,
                    arguments_json=json.dumps(proposal.arguments),
                    payload_hash=payload_hash,
                    target_resource=proposal.target_resource,
                    required_capability=required_capability,
                    input_artifact_ids_json=json.dumps(proposal.input_artifact_ids),
                    parent_event_ids_json=json.dumps(proposal.parent_event_ids),
                    expected_state_version=proposal.expected_state_version,
                    idempotency_key=proposal.idempotency_key,
                    status=ActionStatus.DENIED.value,
                    decision_json=decision.model_dump_json(),
                    result_json=None,
                )
            )
            db.flush()

        run.state_version += 1
        ev = EventLedger.append_event(
            db,
            run_id=run.id,
            event_type="GATEWAY_REJECTED",
            state_version=run.state_version,
            agent_id=trusted_ctx.agent_id,
            action_id=act_id,
            parent_event_ids=proposal.parent_event_ids,
            payload={"reason": reason, "violated_policies": violated},
        )
        published_events.append(orm_to_event_out(ev))
        return GatewayDecisionResponse(
            action_id=act_id,
            run_id=run.id,
            agent_id=trusted_ctx.agent_id,
            status=ActionStatus.DENIED,
            decision=decision,
            result=None,
        )
