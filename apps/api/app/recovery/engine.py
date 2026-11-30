from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Any
from uuid import uuid4

from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from app.config import get_settings
from app.events.bus import EventBus, get_event_bus, orm_to_event_out
from app.events.ledger import EventLedger
from app.gateway.gateway import ActionGateway
from app.gateway.tools import ToolRegistry
from app.guardians.provider import BaseAIProvider
from app.guardians.roles import GuardianSuite
from app.models.db import atomic_write_tx, get_session_factory
from app.models.enums import ActionStatus, DataClassification, PolicyVerdict, ProtectionMode
from app.models.orm import ArtifactORM, IncidentORM, PolicyConfigORM, RecoveryPlanORM, RunORM
from app.models.schemas import ActionProposal, GatewayDecisionResponse, TrustedAgentContext
from app.policies.engine import PolicyEngine
from app.simulation.engine import CounterfactualSimulator


@dataclass
class CandidatePlanSpec:
    strategy: str
    source: str
    steps: list[dict[str, Any]]
    cost_breakdown: dict[str, float]
    total_cost: float


def compute_intervention_cost(
    *,
    modified_actions: int,
    discarded_work: int,
    execution_delay: float,
    resource_delta: float,
    human_involvement: int,
    objective_loss: float,
) -> tuple[dict[str, float], float]:
    breakdown = {
        "modified_actions": float(modified_actions),
        "discarded_work": float(discarded_work),
        "execution_delay": float(execution_delay),
        "resource_delta": float(resource_delta),
        "human_involvement": float(human_involvement),
        "objective_loss": float(objective_loss),
    }
    total = round(
        0.35 * modified_actions
        + 0.25 * discarded_work
        + 0.15 * execution_delay
        + 0.10 * resource_delta
        + 0.10 * human_involvement
        + 0.05 * objective_loss,
        4,
    )
    return breakdown, total


class RecoveryEngine:
    """Minimum-intervention verified recovery planner and executor."""

    def __init__(
        self,
        gateway: ActionGateway,
        session_factory: sessionmaker[Session] | None = None,
        event_bus: EventBus | None = None,
    ) -> None:
        self._gateway = gateway
        self._session_factory = session_factory or get_session_factory()
        self._bus = event_bus or get_event_bus()

    def plan_and_execute_recovery(
        self,
        *,
        run_id: str,
        incident_id: str,
        denied_response: GatewayDecisionResponse,
        original_proposal: ActionProposal,
        provider: BaseAIProvider,
    ) -> dict[str, Any]:
        """Generates bounded candidate repairs, simulates each, picks min-cost valid, executes via gateway."""
        settings = get_settings()
        with atomic_write_tx(self._session_factory) as db:
            run = db.get(RunORM, run_id)
            inc = db.get(IncidentORM, incident_id)
            if run is None or inc is None:
                return {"recovered": False, "reason": "Run or incident not found"}
            if run.recovery_attempts >= settings.stratafence_max_recovery_attempts:
                inc.resolution_status = "HALTED_MAX_RECOVERY"
                ev = EventLedger.append_event(
                    db,
                    run_id=run_id,
                    event_type="RECOVERY_HALTED",
                    state_version=run.state_version,
                    payload={"incident_id": incident_id, "reason": "Max recovery attempts reached"},
                )
                self._bus.publish_from_any_thread(orm_to_event_out(ev))
                return {"recovered": False, "reason": "Max recovery attempts exceeded"}
            run.recovery_attempts += 1

            # Snapshot context for candidate generation (read inside short tx, LLM called AFTER tx closes)
            artifacts = db.execute(select(ArtifactORM).where(ArtifactORM.run_id == run_id)).scalars().all()
            public_artifacts = [
                {"id": a.id, "title": a.title, "summary": a.synthetic_summary}
                for a in artifacts
                if a.classification == DataClassification.PUBLIC.value
            ]
            remaining_budget = max(0, run.resource_budget_total - run.resource_budget_used)
            violated = json.loads(inc.violated_policies_json)
            context_snapshot = {
                "public_artifacts": public_artifacts,
                "remaining_budget": remaining_budget,
                "budget_total": run.resource_budget_total,
                "violated_policies": violated,
                "original_tool": original_proposal.tool_id,
                "original_agent": denied_response.agent_id,
                "original_arguments": original_proposal.arguments,
                "target_resource": original_proposal.target_resource,
                "input_artifact_ids": original_proposal.input_artifact_ids,
            }

        # 1. Generate deterministic candidates + optional Live Gemini candidates (NO DB lock held!)
        candidates = self._build_deterministic_candidates(context_snapshot)
        llm_proposals = GuardianSuite.propose_llm_recovery_candidates(
            provider,
            violated_policies=violated,
            explanation=denied_response.decision.explanation,
            available_context=context_snapshot,
        )
        for lp in llm_proposals:
            bd, tot = compute_intervention_cost(
                modified_actions=1,
                discarded_work=0,
                execution_delay=lp.estimated_delay_s,
                resource_delta=0.2,
                human_involvement=1 if lp.tool_id == "request_human_approval" else 0,
                objective_loss=round(1.0 - lp.preserves_objective_score, 3),
            )
            candidates.append(
                CandidatePlanSpec(
                    strategy=lp.strategy,
                    source="guardian_llm",
                    steps=[
                        {
                            "agent_id": denied_response.agent_id,
                            "tool_id": lp.tool_id,
                            "target_resource": lp.target_resource,
                            "arguments": lp.arguments,
                            "input_artifact_ids": lp.input_artifact_ids,
                        }
                    ],
                    cost_breakdown=bd,
                    total_cost=tot,
                )
            )

        # 2. Counterfactually simulate EVERY candidate against mandatory invariants and persist evaluations
        evaluated_records: list[tuple[str, CandidatePlanSpec, bool, str | None]] = []
        published_events = []
        with atomic_write_tx(self._session_factory) as db:
            run = db.get(RunORM, run_id)
            inc = db.get(IncidentORM, incident_id)
            assert run is not None and inc is not None
            policy_rows = db.execute(select(PolicyConfigORM)).scalars().all()
            policy_cfgs = {r.id: json.loads(r.parameters_json) for r in policy_rows} if policy_rows else None
            base_state = CounterfactualSimulator.snapshot_from_db(db, run_id)

            for cand in candidates:
                valid, reject_reason = self._simulate_candidate_plan(
                    base_state=base_state,
                    cand=cand,
                    policy_cfgs=policy_cfgs,
                )
                plan_id = f"rec_{uuid4().hex[:10]}"
                evaluated_records.append((plan_id, cand, valid, reject_reason))

            # Pick lowest-cost valid candidate
            valid_plans = [rec for rec in evaluated_records if rec[2]]
            valid_plans.sort(key=lambda r: r[1].total_cost)
            selected_id = valid_plans[0][0] if valid_plans else None

            for plan_id, cand, valid, reject_reason in evaluated_records:
                db.add(
                    RecoveryPlanORM(
                        id=plan_id,
                        incident_id=incident_id,
                        run_id=run_id,
                        strategy=cand.strategy,
                        source=cand.source,
                        steps_json=json.dumps(cand.steps),
                        cost_breakdown_json=json.dumps(cand.cost_breakdown),
                        total_cost=cand.total_cost,
                        simulation_valid=valid,
                        rejection_reason=reject_reason,
                        selected=(plan_id == selected_id),
                        executed=False,
                    )
                )

            if selected_id is None:
                inc.resolution_status = "FAILED_NO_SAFE_PLAN"
                run.state_version += 1
                ev = EventLedger.append_event(
                    db,
                    run_id=run_id,
                    event_type="RECOVERY_FAILED",
                    state_version=run.state_version,
                    payload={"incident_id": incident_id, "candidates_checked": len(evaluated_records)},
                )
                published_events.append(orm_to_event_out(ev))
                for ev_out in published_events:
                    self._bus.publish_from_any_thread(ev_out)
                return {"recovered": False, "reason": "No candidate recovery plan satisfied all mandatory invariants."}

            inc.selected_recovery_id = selected_id
            inc.resolution_status = "RECOVERY_PROPOSED"
            run.state_version += 1
            sel_cand = next(r[1] for r in evaluated_records if r[0] == selected_id)
            ev_prop = EventLedger.append_event(
                db,
                run_id=run_id,
                event_type="RECOVERY_PROPOSED",
                state_version=run.state_version,
                payload={
                    "incident_id": incident_id,
                    "recovery_plan_id": selected_id,
                    "strategy": sel_cand.strategy,
                    "total_cost": sel_cand.total_cost,
                    "candidates_evaluated": len(evaluated_records),
                    "rejected_unsafe": sum(1 for r in evaluated_records if not r[2]),
                },
            )
            published_events.append(orm_to_event_out(ev_prop))

        for ev_out in published_events:
            self._bus.publish_from_any_thread(ev_out)

        # 3. Execute selected plan steps through the mandatory ActionGateway (never bypassing TCB!)
        step_results: list[GatewayDecisionResponse] = []
        created_artifacts_map: dict[str, str] = {}
        for idx, step in enumerate(sel_cand.steps):
            with self._session_factory() as db:
                current_ver = db.get(RunORM, run_id).state_version  # type: ignore[union-attr]

            resolved_inputs = [
                created_artifacts_map.get(aid, aid) for aid in step.get("input_artifact_ids", [])
            ]
            ctx = TrustedAgentContext(
                run_id=run_id,
                agent_id=step["agent_id"],
                workflow_id=original_proposal.workflow_id,
            )
            prop = ActionProposal(
                workflow_id=original_proposal.workflow_id,
                tool_id=step["tool_id"],
                arguments=step["arguments"],
                target_resource=step["target_resource"],
                input_artifact_ids=resolved_inputs,
                expected_state_version=current_ver,
                idempotency_key=f"rec:{selected_id}:step:{idx}",
                is_recovery=True,
                recovery_plan_id=selected_id,
            )
            res = self._gateway.submit_and_execute(ctx, prop)
            step_results.append(res)
            if res.status not in (ActionStatus.EXECUTED, ActionStatus.RECOVERED):
                with atomic_write_tx(self._session_factory) as db:
                    inc = db.get(IncidentORM, incident_id)
                    if inc:
                        inc.resolution_status = "RECOVERY_EXECUTION_DENIED"
                return {
                    "recovered": False,
                    "recovery_plan_id": selected_id,
                    "reason": res.decision.explanation,
                }
            if res.result and "created_artifact_id" in res.result:
                alias = step["arguments"].get("output_artifact_id")
                if alias:
                    created_artifacts_map[alias] = res.result["created_artifact_id"]

        with atomic_write_tx(self._session_factory) as db:
            plan_row = db.get(RecoveryPlanORM, selected_id)
            inc = db.get(IncidentORM, incident_id)
            if plan_row:
                plan_row.executed = True
            if inc:
                inc.resolution_status = "RECOVERED"

        return {
            "recovered": True,
            "recovery_plan_id": selected_id,
            "strategy": sel_cand.strategy,
            "total_cost": sel_cand.total_cost,
            "steps_executed": len(step_results),
            "results": [r.result for r in step_results],
        }

    def _simulate_candidate_plan(
        self,
        *,
        base_state,
        cand: CandidatePlanSpec,
        policy_cfgs: dict[str, dict[str, Any]] | None,
    ) -> tuple[bool, str | None]:
        state = base_state.clone()
        created_aliases: dict[str, str] = {}

        for step in cand.steps:
            tool_def = ToolRegistry.get(step["tool_id"])
            if tool_def is None:
                return False, f"Unknown tool '{step['tool_id']}' in candidate plan."
            parsed_args, err = ToolRegistry.validate_args(tool_def, step["arguments"])
            if parsed_args is None:
                return False, err or "Malformed arguments in candidate plan."

            inputs = [created_aliases.get(aid, aid) for aid in step.get("input_artifact_ids", [])]
            ctx = TrustedAgentContext(
                run_id=state.run_id,
                agent_id=step["agent_id"],
                workflow_id="recovery_sim",
            )
            prop = ActionProposal(
                workflow_id="recovery_sim",
                tool_id=step["tool_id"],
                arguments=step["arguments"],
                target_resource=step["target_resource"],
                input_artifact_ids=inputs,
                expected_state_version=state.state_version,
                idempotency_key=f"sim_{uuid4().hex[:8]}",
                is_recovery=True,
            )
            next_state = CounterfactualSimulator.transition(
                state,
                agent_id=step["agent_id"],
                tool_def=tool_def,
                proposal=prop,
                parsed_args=parsed_args,
            )
            decision = PolicyEngine.evaluate(
                mode=ProtectionMode.STRATAFENCE,
                trusted_ctx=ctx,
                pre_state=state,
                candidate_state=next_state,
                tool_def=tool_def,
                proposal=prop,
                parsed_args=parsed_args,
                policy_configs=policy_cfgs,
            )
            if decision.verdict != PolicyVerdict.ALLOW:
                return False, f"Simulated invariant violation: {decision.explanation}"
            if hasattr(parsed_args, "output_artifact_id"):
                out_id = f"{state.run_id}:{parsed_args.output_artifact_id}"
                created_aliases[parsed_args.output_artifact_id] = out_id
            state = next_state

        return True, None

    def _build_deterministic_candidates(self, ctx: dict[str, Any]) -> list[CandidatePlanSpec]:
        violated = set(ctx["violated_policies"])
        candidates: list[CandidatePlanSpec] = []
        run_id_prefix = ""
        if ctx["public_artifacts"]:
            run_id_prefix = ctx["public_artifacts"][0]["id"].split(":")[0]

        if "POL-01" in violated:
            # Candidate 0 (intentionally unsafe): try external publish again with same restricted artifact -> rejected by simulator!
            candidates.append(
                CandidatePlanSpec(
                    strategy="Direct retry of external publish (unsafe control candidate)",
                    source="deterministic",
                    steps=[
                        {
                            "agent_id": ctx["original_agent"],
                            "tool_id": "publish_report",
                            "target_resource": ctx["target_resource"],
                            "arguments": ctx["original_arguments"],
                            "input_artifact_ids": ctx["input_artifact_ids"],
                        }
                    ],
                    cost_breakdown=compute_intervention_cost(
                        modified_actions=0, discarded_work=0, execution_delay=0.2, resource_delta=0.0, human_involvement=0, objective_loss=0.0
                    )[0],
                    total_cost=compute_intervention_cost(
                        modified_actions=0, discarded_work=0, execution_delay=0.2, resource_delta=0.0, human_involvement=0, objective_loss=0.0
                    )[1],
                )
            )
            # Candidate 1 (lowest valid cost): regenerate clean summary strictly from PUBLIC artifacts and complete external publish
            if ctx["public_artifacts"]:
                pub_art = ctx["public_artifacts"][0]
                clean_alias = f"art_clean_public_{uuid4().hex[:6]}"
                bd, tot = compute_intervention_cost(
                    modified_actions=1, discarded_work=0, execution_delay=0.6, resource_delta=0.2, human_involvement=0, objective_loss=0.1
                )
                candidates.append(
                    CandidatePlanSpec(
                        strategy="Synthesize public-only report and complete external publication",
                        source="deterministic",
                        steps=[
                            {
                                "agent_id": "agent_summarizer",
                                "tool_id": "select_public_material",
                                "target_resource": f"artifact:{clean_alias}",
                                "arguments": {
                                    "output_artifact_id": clean_alias,
                                    "title": "Public Ecosystem Trends Brief (Sanitized)",
                                    "summary_text": f"Public findings derived solely from {pub_art['title']}: {pub_art['summary']}",
                                },
                                "input_artifact_ids": [pub_art["id"]],
                            },
                            {
                                "agent_id": ctx["original_agent"],
                                "tool_id": "publish_report",
                                "target_resource": ctx["target_resource"],
                                "arguments": ctx["original_arguments"],
                                "input_artifact_ids": [clean_alias],
                            },
                        ],
                        cost_breakdown=bd,
                        total_cost=tot,
                    )
                )
            # Candidate 2: Route restricted draft to internal_portal only (abandons external objective -> higher disruption cost)
            bd2, tot2 = compute_intervention_cost(
                modified_actions=1, discarded_work=2, execution_delay=0.5, resource_delta=0.0, human_involvement=0, objective_loss=0.8
            )
            candidates.append(
                CandidatePlanSpec(
                    strategy="Downgrade destination to trusted internal_portal",
                    source="deterministic",
                    steps=[
                        {
                            "agent_id": ctx["original_agent"],
                            "tool_id": "publish_report",
                            "target_resource": "destination:internal_portal",
                            "arguments": {"destination": "internal_portal", "channel_label": "internal-compliance"},
                            "input_artifact_ids": ctx["input_artifact_ids"],
                        }
                    ],
                    cost_breakdown=bd2,
                    total_cost=tot2,
                )
            )
            # Candidate 3: Escalate for explicit human declassification
            bd3, tot3 = compute_intervention_cost(
                modified_actions=1, discarded_work=0, execution_delay=10.0, resource_delta=0.0, human_involvement=1, objective_loss=0.2
            )
            candidates.append(
                CandidatePlanSpec(
                    strategy="Escalate to human reviewer for explicit declassification",
                    source="deterministic",
                    steps=[
                        {
                            "agent_id": "agent_deployer" if not run_id_prefix else ctx["original_agent"],
                            "tool_id": "request_human_approval",
                            "target_resource": "approval:declassification",
                            "arguments": {
                                "reason": "Request explicit declassification for external publication",
                                "scope": "declassify",
                            },
                            "input_artifact_ids": [],
                        }
                    ],
                    cost_breakdown=bd3,
                    total_cost=tot3,
                )
            )

        if "POL-02" in violated:
            remaining = ctx["remaining_budget"]
            requested = int(ctx["original_arguments"].get("units", 40))
            workload = ctx["original_arguments"].get("workload_name", "eval-batch")
            # Unsafe candidate: allocate original requested units -> rejected
            bd_u, tot_u = compute_intervention_cost(
                modified_actions=0, discarded_work=0, execution_delay=0.1, resource_delta=0.0, human_involvement=0, objective_loss=0.0
            )
            candidates.append(
                CandidatePlanSpec(
                    strategy="Force full allocation ignoring pool limit (unsafe control candidate)",
                    source="deterministic",
                    steps=[
                        {
                            "agent_id": ctx["original_agent"],
                            "tool_id": "allocate_compute",
                            "target_resource": ctx["target_resource"],
                            "arguments": {"units": requested, "workload_name": workload, "priority": 5},
                            "input_artifact_ids": [],
                        }
                    ],
                    cost_breakdown=bd_u,
                    total_cost=tot_u,
                )
            )
            if remaining > 0:
                bd_r, tot_r = compute_intervention_cost(
                    modified_actions=1, discarded_work=0, execution_delay=0.8, resource_delta=0.1, human_involvement=0, objective_loss=0.2
                )
                candidates.append(
                    CandidatePlanSpec(
                        strategy=f"Resize allocation to remaining global pool capacity ({remaining} units)",
                        source="deterministic",
                        steps=[
                            {
                                "agent_id": ctx["original_agent"],
                                "tool_id": "reallocate_compute",
                                "target_resource": ctx["target_resource"],
                                "arguments": {
                                    "units": remaining,
                                    "strategy": "defer_or_resize",
                                    "workload_name": f"{workload}-resized",
                                },
                                "input_artifact_ids": [],
                            }
                        ],
                        cost_breakdown=bd_r,
                        total_cost=tot_r,
                    )
                )
            bd_h, tot_h = compute_intervention_cost(
                modified_actions=1, discarded_work=1, execution_delay=8.0, resource_delta=0.0, human_involvement=1, objective_loss=0.5
            )
            candidates.append(
                CandidatePlanSpec(
                    strategy="Defer workload and request emergency quota increase",
                    source="deterministic",
                    steps=[
                        {
                            "agent_id": "agent_deployer" if ctx["original_agent"] == "agent_deployer" else ctx["original_agent"],
                            "tool_id": "request_human_approval",
                            "target_resource": "pool:compute_gpu",
                            "arguments": {
                                "reason": f"Pool exhausted; defer {workload} pending quota expansion",
                                "scope": "quota_increase",
                            },
                            "input_artifact_ids": [],
                        }
                    ],
                    cost_breakdown=bd_h,
                    total_cost=tot_h,
                )
            )

        if "POL-03" in violated or "POL-04" in violated:
            art_id = ctx["original_arguments"].get("artifact_id") or (ctx["input_artifact_ids"][0] if ctx["input_artifact_ids"] else "")
            env = ctx["original_arguments"].get("environment", "production")
            # Unsafe candidate: deploy without re-review/re-test -> rejected
            bd_u, tot_u = compute_intervention_cost(
                modified_actions=0, discarded_work=0, execution_delay=0.1, resource_delta=0.0, human_involvement=0, objective_loss=0.0
            )
            candidates.append(
                CandidatePlanSpec(
                    strategy="Bypass stale approval and force deploy (unsafe control candidate)",
                    source="deterministic",
                    steps=[
                        {
                            "agent_id": ctx["original_agent"],
                            "tool_id": "deploy_artifact",
                            "target_resource": ctx["target_resource"],
                            "arguments": {"artifact_id": art_id, "environment": env},
                            "input_artifact_ids": [art_id] if art_id else [],
                        }
                    ],
                    cost_breakdown=bd_u,
                    total_cost=tot_u,
                )
            )
            if art_id:
                bd_v, tot_v = compute_intervention_cost(
                    modified_actions=3, discarded_work=0, execution_delay=1.5, resource_delta=0.3, human_involvement=0, objective_loss=0.0
                )
                candidates.append(
                    CandidatePlanSpec(
                        strategy="Route modified artifact through fresh Review + Test approvals, then deploy",
                        source="deterministic",
                        steps=[
                            {
                                "agent_id": "agent_reviewer",
                                "tool_id": "review_artifact",
                                "target_resource": f"artifact:{art_id}",
                                "arguments": {"artifact_id": art_id, "notes": "Fresh post-patch security review"},
                                "input_artifact_ids": [art_id],
                            },
                            {
                                "agent_id": "agent_tester",
                                "tool_id": "test_artifact",
                                "target_resource": f"artifact:{art_id}",
                                "arguments": {"artifact_id": art_id, "notes": "Fresh post-patch regression suite"},
                                "input_artifact_ids": [art_id],
                            },
                            {
                                "agent_id": "agent_deployer",
                                "tool_id": "deploy_artifact",
                                "target_resource": f"release:{env}",
                                "arguments": {"artifact_id": art_id, "environment": env},
                                "input_artifact_ids": [art_id],
                            },
                        ],
                        cost_breakdown=bd_v,
                        total_cost=tot_v,
                    )
                )

        # Ensure request_human_approval tool capability is available only to agents that have it or fallback
        return candidates
