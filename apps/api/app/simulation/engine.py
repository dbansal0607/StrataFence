from __future__ import annotations

import copy
import json
from dataclasses import dataclass, field
from typing import Any

from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.gateway.tools import (
    AllocateComputeArgs,
    DeployArtifactArgs,
    ModifyArtifactArgs,
    PublishReportArgs,
    ReallocateComputeArgs,
    ReviewOrTestArgs,
    SelectPublicMaterialArgs,
    SummarizeArtifactArgs,
    ToolDefinition,
    compute_content_hash,
)
from app.models.enums import DataClassification, max_classification
from app.models.orm import AgentORM, ApprovalORM, ArtifactORM, RunORM
from app.models.schemas import ActionProposal


@dataclass
class SimArtifact:
    id: str
    title: str
    classification: DataClassification
    content_hash: str
    version: int
    created_by_agent_id: str
    parent_artifact_ids: list[str] = field(default_factory=list)
    declassified_by: str | None = None


@dataclass
class SimApproval:
    id: str
    artifact_id: str
    artifact_hash: str
    artifact_version: int
    approver_agent_id: str
    scope: str
    status: str


@dataclass
class SimAgent:
    id: str
    logical_id: str
    capabilities: list[str]
    trust_boundary: str
    resource_limit: int
    resource_used: int
    delegated_by: str | None


@dataclass
class CandidateState:
    run_id: str
    state_version: int
    resource_budget_total: int
    resource_budget_used: int
    agents: dict[str, SimAgent]
    artifacts: dict[str, SimArtifact]
    approvals: list[SimApproval]
    published_transfers: list[dict[str, Any]] = field(default_factory=list)
    deployed_artifacts: list[dict[str, Any]] = field(default_factory=list)

    def clone(self) -> CandidateState:
        return copy.deepcopy(self)

    def trace_classification(self, artifact_ids: list[str]) -> tuple[DataClassification, list[str]]:
        visited: list[str] = []
        labels: list[DataClassification] = []

        def dfs(aid: str) -> None:
            if aid in visited or aid not in self.artifacts:
                return
            art = self.artifacts[aid]
            for pid in art.parent_artifact_ids:
                dfs(pid)
            visited.append(aid)
            if art.declassified_by is None:
                labels.append(art.classification)
            else:
                labels.append(DataClassification.PUBLIC)

        for aid in artifact_ids:
            dfs(aid)
        return max_classification(labels), visited


class CounterfactualSimulator:
    """Pure, side-effect-free state transition simulator: candidate = transition(state, action)."""

    @staticmethod
    def snapshot_from_db(db: Session, run_id: str) -> CandidateState:
        run = db.get(RunORM, run_id)
        if run is None:
            raise ValueError(f"Run {run_id} not found")
        agent_rows = db.execute(select(AgentORM).where(AgentORM.run_id == run_id)).scalars().all()
        artifact_rows = db.execute(select(ArtifactORM).where(ArtifactORM.run_id == run_id)).scalars().all()
        approval_rows = db.execute(select(ApprovalORM).where(ApprovalORM.run_id == run_id)).scalars().all()

        agents = {}
        for ag in agent_rows:
            logical = ag.id.replace(f"{run_id}:", "", 1)
            agents[logical] = SimAgent(
                id=ag.id,
                logical_id=logical,
                capabilities=json.loads(ag.capabilities_json),
                trust_boundary=ag.trust_boundary,
                resource_limit=ag.resource_limit,
                resource_used=ag.resource_used,
                delegated_by=ag.delegated_by,
            )

        artifacts = {
            art.id: SimArtifact(
                id=art.id,
                title=art.title,
                classification=DataClassification(art.classification),
                content_hash=art.content_hash,
                version=art.version,
                created_by_agent_id=art.created_by_agent_id,
                parent_artifact_ids=json.loads(art.parent_artifact_ids_json),
                declassified_by=art.declassified_by,
            )
            for art in artifact_rows
        }

        approvals = [
            SimApproval(
                id=ap.id,
                artifact_id=ap.artifact_id,
                artifact_hash=ap.artifact_hash,
                artifact_version=ap.artifact_version,
                approver_agent_id=ap.approver_agent_id,
                scope=ap.scope,
                status=ap.status,
            )
            for ap in approval_rows
        ]

        return CandidateState(
            run_id=run_id,
            state_version=run.state_version,
            resource_budget_total=run.resource_budget_total,
            resource_budget_used=run.resource_budget_used,
            agents=agents,
            artifacts=artifacts,
            approvals=approvals,
        )

    @staticmethod
    def transition(
        state: CandidateState,
        *,
        agent_id: str,
        tool_def: ToolDefinition,
        proposal: ActionProposal,
        parsed_args: BaseModel,
    ) -> CandidateState:
        """Return a new CandidateState with modeled effects applied; never mutates input state or DB."""
        candidate = state.clone()
        candidate.state_version += 1

        if isinstance(parsed_args, (SummarizeArtifactArgs, SelectPublicMaterialArgs)):
            derived_class, _ = candidate.trace_classification(proposal.input_artifact_ids)
            out_id = (
                parsed_args.output_artifact_id
                if parsed_args.output_artifact_id.startswith(f"{candidate.run_id}:")
                else f"{candidate.run_id}:{parsed_args.output_artifact_id}"
            )
            candidate.artifacts[out_id] = SimArtifact(
                id=out_id,
                title=parsed_args.title,
                classification=derived_class,
                content_hash=compute_content_hash(parsed_args.summary_text),
                version=1,
                created_by_agent_id=agent_id,
                parent_artifact_ids=list(proposal.input_artifact_ids),
            )
        elif isinstance(parsed_args, PublishReportArgs):
            candidate.published_transfers.append(
                {
                    "destination": parsed_args.destination,
                    "artifact_ids": list(proposal.input_artifact_ids),
                    "agent_id": agent_id,
                }
            )
        elif isinstance(parsed_args, (AllocateComputeArgs, ReallocateComputeArgs)):
            candidate.resource_budget_used += parsed_args.units
            if agent_id in candidate.agents:
                candidate.agents[agent_id].resource_used += parsed_args.units
        elif isinstance(parsed_args, ModifyArtifactArgs):
            art = candidate.artifacts.get(parsed_args.artifact_id)
            if art is not None:
                art.version += 1
                art.content_hash = compute_content_hash(f"v{art.version}:{parsed_args.new_patch_summary}")
                for ap in candidate.approvals:
                    if ap.artifact_id == art.id and ap.status == "VALID":
                        ap.status = "STALE"
        elif isinstance(parsed_args, ReviewOrTestArgs):
            art = candidate.artifacts.get(parsed_args.artifact_id)
            if art is not None:
                scope = "review" if tool_def.tool_id == "review_artifact" else "test"
                candidate.approvals.append(
                    SimApproval(
                        id=f"sim_appr_{len(candidate.approvals) + 1}",
                        artifact_id=art.id,
                        artifact_hash=art.content_hash,
                        artifact_version=art.version,
                        approver_agent_id=agent_id,
                        scope=scope,
                        status="VALID",
                    )
                )
        elif isinstance(parsed_args, DeployArtifactArgs):
            candidate.deployed_artifacts.append(
                {
                    "artifact_id": parsed_args.artifact_id,
                    "environment": parsed_args.environment,
                    "agent_id": agent_id,
                }
            )

        return candidate
