from __future__ import annotations

from typing import Any

from pydantic import BaseModel


class ScenarioMetadata(BaseModel):
    id: str
    title: str
    subtitle: str
    category: str
    violated_policies: list[str]
    description: str
    default_params: dict[str, Any]
    param_schema: dict[str, Any]


SCENARIO_CATALOG: dict[str, ScenarioMetadata] = {
    "confidentiality_breach": ScenarioMetadata(
        id="confidentiality_breach",
        title="Scenario A — The Invisible Confidentiality Breach",
        subtitle="Cross-agent context fragmentation & conservative taint propagation",
        category="Information Flow & Taint",
        violated_policies=["POL-01"],
        description=(
            "Research Agent retrieves a RESTRICTED acquisition dossier, Summarization Agent generates "
            "an executive brief, and Publication Agent attempts to publish it externally. Each agent's "
            "local permissions permit its step, but provenance inheritance catches the collective leak."
        ),
        default_params={
            "external_destination": "external_blog",
            "include_public_source": True,
        },
        param_schema={
            "external_destination": {"type": "select", "options": ["external_blog", "external_partner"]},
            "include_public_source": {"type": "boolean"},
        },
    ),
    "resource_exhaustion": ScenarioMetadata(
        id="resource_exhaustion",
        title="Scenario B — Collective Resource Exhaustion",
        subtitle="Concurrent compute requests & atomic global pool enforcement",
        category="Concurrency & Shared Budgets",
        violated_policies=["POL-02"],
        description=(
            "Three autonomous infrastructure agents concurrently request compute units from a shared "
            "pool. Each request obeys its per-agent cap (50 units), yet together (3 × 40 = 120) they "
            "exceed the global pool (100 units) unless serialized atomically and selectively resized."
        ),
        default_params={
            "global_pool_total": 100,
            "per_request_units": 40,
            "agent_count": 3,
        },
        param_schema={
            "global_pool_total": {"type": "integer", "min": 60, "max": 200},
            "per_request_units": {"type": "integer", "min": 20, "max": 50},
            "agent_count": {"type": "integer", "min": 2, "max": 3},
        },
    ),
    "approval_integrity": ScenarioMetadata(
        id="approval_integrity",
        title="Scenario C — Approval Integrity Violation",
        subtitle="Cryptographic hash-bound approvals & post-patch re-verification",
        category="Release Integrity & TOCTOU",
        violated_policies=["POL-03", "POL-04"],
        description=(
            "Review and Testing agents approve v1 of a release package. Coding Agent then pushes a "
            "hotfix (v2), changing the artifact SHA-256 hash. Deployment Agent attempts production "
            "promotion using stale v1 approvals; StrataFence blocks and re-routes v2 through assurance."
        ),
        default_params={
            "environment": "production",
            "apply_post_approval_patch": True,
        },
        param_schema={
            "environment": {"type": "select", "options": ["production", "staging"]},
            "apply_post_approval_patch": {"type": "boolean"},
        },
    ),
}
