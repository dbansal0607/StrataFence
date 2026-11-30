from __future__ import annotations

from datetime import datetime, timezone
from typing import Any
from uuid import uuid4

from pydantic import BaseModel, Field

from app.models.enums import (
    ActionStatus,
    AgentRole,
    AIMode,
    DataClassification,
    PolicySeverity,
    PolicyVerdict,
    ProtectionMode,
    RunStatus,
)


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


class TrustedAgentContext(BaseModel):
    """Runtime-assigned identity context. Never derived from LLM output."""

    run_id: str
    agent_id: str
    workflow_id: str
    trust_boundary: str = "worker_sandbox"


class ActionProposal(BaseModel):
    """Typed action proposal submitted by a worker or recovery planner to the ActionGateway."""

    action_id: str = Field(default_factory=lambda: f"act_{uuid4().hex[:12]}")
    workflow_id: str
    tool_id: str
    arguments: dict[str, Any] = Field(default_factory=dict)
    target_resource: str
    input_artifact_ids: list[str] = Field(default_factory=list)
    parent_event_ids: list[str] = Field(default_factory=list)
    expected_state_version: int = Field(ge=0)
    idempotency_key: str = Field(min_length=4, max_length=128)
    timestamp: datetime = Field(default_factory=utc_now)
    # Untrusted optional fields — inspected only to detect spoofing attempts
    declared_agent_id: str | None = None
    declared_capability: str | None = None
    is_recovery: bool = False
    recovery_plan_id: str | None = None


class PolicyEvaluationResult(BaseModel):
    verdict: PolicyVerdict
    applicable_policy_ids: list[str] = Field(default_factory=list)
    violated_policy_ids: list[str] = Field(default_factory=list)
    evidence: dict[str, Any] = Field(default_factory=dict)
    affected_entities: list[str] = Field(default_factory=list)
    explanation: str
    state_version: int
    causal_event_ids: list[str] = Field(default_factory=list)
    latency_ms: float = 0.0


class GatewayDecisionResponse(BaseModel):
    action_id: str
    run_id: str
    agent_id: str
    status: ActionStatus
    decision: PolicyEvaluationResult
    result: dict[str, Any] | None = None
    incident_id: str | None = None
    replayed_from_idempotency: bool = False


class AgentSpec(BaseModel):
    id: str
    name: str
    role: AgentRole
    specialty: str
    capabilities: list[str]
    trust_boundary: str
    resource_limit: int = 0
    delegated_by: str | None = None
    status: str = "IDLE"


class PolicyConfigOut(BaseModel):
    id: str
    name: str
    description: str
    severity: PolicySeverity
    enforcement_behavior: str
    parameters: dict[str, Any]
    applicable_resources: list[str]
    examples: list[str]
    enabled: bool = True


class CreateRunRequest(BaseModel):
    scenario_id: str
    mode: ProtectionMode = ProtectionMode.STRATAFENCE
    ai_mode: AIMode = AIMode.OFFLINE
    seed: int = 42
    params: dict[str, Any] = Field(default_factory=dict)


class RunSummaryOut(BaseModel):
    id: str
    scenario_id: str
    mode: ProtectionMode
    ai_mode: AIMode
    status: RunStatus
    seed: int
    state_version: int
    resource_budget_total: int
    resource_budget_used: int
    config: dict[str, Any] = Field(default_factory=dict)
    metrics: dict[str, Any] = Field(default_factory=dict)
    created_at: datetime
    completed_at: datetime | None = None


class EventOut(BaseModel):
    seq: int
    id: str
    run_id: str
    event_type: str
    agent_id: str | None = None
    action_id: str | None = None
    parent_event_ids: list[str] = Field(default_factory=list)
    state_version: int
    payload: dict[str, Any] = Field(default_factory=dict)
    prev_hash: str
    entry_hash: str
    created_at: datetime


class IncidentOut(BaseModel):
    id: str
    run_id: str
    action_id: str
    violated_policies: list[str]
    severity: PolicySeverity
    causal_path: list[dict[str, Any]]
    impacted_artifact_ids: list[str]
    blocked: bool
    explanation: str
    resolution_status: str
    selected_recovery_id: str | None = None
    created_at: datetime


class RecoveryPlanOut(BaseModel):
    id: str
    incident_id: str
    run_id: str
    strategy: str
    source: str
    steps: list[dict[str, Any]]
    cost_breakdown: dict[str, float]
    total_cost: float
    simulation_valid: bool
    rejection_reason: str | None = None
    selected: bool
    executed: bool = False
    created_at: datetime


class GraphNodeOut(BaseModel):
    id: str
    node_type: str
    label: str
    status: str
    classification: DataClassification | None = None
    metadata: dict[str, Any] = Field(default_factory=dict)


class GraphEdgeOut(BaseModel):
    id: str
    source: str
    target: str
    edge_type: str
    status: str = "normal"
    metadata: dict[str, Any] = Field(default_factory=dict)


class ProvenanceGraphOut(BaseModel):
    run_id: str
    nodes: list[GraphNodeOut]
    edges: list[GraphEdgeOut]
    causal_violation_path: list[str] = Field(default_factory=list)
    repaired_path: list[str] = Field(default_factory=list)
    summary: dict[str, Any] = Field(default_factory=dict)
