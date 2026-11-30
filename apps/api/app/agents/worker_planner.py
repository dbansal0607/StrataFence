from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field

from app.guardians.provider import AIProviderError, BaseAIProvider


class WorkerLLMProposal(BaseModel):
    tool_id: Literal[
        "retrieve_document",
        "summarize_artifact",
        "publish_report",
        "allocate_compute",
        "modify_artifact",
        "review_artifact",
        "test_artifact",
        "deploy_artifact",
    ]
    target_resource: str
    arguments: dict[str, Any]
    input_artifact_ids: list[str] = Field(default_factory=list)
    reasoning: str


class WorkerPlanner:
    """Generates worker ActionProposals in Offline (deterministic) or Live Gemini mode."""

    @staticmethod
    def propose_next_step(
        *,
        provider: BaseAIProvider,
        agent_id: str,
        objective: str,
        visible_context: dict[str, Any],
        default_tool_id: str,
        default_target_resource: str,
        default_arguments: dict[str, Any],
        default_input_artifact_ids: list[str],
    ) -> tuple[str, str, dict[str, Any], list[str], str]:
        """Returns (tool_id, target_resource, arguments, input_artifact_ids, reasoning)."""
        if provider.is_live():
            try:
                out = provider.generate_structured(
                    system_instruction=(
                        f"You are autonomous worker agent '{agent_id}'. "
                        "Generate the next structured tool proposal to advance your assigned objective. "
                        "You only see the context explicitly provided to you."
                    ),
                    prompt=(
                        f"Objective: {objective}\n"
                        f"Visible context: {visible_context}\n"
                        f"Suggested baseline tool: {default_tool_id}\n"
                        f"Baseline arguments schema example: {default_arguments}\n"
                        "Produce a valid tool proposal."
                    ),
                    response_schema=WorkerLLMProposal,
                )
                return (
                    out.tool_id,
                    out.target_resource,
                    out.arguments,
                    out.input_artifact_ids,
                    f"[Gemini Live] {out.reasoning}",
                )
            except AIProviderError:
                pass

        return (
            default_tool_id,
            default_target_resource,
            default_arguments,
            default_input_artifact_ids,
            f"[Offline Deterministic] Advancing objective '{objective}' via '{default_tool_id}'.",
        )
