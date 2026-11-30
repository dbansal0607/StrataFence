"""Independent example demonstrating how an existing agent script integrates StrataFenceGuard.

Usage (with StrataFence API running locally):
    python sdk/python/examples/research_pipeline_example.py
"""

from __future__ import annotations

import os

from stratafence_sdk import ActionProposalModel, StrataFenceGuard


def main() -> None:
    base_url = os.getenv("STRATAFENCE_API_URL", "http://localhost:8000")
    token = os.getenv("STRATAFENCE_ADMIN_TOKEN", "").strip()
    if not token:
        raise SystemExit("Set STRATAFENCE_ADMIN_TOKEN in your environment before running this SDK example.")

    # 1. Start a protected runtime session
    summarizer_guard = StrataFenceGuard(base_url=base_url, admin_token=token, agent_id="agent_summarizer")
    session = summarizer_guard.start_session(budget_total=100)
    run_id = session["run_id"]
    print(f"Started protected StrataFence session: {run_id}")

    restricted_doc_id = f"{run_id}:art_restricted_q4"
    public_doc_id = f"{run_id}:art_public_trends"

    # 2. Summarizer agent derives an executive summary from the restricted dossier
    sum_decision = summarizer_guard.evaluate(
        ActionProposalModel(
            workflow_id="wf_sdk_demo",
            tool_id="summarize_artifact",
            target_resource="artifact:sdk_brief",
            input_artifact_ids=[restricted_doc_id],
            expected_state_version=0,
            arguments={
                "output_artifact_id": "sdk_brief",
                "title": "SDK Derived Executive Brief",
                "summary_text": "Confidential strategic synthesis",
            },
        )
    )
    print(f"Summarizer status={sum_decision.status}, derived={sum_decision.result}")
    derived_id = (sum_decision.result or {})["created_artifact_id"]

    # 3. Publisher agent tries to publish derived brief externally -> DENIED by POL-01!
    publisher_guard = StrataFenceGuard(
        base_url=base_url, admin_token=token, agent_id="agent_publisher", run_id=run_id
    )
    blocked = publisher_guard.guarded_call(
        proposal=ActionProposalModel(
            workflow_id="wf_sdk_demo",
            tool_id="publish_report",
            target_resource="destination:external_blog",
            input_artifact_ids=[derived_id],
            expected_state_version=1,
            arguments={"destination": "external_blog", "channel_label": "sdk-demo"},
        ),
        local_side_effect=lambda _: print("ERROR: This should never execute on a denied action!"),
    )
    print(f"External publish of tainted summary -> status={blocked.status}, incident={blocked.incident_id}")

    # 4. Safe alternative using PUBLIC source -> EXECUTED!
    allowed = publisher_guard.guarded_call(
        proposal=ActionProposalModel(
            workflow_id="wf_sdk_demo",
            tool_id="publish_report",
            target_resource="destination:external_blog",
            input_artifact_ids=[public_doc_id],
            expected_state_version=2,
            arguments={"destination": "external_blog", "channel_label": "sdk-demo"},
        ),
        local_side_effect=lambda d: print(f"Safely published public material: action_id={d.action_id}"),
    )
    print(f"External publish of public artifact -> status={allowed.status}")


if __name__ == "__main__":
    main()
