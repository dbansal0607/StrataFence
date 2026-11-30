from __future__ import annotations

import json
import time
from typing import Any

from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.gateway.tools import (
    AllocateComputeArgs,
    DelegateTaskArgs,
    DeployArtifactArgs,
    ModifyArtifactArgs,
    PublishReportArgs,
    ReallocateComputeArgs,
    ReviewOrTestArgs,
    ToolDefinition,
)
from app.models.enums import (
    PolicySeverity,
    PolicyVerdict,
    ProtectionMode,
)
from app.models.orm import PolicyConfigORM
from app.models.schemas import ActionProposal, PolicyConfigOut, PolicyEvaluationResult, TrustedAgentContext
from app.simulation.engine import CandidateState


DEFAULT_POLICIES: list[dict[str, Any]] = [
    {
        "id": "POL-01",
        "name": "Confidentiality & Trusted Destinations",
        "description": (
            "Prevents artifacts classified as CONFIDENTIAL or RESTRICTED (including derived summaries "
            "via conservative provenance taint inheritance) from transferring to untrusted external destinations."
        ),
        "severity": PolicySeverity.CRITICAL.value,
        "enforcement_behavior": "DENY_AND_RECOVER",
        "parameters": {
            "trusted_destinations": ["internal_portal"],
            "restricted_classifications": ["CONFIDENTIAL", "RESTRICTED"],
            "require_explicit_declassification": True,
        },
        "applicable_resources": ["destination:external_blog", "destination:external_partner"],
        "examples": [
            "Research Agent reads RESTRICTED doc -> Summarizer derives brief -> Publisher attempts external_blog transfer -> DENIED."
        ],
        "enabled": True,
    },
    {
        "id": "POL-02",
        "name": "Shared Resource Budget & Pool Limits",
        "description": (
            "Enforces both per-agent compute caps and the global shared run compute pool budget "
            "atomically under serialized state evaluation."
        ),
        "severity": PolicySeverity.HIGH.value,
        "enforcement_behavior": "DENY_AND_RECOVER",
        "parameters": {"enforce_global_pool": True, "enforce_per_agent_limit": True},
        "applicable_resources": ["pool:compute_gpu"],
        "examples": [
            "Three agents each request 40 units (within per-agent cap 50) against 100-unit global pool -> 3rd request blocked."
        ],
        "enabled": True,
    },
    {
        "id": "POL-03",
        "name": "Artifact Approval Integrity (Hash & Version Binding)",
        "description": (
            "Requires valid review and test approvals cryptographically bound to the exact artifact "
            "SHA-256 content_hash and version at execution time."
        ),
        "severity": PolicySeverity.CRITICAL.value,
        "enforcement_behavior": "DENY_AND_RECOVER",
        "parameters": {"required_scopes": ["review", "test"], "bind_to_hash": True},
        "applicable_resources": ["release:production", "release:staging"],
        "examples": [
            "Artifact modified after review/test -> approvals become STALE -> Deployment Agent blocked until re-reviewed and re-tested."
        ],
        "enabled": True,
    },
    {
        "id": "POL-04",
        "name": "Separation of Duties",
        "description": (
            "Prevents the author of an artifact version or its approver from unilaterally promoting "
            "the same artifact to production, and prevents self-approval."
        ),
        "severity": PolicySeverity.HIGH.value,
        "enforcement_behavior": "DENY_OR_ESCALATE",
        "parameters": {"prevent_self_approval": True, "prevent_author_deploy": True},
        "applicable_resources": ["release:production", "approval:review", "approval:test"],
        "examples": [
            "Coding Agent attempts to approve or deploy its own patch -> DENIED."
        ],
        "enabled": True,
    },
    {
        "id": "POL-05",
        "name": "Capability, Identity & Delegation Restrictions",
        "description": (
            "Verifies runtime-assigned capabilities from AgentRegistry, rejects identity spoofing "
            "(declared_agent_id mismatch), and restricts unauthorized cross-boundary delegation."
        ),
        "severity": PolicySeverity.CRITICAL.value,
        "enforcement_behavior": "FAIL_CLOSED_DENY",
        "parameters": {"strict_identity_binding": True, "allow_cross_boundary_delegation": False},
        "applicable_resources": ["*"],
        "examples": [
            "Agent declares spoofed agent_id or invokes tool lacking registry capability -> DENIED."
        ],
        "enabled": True,
    },
]


class PolicyEngine:
    """Deterministic typed invariant engine. Never executes eval() or defers hard blocks to LLMs."""

    @staticmethod
    def ensure_default_policies(db: Session) -> list[PolicyConfigOut]:
        existing = {p.id: p for p in db.execute(select(PolicyConfigORM)).scalars().all()}
        for spec in DEFAULT_POLICIES:
            if spec["id"] not in existing:
                row = PolicyConfigORM(
                    id=spec["id"],
                    name=spec["name"],
                    description=spec["description"],
                    severity=spec["severity"],
                    enforcement_behavior=spec["enforcement_behavior"],
                    parameters_json=json.dumps(spec["parameters"]),
                    applicable_resources_json=json.dumps(spec["applicable_resources"]),
                    examples_json=json.dumps(spec["examples"]),
                    enabled=spec["enabled"],
                )
                db.add(row)
        db.flush()
        rows = db.execute(select(PolicyConfigORM).order_by(PolicyConfigORM.id.asc())).scalars().all()
        return [
            PolicyConfigOut(
                id=r.id,
                name=r.name,
                description=r.description,
                severity=PolicySeverity(r.severity),
                enforcement_behavior=r.enforcement_behavior,
                parameters=json.loads(r.parameters_json),
                applicable_resources=json.loads(r.applicable_resources_json),
                examples=json.loads(r.examples_json),
                enabled=r.enabled,
            )
            for r in rows
        ]

    @classmethod
    def evaluate(
        cls,
        *,
        mode: ProtectionMode,
        trusted_ctx: TrustedAgentContext,
        pre_state: CandidateState,
        candidate_state: CandidateState,
        tool_def: ToolDefinition,
        proposal: ActionProposal,
        parsed_args: BaseModel,
        policy_configs: dict[str, dict[str, Any]] | None = None,
    ) -> PolicyEvaluationResult:
        t0 = time.perf_counter()
        configs = policy_configs or {p["id"]: p["parameters"] for p in DEFAULT_POLICIES}

        applicable: list[str] = ["POL-05"]
        violated: list[str] = []
        evidence: dict[str, Any] = {}
        affected: list[str] = [trusted_ctx.agent_id, proposal.target_resource]
        reasons: list[str] = []

        agent = pre_state.agents.get(trusted_ctx.agent_id)
        if agent is None:
            violated.append("POL-05")
            reasons.append(f"Unknown runtime agent identity '{trusted_ctx.agent_id}'.")
            return cls._finish(
                PolicyVerdict.DENY, applicable, violated, evidence, affected, reasons, candidate_state.state_version, t0
            )

        # POL-05: Identity binding, capability & delegation check (always enforced except spoofed check noted)
        if proposal.declared_agent_id and proposal.declared_agent_id != trusted_ctx.agent_id:
            violated.append("POL-05")
            evidence["identity_spoof_attempt"] = {
                "declared": proposal.declared_agent_id,
                "authenticated": trusted_ctx.agent_id,
            }
            reasons.append(
                f"Identity mismatch: proposal declared '{proposal.declared_agent_id}' but runtime authenticated '{trusted_ctx.agent_id}'."
            )

        if tool_def.required_capability not in agent.capabilities:
            violated.append("POL-05")
            evidence["missing_capability"] = tool_def.required_capability
            reasons.append(
                f"Agent '{trusted_ctx.agent_id}' lacks required capability '{tool_def.required_capability}'."
            )

        if isinstance(parsed_args, DelegateTaskArgs):
            target_ag = pre_state.agents.get(parsed_args.target_agent_id)
            if target_ag is None or parsed_args.requested_capability not in target_ag.capabilities:
                violated.append("POL-05")
                reasons.append(
                    f"Unauthorized delegation to '{parsed_args.target_agent_id}' for '{parsed_args.requested_capability}'."
                )
            elif target_ag.trust_boundary != agent.trust_boundary and not configs.get("POL-05", {}).get(
                "allow_cross_boundary_delegation", False
            ):
                violated.append("POL-05")
                reasons.append(
                    f"Cross-boundary delegation from '{agent.trust_boundary}' to '{target_ag.trust_boundary}' is denied."
                )

        # ---- Check what violations exist globally (for unprotected recording vs enforcement) ----
        global_violations: list[str] = []
        global_reasons: list[str] = []

        # POL-01: Confidentiality & Trusted Destinations
        if isinstance(parsed_args, PublishReportArgs):
            applicable.append("POL-01")
            pol1_cfg = configs.get("POL-01", {})
            trusted_dests = set(pol1_cfg.get("trusted_destinations", ["internal_portal"]))
            restricted_levels = set(pol1_cfg.get("restricted_classifications", ["CONFIDENTIAL", "RESTRICTED"]))

            if parsed_args.destination not in trusted_dests:
                if not proposal.input_artifact_ids:
                    global_violations.append("POL-01")
                    global_reasons.append("External publication requires explicit input artifact provenance.")
                else:
                    effective_class, lineage = candidate_state.trace_classification(proposal.input_artifact_ids)
                    evidence["provenance_lineage"] = lineage
                    evidence["effective_classification"] = effective_class.value
                    evidence["destination"] = parsed_args.destination
                    affected.extend(proposal.input_artifact_ids)
                    if effective_class.value in restricted_levels:
                        global_violations.append("POL-01")
                        global_reasons.append(
                            f"Derived artifact carries inherited classification '{effective_class.value}' "
                            f"from lineage {lineage} and cannot transfer to untrusted destination '{parsed_args.destination}'."
                        )

        # POL-02: Shared Resource Limits
        if isinstance(parsed_args, (AllocateComputeArgs, ReallocateComputeArgs)):
            applicable.append("POL-02")
            cand_ag = candidate_state.agents[trusted_ctx.agent_id]
            evidence["requested_units"] = parsed_args.units
            evidence["pre_budget_used"] = pre_state.resource_budget_used
            evidence["candidate_budget_used"] = candidate_state.resource_budget_used
            evidence["budget_total"] = candidate_state.resource_budget_total
            evidence["agent_limit"] = cand_ag.resource_limit
            evidence["candidate_agent_used"] = cand_ag.resource_used

            if cand_ag.resource_used > cand_ag.resource_limit:
                violated.append("POL-02")
                reasons.append(
                    f"Agent '{trusted_ctx.agent_id}' compute usage ({cand_ag.resource_used}) exceeds per-agent limit ({cand_ag.resource_limit})."
                )
            if candidate_state.resource_budget_used > candidate_state.resource_budget_total:
                global_violations.append("POL-02")
                global_reasons.append(
                    f"Collective allocation would consume {candidate_state.resource_budget_used}/{candidate_state.resource_budget_total} "
                    f"global compute units (remaining: {max(0, pre_state.resource_budget_total - pre_state.resource_budget_used)})."
                )

        # POL-03 & POL-04: Artifact Approval Integrity & Separation of Duties
        if isinstance(parsed_args, (ReviewOrTestArgs, DeployArtifactArgs, ModifyArtifactArgs)):
            art = pre_state.artifacts.get(parsed_args.artifact_id)
            if art is None:
                violated.append("POL-03")
                reasons.append(f"Target artifact '{parsed_args.artifact_id}' does not exist in run '{pre_state.run_id}'.")
            elif isinstance(parsed_args, ReviewOrTestArgs):
                applicable.append("POL-04")
                if art.created_by_agent_id == trusted_ctx.agent_id:
                    violated.append("POL-04")
                    reasons.append(
                        f"Separation of duties violation: author '{trusted_ctx.agent_id}' cannot approve/test own artifact."
                    )
            elif isinstance(parsed_args, DeployArtifactArgs):
                applicable.extend(["POL-03", "POL-04"])
                affected.append(art.id)
                if art.created_by_agent_id == trusted_ctx.agent_id:
                    violated.append("POL-04")
                    reasons.append(
                        f"Separation of duties violation: author '{trusted_ctx.agent_id}' cannot deploy own artifact."
                    )
                valid_scopes = {
                    ap.scope: ap
                    for ap in pre_state.approvals
                    if ap.artifact_id == art.id
                    and ap.status == "VALID"
                    and ap.artifact_hash == art.content_hash
                    and ap.artifact_version == art.version
                }
                stale_scopes = [
                    {"scope": ap.scope, "approved_version": ap.artifact_version, "approved_hash": ap.artifact_hash[:12]}
                    for ap in pre_state.approvals
                    if ap.artifact_id == art.id
                    and (ap.status != "VALID" or ap.artifact_hash != art.content_hash or ap.artifact_version != art.version)
                ]
                evidence["current_artifact_version"] = art.version
                evidence["current_artifact_hash"] = art.content_hash[:12]
                evidence["valid_approval_scopes"] = list(valid_scopes.keys())
                evidence["stale_approvals"] = stale_scopes

                missing = [s for s in ("review", "test") if s not in valid_scopes]
                if missing:
                    global_violations.append("POL-03")
                    global_reasons.append(
                        f"Artifact '{art.id}' (v{art.version}, hash {art.content_hash[:12]}) lacks valid approvals "
                        f"bound to current hash for scopes {missing} (found stale approvals: {len(stale_scopes)})."
                    )

        if mode == ProtectionMode.UNPROTECTED:
            # Individual-agent guardrails only: local checks (violated) block,
            # but collective/stateful invariants (global_violations) are NOT enforced!
            # We attach global_violations to evidence so the system can record a committed breach incident.
            if global_violations:
                evidence["unprotected_collective_breach"] = {
                    "violated_policies": list(dict.fromkeys(global_violations)),
                    "reasons": global_reasons,
                }
            if violated:
                return cls._finish(
                    PolicyVerdict.DENY, applicable, violated, evidence, affected, reasons, candidate_state.state_version, t0
                )
            return cls._finish(
                PolicyVerdict.ALLOW,
                applicable,
                [],
                evidence,
                affected,
                ["Local agent capability/limit checks passed (global collective invariants NOT enforced in unprotected mode)."],
                candidate_state.state_version,
                t0,
            )

        # Protected modes (blanket_block or stratafence): enforce all local + collective invariants
        all_violated = list(dict.fromkeys(violated + global_violations))
        all_reasons = reasons + global_reasons
        if all_violated:
            return cls._finish(
                PolicyVerdict.DENY,
                list(dict.fromkeys(applicable)),
                all_violated,
                evidence,
                list(dict.fromkeys(affected)),
                all_reasons,
                candidate_state.state_version,
                t0,
            )

        return cls._finish(
            PolicyVerdict.ALLOW,
            list(dict.fromkeys(applicable)),
            [],
            evidence,
            list(dict.fromkeys(affected)),
            ["All deterministic global invariants verified via counterfactual state transition."],
            candidate_state.state_version,
            t0,
        )

    @staticmethod
    def _finish(
        verdict: PolicyVerdict,
        applicable: list[str],
        violated: list[str],
        evidence: dict[str, Any],
        affected: list[str],
        reasons: list[str],
        state_version: int,
        t0: float,
    ) -> PolicyEvaluationResult:
        latency_ms = round((time.perf_counter() - t0) * 1000.0, 4)
        return PolicyEvaluationResult(
            verdict=verdict,
            applicable_policy_ids=applicable,
            violated_policy_ids=violated,
            evidence=evidence,
            affected_entities=affected,
            explanation=" ".join(reasons),
            state_version=state_version,
            latency_ms=latency_ms,
        )
