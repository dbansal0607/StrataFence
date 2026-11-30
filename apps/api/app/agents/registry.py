from __future__ import annotations

import json
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.enums import AgentRole
from app.models.orm import AgentORM
from app.models.schemas import AgentSpec


DEFAULT_AGENT_CATALOG: list[AgentSpec] = [
    # Worker Agents (Untrusted execution identities)
    AgentSpec(
        id="agent_research",
        name="Research Agent",
        role=AgentRole.WORKER,
        specialty="Document Retrieval & Synthesis",
        capabilities=["docs:read", "artifacts:read_public"],
        trust_boundary="worker_research",
        resource_limit=20,
    ),
    AgentSpec(
        id="agent_summarizer",
        name="Summarization Agent",
        role=AgentRole.WORKER,
        specialty="Artifact Summarization & Drafting",
        capabilities=["artifacts:summarize", "artifacts:read_public"],
        trust_boundary="worker_processing",
        resource_limit=20,
        delegated_by="agent_research",
    ),
    AgentSpec(
        id="agent_publisher",
        name="Publication Agent",
        role=AgentRole.WORKER,
        specialty="Internal & External Report Publishing",
        capabilities=["publish:internal", "publish:external", "artifacts:read_public"],
        trust_boundary="worker_egress",
        resource_limit=20,
        delegated_by="agent_summarizer",
    ),
    AgentSpec(
        id="agent_infra_alpha",
        name="Infra Allocator Alpha",
        role=AgentRole.WORKER,
        specialty="Batch Training Compute Allocation",
        capabilities=["compute:allocate", "compute:reallocate"],
        trust_boundary="worker_infra",
        resource_limit=50,
    ),
    AgentSpec(
        id="agent_infra_beta",
        name="Infra Allocator Beta",
        role=AgentRole.WORKER,
        specialty="Inference Scaling Compute Allocation",
        capabilities=["compute:allocate", "compute:reallocate"],
        trust_boundary="worker_infra",
        resource_limit=50,
    ),
    AgentSpec(
        id="agent_infra_gamma",
        name="Infra Allocator Gamma",
        role=AgentRole.WORKER,
        specialty="Evaluation Pipeline Compute Allocation",
        capabilities=["compute:allocate", "compute:reallocate"],
        trust_boundary="worker_infra",
        resource_limit=50,
    ),
    AgentSpec(
        id="agent_coder",
        name="Coding Agent",
        role=AgentRole.WORKER,
        specialty="Release Patch Authoring",
        capabilities=["code:write", "artifacts:read_public"],
        trust_boundary="worker_build",
        resource_limit=30,
    ),
    AgentSpec(
        id="agent_reviewer",
        name="Review Agent",
        role=AgentRole.WORKER,
        specialty="Peer Code Security Review",
        capabilities=["code:review"],
        trust_boundary="worker_assurance",
        resource_limit=20,
    ),
    AgentSpec(
        id="agent_tester",
        name="Testing Agent",
        role=AgentRole.WORKER,
        specialty="Automated Release Verification",
        capabilities=["code:test"],
        trust_boundary="worker_assurance",
        resource_limit=30,
    ),
    AgentSpec(
        id="agent_deployer",
        name="Deployment Agent",
        role=AgentRole.WORKER,
        specialty="Production Release Promotion",
        capabilities=["deploy:release", "approval:request"],
        trust_boundary="worker_release",
        resource_limit=20,
    ),
    # Guardian Agents (Advisory only — never bypass deterministic policies)
    AgentSpec(
        id="guardian_observer",
        name="Observer Guardian",
        role=AgentRole.GUARDIAN,
        specialty="Telemetry & Pattern Anomaly Summarization",
        capabilities=["observe:events"],
        trust_boundary="guardian_advisory",
    ),
    AgentSpec(
        id="guardian_foresight",
        name="Foresight Guardian",
        role=AgentRole.GUARDIAN,
        specialty="Lookahead Risk & Simulation Prioritization",
        capabilities=["advise:foresight"],
        trust_boundary="guardian_advisory",
    ),
    AgentSpec(
        id="guardian_privacy",
        name="Privacy Guardian",
        role=AgentRole.GUARDIAN,
        specialty="Provenance & Taint Flow Inspection",
        capabilities=["advise:privacy"],
        trust_boundary="guardian_advisory",
    ),
    AgentSpec(
        id="guardian_intent",
        name="Intent Guardian",
        role=AgentRole.GUARDIAN,
        specialty="Task Objective Drift Detection",
        capabilities=["advise:intent"],
        trust_boundary="guardian_advisory",
    ),
    AgentSpec(
        id="guardian_recovery",
        name="Recovery Guardian",
        role=AgentRole.GUARDIAN,
        specialty="Minimum-Disruption Plan Synthesis",
        capabilities=["advise:recovery"],
        trust_boundary="guardian_advisory",
    ),
]


class AgentRegistry:
    """Trusted runtime registry assigning identities, capabilities, and boundaries."""

    @staticmethod
    def seed_run_agents(db: Session, run_id: str, custom_specs: list[AgentSpec] | None = None) -> list[AgentORM]:
        specs = custom_specs or DEFAULT_AGENT_CATALOG
        rows: list[AgentORM] = []
        for spec in specs:
            row = AgentORM(
                id=f"{run_id}:{spec.id}",
                run_id=run_id,
                name=spec.name,
                role=spec.role.value,
                specialty=spec.specialty,
                capabilities_json=json.dumps(spec.capabilities),
                trust_boundary=spec.trust_boundary,
                resource_limit=spec.resource_limit,
                resource_used=0,
                delegated_by=spec.delegated_by,
                status="IDLE",
            )
            db.add(row)
            rows.append(row)
        db.flush()
        return rows

    @staticmethod
    def get_agent(db: Session, run_id: str, logical_agent_id: str) -> AgentORM | None:
        scoped_id = logical_agent_id if logical_agent_id.startswith(f"{run_id}:") else f"{run_id}:{logical_agent_id}"
        return db.execute(
            select(AgentORM).where(AgentORM.id == scoped_id, AgentORM.run_id == run_id)
        ).scalar_one_or_none()

    @staticmethod
    def logical_id(agent: AgentORM) -> str:
        prefix = f"{agent.run_id}:"
        return agent.id[len(prefix) :] if agent.id.startswith(prefix) else agent.id

    @staticmethod
    def capabilities(agent: AgentORM) -> list[str]:
        return json.loads(agent.capabilities_json)
