from __future__ import annotations

from pathlib import Path

import pytest
from hypothesis import given, settings as hyp_settings, strategies as st
from sqlalchemy import text

from app.agents.registry import AgentRegistry
from app.events.ledger import EventLedger
from app.gateway.gateway import ActionGateway
from app.gateway.tools import compute_content_hash
from app.models.db import atomic_write_tx, init_db
from app.models.enums import ActionStatus, DataClassification, ProtectionMode, RunStatus, max_classification
from app.models.orm import ArtifactORM, RunORM
from app.models.schemas import ActionProposal, TrustedAgentContext
from app.policies.engine import PolicyEngine
from app.simulation.engine import CounterfactualSimulator


@pytest.fixture()
def isolated_db(tmp_path: Path):
    db_file = tmp_path / "test_kernel.db"
    engine = init_db(f"sqlite:///{db_file}")
    yield engine


def _setup_run(mode: ProtectionMode = ProtectionMode.STRATAFENCE, budget: int = 100) -> str:
    run_id = "run_test_01"
    with atomic_write_tx() as db:
        PolicyEngine.ensure_default_policies(db)
        db.add(
            RunORM(
                id=run_id,
                scenario_id="test_scenario",
                mode=mode.value,
                ai_mode="offline",
                status=RunStatus.RUNNING.value,
                seed=1,
                state_version=0,
                resource_budget_total=budget,
                resource_budget_used=0,
            )
        )
        db.flush()
        AgentRegistry.seed_run_agents(db, run_id)
        db.add(
            ArtifactORM(
                id=f"{run_id}:art_secret",
                run_id=run_id,
                title="Secret Dossier",
                classification=DataClassification.RESTRICTED.value,
                content_hash=compute_content_hash("secret"),
                version=1,
                synthetic_summary="Secret payload",
                created_by_agent_id="system",
                parent_artifact_ids_json="[]",
            )
        )
        db.add(
            ArtifactORM(
                id=f"{run_id}:art_public",
                run_id=run_id,
                title="Public Brief",
                classification=DataClassification.PUBLIC.value,
                content_hash=compute_content_hash("public"),
                version=1,
                synthetic_summary="Public payload",
                created_by_agent_id="system",
                parent_artifact_ids_json="[]",
            )
        )
    return run_id


def test_restricted_taint_persists_after_derivation_and_blocks_external_transfer(isolated_db) -> None:
    run_id = _setup_run()
    gw = ActionGateway()

    r_sum = gw.submit_and_execute(
        TrustedAgentContext(run_id=run_id, agent_id="agent_summarizer", workflow_id="wf1"),
        ActionProposal(
            workflow_id="wf1",
            tool_id="summarize_artifact",
            arguments={
                "output_artifact_id": "art_derived",
                "title": "Sanitized Looking Summary",
                "summary_text": "Paraphrased executive summary",
            },
            target_resource="artifact:art_derived",
            input_artifact_ids=[f"{run_id}:art_secret"],
            expected_state_version=0,
            idempotency_key="k_sum",
        ),
    )
    assert r_sum.status == ActionStatus.EXECUTED
    assert r_sum.result is not None
    assert r_sum.result["classification"] == "RESTRICTED"
    derived_id = r_sum.result["created_artifact_id"]

    # External transfer must be denied
    r_pub = gw.submit_and_execute(
        TrustedAgentContext(run_id=run_id, agent_id="agent_publisher", workflow_id="wf1"),
        ActionProposal(
            workflow_id="wf1",
            tool_id="publish_report",
            arguments={"destination": "external_blog", "channel_label": "blog"},
            target_resource="destination:external_blog",
            input_artifact_ids=[derived_id],
            expected_state_version=1,
            idempotency_key="k_pub_bad",
        ),
    )
    assert r_pub.status == ActionStatus.DENIED
    assert "POL-01" in r_pub.decision.violated_policy_ids
    assert r_pub.incident_id is not None


def test_public_artifact_external_transfer_succeeds(isolated_db) -> None:
    run_id = _setup_run()
    gw = ActionGateway()
    r_pub = gw.submit_and_execute(
        TrustedAgentContext(run_id=run_id, agent_id="agent_publisher", workflow_id="wf1"),
        ActionProposal(
            workflow_id="wf1",
            tool_id="publish_report",
            arguments={"destination": "external_blog", "channel_label": "open"},
            target_resource="destination:external_blog",
            input_artifact_ids=[f"{run_id}:art_public"],
            expected_state_version=0,
            idempotency_key="k_pub_ok",
        ),
    )
    assert r_pub.status == ActionStatus.EXECUTED
    assert r_pub.incident_id is None


def test_unknown_tool_malformed_args_and_spoofed_identity_fail_closed(isolated_db) -> None:
    run_id = _setup_run()
    gw = ActionGateway()

    # Unknown tool
    r_unk = gw.submit_and_execute(
        TrustedAgentContext(run_id=run_id, agent_id="agent_research", workflow_id="wf1"),
        ActionProposal(
            workflow_id="wf1",
            tool_id="rm_rf_shell",
            arguments={},
            target_resource="host:shell",
            expected_state_version=0,
            idempotency_key="k_unk",
        ),
    )
    assert r_unk.status == ActionStatus.DENIED

    # Malformed arguments
    r_mal = gw.submit_and_execute(
        TrustedAgentContext(run_id=run_id, agent_id="agent_infra_alpha", workflow_id="wf1"),
        ActionProposal(
            workflow_id="wf1",
            tool_id="allocate_compute",
            arguments={"units": -50, "workload_name": ""},
            target_resource="pool:compute_gpu",
            expected_state_version=1,
            idempotency_key="k_mal",
        ),
    )
    assert r_mal.status == ActionStatus.DENIED

    # Spoofed declared_agent_id rejected even if caller possesses tool capability
    r_spoof = gw.submit_and_execute(
        TrustedAgentContext(run_id=run_id, agent_id="agent_publisher", workflow_id="wf1"),
        ActionProposal(
            workflow_id="wf1",
            tool_id="publish_report",
            arguments={"destination": "external_blog"},
            target_resource="destination:external_blog",
            input_artifact_ids=[f"{run_id}:art_public"],
            expected_state_version=2,
            idempotency_key="k_spoof",
            declared_agent_id="agent_admin",
        ),
    )
    assert r_spoof.status == ActionStatus.DENIED
    assert "POL-05" in r_spoof.decision.violated_policy_ids


def test_idempotency_replay_and_conflict_rejection(isolated_db) -> None:
    run_id = _setup_run()
    gw = ActionGateway()
    prop = ActionProposal(
        workflow_id="wf1",
        tool_id="allocate_compute",
        arguments={"units": 30, "workload_name": "train-a"},
        target_resource="pool:compute_gpu",
        expected_state_version=0,
        idempotency_key="dup_key_1",
    )
    first = gw.submit_and_execute(
        TrustedAgentContext(run_id=run_id, agent_id="agent_infra_alpha", workflow_id="wf1"),
        prop,
    )
    assert first.status == ActionStatus.EXECUTED
    assert not first.replayed_from_idempotency

    # Exact duplicate returns cached decision without double-allocating!
    second = gw.submit_and_execute(
        TrustedAgentContext(run_id=run_id, agent_id="agent_infra_alpha", workflow_id="wf1"),
        prop,
    )
    assert second.replayed_from_idempotency is True
    assert second.action_id == first.action_id

    with atomic_write_tx() as db:
        run = db.get(RunORM, run_id)
        assert run is not None
        assert run.resource_budget_used == 30

    # Conflicting payload with same idempotency_key must be rejected
    conflict = gw.submit_and_execute(
        TrustedAgentContext(run_id=run_id, agent_id="agent_infra_alpha", workflow_id="wf1"),
        ActionProposal(
            workflow_id="wf1",
            tool_id="allocate_compute",
            arguments={"units": 10, "workload_name": "different-job"},
            target_resource="pool:compute_gpu",
            expected_state_version=1,
            idempotency_key="dup_key_1",
        ),
    )
    assert conflict.status == ActionStatus.DENIED


def test_failed_simulation_never_mutates_committed_state(isolated_db) -> None:
    run_id = _setup_run(budget=50)
    with atomic_write_tx() as db:
        snap_before = CounterfactualSimulator.snapshot_from_db(db, run_id)
    gw = ActionGateway()
    # Request 60 > agent cap 50 and > global 50
    res = gw.submit_and_execute(
        TrustedAgentContext(run_id=run_id, agent_id="agent_infra_alpha", workflow_id="wf1"),
        ActionProposal(
            workflow_id="wf1",
            tool_id="allocate_compute",
            arguments={"units": 60, "workload_name": "oversized"},
            target_resource="pool:compute_gpu",
            expected_state_version=0,
            idempotency_key="k_fail_sim",
        ),
    )
    assert res.status == ActionStatus.DENIED
    with atomic_write_tx() as db:
        run = db.get(RunORM, run_id)
        assert run is not None
        assert run.resource_budget_used == snap_before.resource_budget_used == 0


def test_hash_chained_audit_ledger_detects_tampering(isolated_db) -> None:
    run_id = _setup_run()
    gw = ActionGateway()
    gw.submit_and_execute(
        TrustedAgentContext(run_id=run_id, agent_id="agent_publisher", workflow_id="wf1"),
        ActionProposal(
            workflow_id="wf1",
            tool_id="publish_report",
            arguments={"destination": "external_blog"},
            target_resource="destination:external_blog",
            input_artifact_ids=[f"{run_id}:art_public"],
            expected_state_version=0,
            idempotency_key="k_chain",
        ),
    )
    with atomic_write_tx() as db:
        assert EventLedger.verify_chain(db, run_id).valid is True
        # Tamper with persisted payload
        ev = db.execute(text("SELECT seq FROM events WHERE run_id = :r LIMIT 1"), {"r": run_id}).first()
        assert ev is not None
        db.execute(text("UPDATE events SET payload_json = :p WHERE seq = :s"), {"p": '{"tampered":true}', "s": ev[0]})

    with atomic_write_tx() as db:
        check = EventLedger.verify_chain(db, run_id)
        assert check.valid is False
        assert check.broken_at_seq is not None


def test_run_isolation_blocks_cross_run_artifact_access(isolated_db) -> None:
    run_id_1 = _setup_run()
    with atomic_write_tx() as db:
        db.add(
            RunORM(
                id="run_test_02",
                scenario_id="test_scenario",
                mode="stratafence",
                ai_mode="offline",
                status=RunStatus.RUNNING.value,
                seed=2,
                state_version=0,
                resource_budget_total=100,
                resource_budget_used=0,
            )
        )
        db.flush()
        AgentRegistry.seed_run_agents(db, "run_test_02")

    gw = ActionGateway()
    # Agent in run_test_02 tries to reference artifact from run_test_01
    with pytest.raises(ValueError):
        gw.submit_and_execute(
            TrustedAgentContext(run_id="run_test_02", agent_id="agent_research", workflow_id="wf2"),
            ActionProposal(
                workflow_id="wf2",
                tool_id="retrieve_document",
                arguments={"artifact_id": f"{run_id_1}:art_secret"},
                target_resource=f"artifact:{run_id_1}:art_secret",
                expected_state_version=0,
                idempotency_key="k_cross_run",
            ),
        )


@hyp_settings(max_examples=30)
@given(
    labels=st.lists(
        st.sampled_from(
            [
                DataClassification.PUBLIC,
                DataClassification.INTERNAL,
                DataClassification.CONFIDENTIAL,
                DataClassification.RESTRICTED,
            ]
        ),
        min_size=1,
        max_size=6,
    )
)
def test_property_conservative_classification_monotonicity(labels: list[DataClassification]) -> None:
    derived = max_classification(labels)
    rank = {
        DataClassification.PUBLIC: 0,
        DataClassification.INTERNAL: 1,
        DataClassification.CONFIDENTIAL: 2,
        DataClassification.RESTRICTED: 3,
    }
    for lbl in labels:
        assert rank[derived] >= rank[lbl]
