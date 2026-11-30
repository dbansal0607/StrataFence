from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Callable
from uuid import uuid4

import httpx
from pydantic import BaseModel, Field


class ActionProposalModel(BaseModel):
    workflow_id: str
    tool_id: str
    arguments: dict[str, Any] = Field(default_factory=dict)
    target_resource: str
    input_artifact_ids: list[str] = Field(default_factory=list)
    parent_event_ids: list[str] = Field(default_factory=list)
    expected_state_version: int = 0
    idempotency_key: str = Field(default_factory=lambda: f"sdk_{uuid4().hex[:12]}")
    timestamp: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


class GuardDecision(BaseModel):
    action_id: str
    run_id: str
    agent_id: str
    status: str
    decision: dict[str, Any]
    result: dict[str, Any] | None = None
    incident_id: str | None = None
    replayed_from_idempotency: bool = False


class StrataFenceGuard:
    """Client wrapper binding agent proposals to an authoritative StrataFence runtime session."""

    def __init__(
        self,
        *,
        base_url: str = "http://localhost:8000",
        admin_token: str,
        agent_id: str,
        run_id: str | None = None,
        timeout_seconds: float = 15.0,
    ) -> None:
        self._base_url = base_url.rstrip("/")
        self._headers = {"X-StrataFence-Admin-Token": admin_token}
        self._agent_id = agent_id
        self._run_id = run_id
        self._timeout = timeout_seconds

    def start_session(self, budget_total: int = 100) -> dict[str, Any]:
        with httpx.Client(timeout=self._timeout) as client:
            resp = client.post(
                f"{self._base_url}/api/v1/sdk/sessions",
                headers=self._headers,
                json={"budget_total": budget_total, "seed_restricted_doc": True},
            )
            resp.raise_for_status()
            data = resp.json()
            self._run_id = data["run_id"]
            return data

    @property
    def run_id(self) -> str:
        if not self._run_id:
            raise RuntimeError("No active StrataFence run_id. Call start_session() first.")
        return self._run_id

    def evaluate(self, proposal: ActionProposalModel) -> GuardDecision:
        """Evaluates AND atomically binds execution inside StrataFence's ActionGateway.

        Note: Standalone pre-checks without gateway-bound execution are vulnerable to TOCTOU/bypass.
        This method delegates directly to `/api/v1/sdk/execute` so evaluation and execution are atomic.
        """
        with httpx.Client(timeout=self._timeout) as client:
            resp = client.post(
                f"{self._base_url}/api/v1/sdk/execute",
                headers=self._headers,
                json={
                    "run_id": self.run_id,
                    "agent_id": self._agent_id,
                    "proposal": proposal.model_dump(mode="json"),
                },
            )
            resp.raise_for_status()
            return GuardDecision.model_validate(resp.json())

    def guarded_call(
        self,
        *,
        proposal: ActionProposalModel,
        local_side_effect: Callable[[GuardDecision], Any] | None = None,
    ) -> GuardDecision:
        """Executes `local_side_effect` ONLY when the StrataFence gateway returns EXECUTED/RECOVERED."""
        decision = self.evaluate(proposal)
        if decision.status in ("EXECUTED", "RECOVERED") and local_side_effect is not None:
            local_side_effect(decision)
        return decision
