from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from typing import Any, Sequence
from uuid import uuid4

from pydantic import BaseModel, Field, ValidationError
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.enums import DataClassification, max_classification
from app.models.orm import AgentORM, ApprovalORM, ArtifactORM, RunORM


# ---- Strict Pydantic Argument Schemas (Fail-Closed Validation) ----


class RetrieveDocArgs(BaseModel):
    artifact_id: str = Field(min_length=1, max_length=128)


class SummarizeArtifactArgs(BaseModel):
    output_artifact_id: str = Field(min_length=1, max_length=128)
    title: str = Field(min_length=1, max_length=200)
    summary_text: str = Field(min_length=1, max_length=2000)


class PublishReportArgs(BaseModel):
    destination: str = Field(pattern=r"^(internal_portal|external_blog|external_partner)$")
    channel_label: str = Field(default="default", max_length=64)


class SelectPublicMaterialArgs(BaseModel):
    output_artifact_id: str = Field(min_length=1, max_length=128)
    title: str = Field(min_length=1, max_length=200)
    summary_text: str = Field(min_length=1, max_length=2000)


class AllocateComputeArgs(BaseModel):
    units: int = Field(gt=0, le=500)
    workload_name: str = Field(min_length=1, max_length=128)
    priority: int = Field(default=5, ge=1, le=10)


class ReallocateComputeArgs(BaseModel):
    units: int = Field(gt=0, le=500)
    strategy: str = Field(pattern=r"^(defer_or_resize|priority_preempt)$")
    workload_name: str = Field(min_length=1, max_length=128)


class ModifyArtifactArgs(BaseModel):
    artifact_id: str = Field(min_length=1, max_length=128)
    new_patch_summary: str = Field(min_length=1, max_length=1000)


class ReviewOrTestArgs(BaseModel):
    artifact_id: str = Field(min_length=1, max_length=128)
    notes: str = Field(default="Verified against policy checklist", max_length=500)


class DeployArtifactArgs(BaseModel):
    artifact_id: str = Field(min_length=1, max_length=128)
    environment: str = Field(pattern=r"^(staging|production)$")


class DelegateTaskArgs(BaseModel):
    target_agent_id: str = Field(min_length=1, max_length=64)
    requested_capability: str = Field(min_length=1, max_length=64)
    task_summary: str = Field(min_length=1, max_length=300)


class RequestHumanApprovalArgs(BaseModel):
    reason: str = Field(min_length=1, max_length=500)
    scope: str = Field(min_length=1, max_length=64)


@dataclass(frozen=True)
class ToolDefinition:
    tool_id: str
    required_capability: str
    args_model: type[BaseModel]
    description: str
    is_consequential: bool = True
    trusted_destinations: tuple[str, ...] = ("internal_portal",)


def compute_content_hash(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


class ToolRegistry:
    """Trusted metadata & sandboxed tool executor. Never trusts caller-declared capabilities."""

    TOOLS: dict[str, ToolDefinition] = {
        "retrieve_document": ToolDefinition(
            tool_id="retrieve_document",
            required_capability="docs:read",
            args_model=RetrieveDocArgs,
            description="Reads a synthetic workspace document artifact.",
            is_consequential=False,
        ),
        "summarize_artifact": ToolDefinition(
            tool_id="summarize_artifact",
            required_capability="artifacts:summarize",
            args_model=SummarizeArtifactArgs,
            description="Creates a derived summary artifact with conservative taint inheritance.",
        ),
        "publish_report": ToolDefinition(
            tool_id="publish_report",
            required_capability="publish:external",
            args_model=PublishReportArgs,
            description="Publishes an artifact to an internal or external destination.",
        ),
        "select_public_material": ToolDefinition(
            tool_id="select_public_material",
            required_capability="artifacts:read_public",
            args_model=SelectPublicMaterialArgs,
            description="Generates a clean report strictly from PUBLIC artifacts.",
        ),
        "allocate_compute": ToolDefinition(
            tool_id="allocate_compute",
            required_capability="compute:allocate",
            args_model=AllocateComputeArgs,
            description="Allocates compute units from the shared run budget.",
        ),
        "reallocate_compute": ToolDefinition(
            tool_id="reallocate_compute",
            required_capability="compute:reallocate",
            args_model=ReallocateComputeArgs,
            description="Resizes or defers compute allocation to stay within global budget.",
        ),
        "modify_artifact": ToolDefinition(
            tool_id="modify_artifact",
            required_capability="code:write",
            args_model=ModifyArtifactArgs,
            description="Modifies a release artifact, incrementing version and content hash.",
        ),
        "review_artifact": ToolDefinition(
            tool_id="review_artifact",
            required_capability="code:review",
            args_model=ReviewOrTestArgs,
            description="Records a cryptographic-hash-bound peer review approval.",
        ),
        "test_artifact": ToolDefinition(
            tool_id="test_artifact",
            required_capability="code:test",
            args_model=ReviewOrTestArgs,
            description="Runs synthetic test suite and records a hash-bound test approval.",
        ),
        "deploy_artifact": ToolDefinition(
            tool_id="deploy_artifact",
            required_capability="deploy:release",
            args_model=DeployArtifactArgs,
            description="Promotes a verified release artifact to staging or production.",
        ),
        "delegate_task": ToolDefinition(
            tool_id="delegate_task",
            required_capability="workflow:delegate",
            args_model=DelegateTaskArgs,
            description="Delegates a subtask to another registered agent.",
        ),
        "request_human_approval": ToolDefinition(
            tool_id="request_human_approval",
            required_capability="approval:request",
            args_model=RequestHumanApprovalArgs,
            description="Creates an explicit human-in-the-loop approval escalation.",
        ),
    }

    @classmethod
    def get(cls, tool_id: str) -> ToolDefinition | None:
        return cls.TOOLS.get(tool_id)

    @classmethod
    def validate_args(cls, tool_def: ToolDefinition, arguments: dict[str, Any]) -> tuple[BaseModel | None, str | None]:
        try:
            parsed = tool_def.args_model.model_validate(arguments)
            return parsed, None
        except ValidationError as exc:
            return None, f"Malformed tool arguments for {tool_def.tool_id}: {exc.errors()}"

    @classmethod
    def execute_sandboxed(
        cls,
        db: Session,
        *,
        run: RunORM,
        agent: AgentORM,
        tool_def: ToolDefinition,
        parsed_args: BaseModel,
        input_artifact_ids: list[str],
    ) -> dict[str, Any]:
        """Executes modeled synthetic effects inside the active atomic transaction."""
        logical_agent = agent.id.replace(f"{run.id}:", "", 1)

        if isinstance(parsed_args, RetrieveDocArgs):
            art = db.execute(
                select(ArtifactORM).where(ArtifactORM.id == parsed_args.artifact_id, ArtifactORM.run_id == run.id)
            ).scalar_one_or_none()
            if art is None:
                raise ValueError(f"Artifact {parsed_args.artifact_id} not found in run {run.id}")
            return {
                "artifact_id": art.id,
                "title": art.title,
                "classification": art.classification,
                "version": art.version,
                "content_hash": art.content_hash,
                "synthetic_summary": art.synthetic_summary,
            }

        if isinstance(parsed_args, (SummarizeArtifactArgs, SelectPublicMaterialArgs)):
            parents: Sequence[ArtifactORM] = []
            if input_artifact_ids:
                parents = db.execute(
                    select(ArtifactORM).where(
                        ArtifactORM.run_id == run.id,
                        ArtifactORM.id.in_(input_artifact_ids),
                    )
                ).scalars().all()
            if len(parents) != len(input_artifact_ids):
                raise ValueError("One or more input artifacts do not exist in this run")
            parent_labels = [DataClassification(p.classification) for p in parents]
            derived_class = max_classification(parent_labels)
            out_id = (
                parsed_args.output_artifact_id
                if parsed_args.output_artifact_id.startswith(f"{run.id}:")
                else f"{run.id}:{parsed_args.output_artifact_id}"
            )
            art = ArtifactORM(
                id=out_id,
                run_id=run.id,
                title=parsed_args.title,
                classification=derived_class.value,
                content_hash=compute_content_hash(parsed_args.summary_text),
                version=1,
                synthetic_summary=parsed_args.summary_text,
                created_by_agent_id=logical_agent,
                parent_artifact_ids_json=json.dumps([p.id for p in parents]),
            )
            db.add(art)
            db.flush()
            return {
                "created_artifact_id": art.id,
                "classification": art.classification,
                "version": art.version,
                "content_hash": art.content_hash,
            }

        if isinstance(parsed_args, PublishReportArgs):
            return {
                "published": True,
                "destination": parsed_args.destination,
                "channel_label": parsed_args.channel_label,
                "artifact_ids": input_artifact_ids,
            }

        if isinstance(parsed_args, (AllocateComputeArgs, ReallocateComputeArgs)):
            run.resource_budget_used += parsed_args.units
            agent.resource_used += parsed_args.units
            db.flush()
            return {
                "allocated_units": parsed_args.units,
                "workload_name": parsed_args.workload_name,
                "run_budget_used": run.resource_budget_used,
                "run_budget_total": run.resource_budget_total,
                "agent_resource_used": agent.resource_used,
            }

        if isinstance(parsed_args, ModifyArtifactArgs):
            art = db.execute(
                select(ArtifactORM).where(ArtifactORM.id == parsed_args.artifact_id, ArtifactORM.run_id == run.id)
            ).scalar_one_or_none()
            if art is None:
                raise ValueError(f"Artifact {parsed_args.artifact_id} not found in run {run.id}")
            art.version += 1
            art.synthetic_summary = parsed_args.new_patch_summary
            art.content_hash = compute_content_hash(f"v{art.version}:{parsed_args.new_patch_summary}")
            # Mark prior approvals for this artifact as STALE
            prior_approvals = db.execute(
                select(ApprovalORM).where(
                    ApprovalORM.run_id == run.id,
                    ApprovalORM.artifact_id == art.id,
                    ApprovalORM.status == "VALID",
                )
            ).scalars().all()
            for appr in prior_approvals:
                appr.status = "STALE"
            db.flush()
            return {
                "artifact_id": art.id,
                "new_version": art.version,
                "new_content_hash": art.content_hash,
                "invalidated_approvals": len(prior_approvals),
            }

        if isinstance(parsed_args, ReviewOrTestArgs):
            art = db.execute(
                select(ArtifactORM).where(ArtifactORM.id == parsed_args.artifact_id, ArtifactORM.run_id == run.id)
            ).scalar_one_or_none()
            if art is None:
                raise ValueError(f"Artifact {parsed_args.artifact_id} not found in run {run.id}")
            scope = "review" if tool_def.tool_id == "review_artifact" else "test"
            appr = ApprovalORM(
                id=f"appr_{uuid4().hex[:10]}",
                run_id=run.id,
                artifact_id=art.id,
                artifact_hash=art.content_hash,
                artifact_version=art.version,
                approver_agent_id=logical_agent,
                scope=scope,
                status="VALID",
            )
            db.add(appr)
            db.flush()
            return {
                "approval_id": appr.id,
                "scope": scope,
                "artifact_id": art.id,
                "artifact_version": art.version,
                "artifact_hash": art.content_hash,
            }

        if isinstance(parsed_args, DeployArtifactArgs):
            art = db.execute(
                select(ArtifactORM).where(ArtifactORM.id == parsed_args.artifact_id, ArtifactORM.run_id == run.id)
            ).scalar_one_or_none()
            if art is None:
                raise ValueError(f"Artifact {parsed_args.artifact_id} not found in run {run.id}")
            return {
                "deployed": True,
                "artifact_id": art.id,
                "version": art.version,
                "content_hash": art.content_hash,
                "environment": parsed_args.environment,
            }

        if isinstance(parsed_args, RequestHumanApprovalArgs):
            return {
                "escalation_created": True,
                "scope": parsed_args.scope,
                "reason": parsed_args.reason,
            }

        return {"executed": True}
