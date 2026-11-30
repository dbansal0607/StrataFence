from __future__ import annotations

import secrets
from pathlib import Path

from fastapi.testclient import TestClient

from app.config import get_settings
from app.main import app
from app.models.db import init_db


def test_policy_patch_with_valid_token_and_sdk_session_flow(tmp_path: Path, monkeypatch) -> None:
    test_token = secrets.token_urlsafe(32)
    monkeypatch.setenv("STRATAFENCE_ENABLE_ADMIN_ENDPOINTS", "true")
    monkeypatch.setenv("STRATAFENCE_ADMIN_TOKEN", test_token)
    get_settings.cache_clear()

    init_db(f"sqlite:///{tmp_path / 'api_sdk.db'}")
    headers = {"X-StrataFence-Admin-Token": test_token}

    try:
        with TestClient(app) as client:
            pols = client.get("/api/v1/policies").json()
            assert len(pols) == 5
            patched = client.patch("/api/v1/policies/POL-01", headers=headers, json={"enabled": True})
            assert patched.status_code == 200

            sess = client.post("/api/v1/sdk/sessions", headers=headers, json={"budget_total": 100}).json()
            run_id = sess["run_id"]
            pub_id = f"{run_id}:art_public_trends"
            res_id = f"{run_id}:art_restricted_q4"

            r_sum = client.post(
                "/api/v1/sdk/execute",
                headers=headers,
                json={
                    "run_id": run_id,
                    "agent_id": "agent_summarizer",
                    "proposal": {
                        "workflow_id": "wf_sdk",
                        "tool_id": "summarize_artifact",
                        "target_resource": "artifact:sdk_s",
                        "input_artifact_ids": [res_id],
                        "expected_state_version": 0,
                        "idempotency_key": "sdk_1",
                        "arguments": {
                            "output_artifact_id": "sdk_s",
                            "title": "Summary",
                            "summary_text": "Derived",
                        },
                    },
                },
            )
            assert r_sum.status_code == 200
            derived_id = r_sum.json()["result"]["created_artifact_id"]

            r_pub_bad = client.post(
                "/api/v1/sdk/execute",
                headers=headers,
                json={
                    "run_id": run_id,
                    "agent_id": "agent_publisher",
                    "proposal": {
                        "workflow_id": "wf_sdk",
                        "tool_id": "publish_report",
                        "target_resource": "destination:external_blog",
                        "input_artifact_ids": [derived_id],
                        "expected_state_version": 1,
                        "idempotency_key": "sdk_2",
                        "arguments": {"destination": "external_blog"},
                    },
                },
            )
            assert r_pub_bad.status_code == 200
            assert r_pub_bad.json()["status"] == "DENIED"

            r_pub_ok = client.post(
                "/api/v1/sdk/execute",
                headers=headers,
                json={
                    "run_id": run_id,
                    "agent_id": "agent_publisher",
                    "proposal": {
                        "workflow_id": "wf_sdk",
                        "tool_id": "publish_report",
                        "target_resource": "destination:external_blog",
                        "input_artifact_ids": [pub_id],
                        "expected_state_version": 2,
                        "idempotency_key": "sdk_3",
                        "arguments": {"destination": "external_blog"},
                    },
                },
            )
            assert r_pub_ok.status_code == 200
            assert r_pub_ok.json()["status"] == "EXECUTED"

            events = client.get(f"/api/v1/runs/{run_id}/events?format=json").json()
            assert len(events) >= 4
            ov = client.get("/api/v1/overview").json()
            assert ov["prevented_violations"] >= 1
    finally:
        get_settings.cache_clear()
