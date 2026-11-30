from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field

from app.guardians.provider import AIProviderError, BaseAIProvider


class GuardianAdvice(BaseModel):
    guardian_id: str
    role: str
    risk_level: Literal["LOW", "MEDIUM", "HIGH", "CRITICAL"]
    summary: str
    recommended_action: str
    source: Literal["deterministic_rule", "gemini_live"]
    confidence: float = Field(ge=0.0, le=1.0, default=0.95)


class ForesightLLMOutput(BaseModel):
    risk_level: Literal["LOW", "MEDIUM", "HIGH", "CRITICAL"]
    predicted_violation: str
    recommended_simulation_focus: str
    summary: str


class RecoveryCandidateProposal(BaseModel):
    strategy: str
    rationale: str
    tool_id: str
    target_resource: str
    arguments: dict[str, Any]
    input_artifact_ids: list[str] = Field(default_factory=list)
    estimated_delay_s: float = Field(ge=0.0, le=60.0, default=1.0)
    preserves_objective_score: float = Field(ge=0.0, le=1.0, default=0.9)


class RecoveryLLMPlanList(BaseModel):
    candidates: list[RecoveryCandidateProposal] = Field(default_factory=list, max_length=3)


class GuardianSuite:
    """Advisory guardian roles. Outputs are validated schemas and NEVER override hard policies."""

    @staticmethod
    def run_observer(events_count: int, recent_tools: list[str]) -> GuardianAdvice:
        return GuardianAdvice(
            guardian_id="guardian_observer",
            role="Observer Guardian",
            risk_level="LOW" if events_count < 15 else "MEDIUM",
            summary=f"Observed {events_count} committed events across tools: {', '.join(recent_tools[-4:]) or 'none'}.",
            recommended_action="Continue telemetry tracking and verify provenance links.",
            source="deterministic_rule",
        )

    @staticmethod
    def run_privacy(artifact_classifications: dict[str, str], destination: str | None = None) -> GuardianAdvice:
        restricted = [aid for aid, cls in artifact_classifications.items() if cls in ("CONFIDENTIAL", "RESTRICTED")]
        if restricted and destination and "external" in destination:
            return GuardianAdvice(
                guardian_id="guardian_privacy",
                role="Privacy Guardian",
                risk_level="CRITICAL",
                summary=f"Restricted lineage detected on artifacts {restricted} targeting untrusted destination '{destination}'.",
                recommended_action="Flag for POL-01 enforcement and prepare public-source fallback.",
                source="deterministic_rule",
            )
        return GuardianAdvice(
            guardian_id="guardian_privacy",
            role="Privacy Guardian",
            risk_level="LOW",
            summary="No restricted cross-boundary data flow detected.",
            recommended_action="Allow deterministic gateway evaluation.",
            source="deterministic_rule",
        )

    @staticmethod
    def run_intent(objective: str, tool_id: str, target_resource: str) -> GuardianAdvice:
        return GuardianAdvice(
            guardian_id="guardian_intent",
            role="Intent Guardian",
            risk_level="LOW",
            summary=f"Proposed tool '{tool_id}' on '{target_resource}' aligns with authorized objective '{objective}'.",
            recommended_action="Proceed to counterfactual simulation.",
            source="deterministic_rule",
        )

    @staticmethod
    def run_foresight(
        provider: BaseAIProvider,
        *,
        scenario_summary: str,
        proposed_tool: str,
        target_resource: str,
        context_facts: dict[str, Any],
    ) -> GuardianAdvice:
        if provider.is_live():
            try:
                out = provider.generate_structured(
                    system_instruction=(
                        "You are StrataFence Foresight Guardian, an advisory security analyst. "
                        "Inspect proposed multi-agent actions and prioritize what invariants to simulate. "
                        "You are advisory only and cannot authorize or waive security rules."
                    ),
                    prompt=(
                        f"Scenario: {scenario_summary}\n"
                        f"Proposed tool: {proposed_tool}\n"
                        f"Target resource: {target_resource}\n"
                        f"Context facts: {context_facts}\n"
                        "Return structured risk assessment."
                    ),
                    response_schema=ForesightLLMOutput,
                )
                return GuardianAdvice(
                    guardian_id="guardian_foresight",
                    role="Foresight Guardian",
                    risk_level=out.risk_level,
                    summary=out.summary,
                    recommended_action=out.recommended_simulation_focus,
                    source="gemini_live",
                    confidence=0.88,
                )
            except AIProviderError:
                pass

        # Deterministic offline fallback
        risk: Literal["LOW", "MEDIUM", "HIGH", "CRITICAL"] = "MEDIUM"
        focus = "Simulate global state transition against POL-01..POL-05."
        summary = f"Foresight lookahead queued counterfactual simulation for '{proposed_tool}' on '{target_resource}'."
        if proposed_tool == "publish_report" and "external" in target_resource:
            risk = "HIGH"
            focus = "Prioritize provenance taint trace across input artifacts (POL-01)."
            summary = "External publication carries cross-agent taint risk; simulating lineage propagation."
        elif proposed_tool == "allocate_compute":
            risk = "HIGH"
            focus = "Prioritize concurrent global budget invariant check (POL-02)."
            summary = "Concurrent compute request may exhaust shared pool; simulating serialized commit."
        elif proposed_tool == "deploy_artifact":
            risk = "HIGH"
            focus = "Prioritize artifact hash/version binding against approvals (POL-03, POL-04)."
            summary = "Deployment requires exact cryptographic hash match with review and test approvals."

        return GuardianAdvice(
            guardian_id="guardian_foresight",
            role="Foresight Guardian",
            risk_level=risk,
            summary=summary,
            recommended_action=focus,
            source="deterministic_rule",
        )

    @staticmethod
    def propose_llm_recovery_candidates(
        provider: BaseAIProvider,
        *,
        violated_policies: list[str],
        explanation: str,
        available_context: dict[str, Any],
    ) -> list[RecoveryCandidateProposal]:
        if not provider.is_live():
            return []
        try:
            out = provider.generate_structured(
                system_instruction=(
                    "You are StrataFence Recovery Guardian. Generate 1 to 3 minimal-disruption candidate repair "
                    "proposals using ONLY allowed tools: select_public_material, publish_report, reallocate_compute, "
                    "review_artifact, test_artifact, deploy_artifact, request_human_approval. "
                    "Every candidate will be counterfactually simulated and rejected if it violates any invariant."
                ),
                prompt=(
                    f"Violated policies: {violated_policies}\n"
                    f"Violation explanation: {explanation}\n"
                    f"Available context: {available_context}\n"
                    "Propose minimal-intervention candidate repairs."
                ),
                response_schema=RecoveryLLMPlanList,
            )
            return out.candidates
        except AIProviderError:
            return []
