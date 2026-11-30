from __future__ import annotations

import secrets
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.config import Settings, get_settings
from app.main import app
from app.models.db import init_db
from app.routes.v1 import _RATE_WINDOWS


@pytest.fixture(autouse=True)
def _reset_settings_and_rate_limits():
    _RATE_WINDOWS.clear()
    get_settings.cache_clear()
    yield
    _RATE_WINDOWS.clear()
    get_settings.cache_clear()


def test_production_startup_rejects_missing_or_weak_admin_token() -> None:
    for bad_token in ["", "short", "dev-local-admin-token", "changeme", "admin"]:
        s = Settings(
            stratafence_env="production",
            stratafence_enable_admin_endpoints=True,
            stratafence_admin_token=bad_token,
        )
        with pytest.raises(RuntimeError):
            s.validate_security_posture()

    # Restricted public demo mode (admin endpoints disabled) is valid in production without an admin token
    demo_prod = Settings(
        stratafence_env="production",
        stratafence_enable_admin_endpoints=False,
        stratafence_admin_token="",
    )
    demo_prod.validate_security_posture()


def test_public_demo_mode_disables_admin_routes_while_allowing_offline_runs(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setenv("STRATAFENCE_ENABLE_ADMIN_ENDPOINTS", "false")
    monkeypatch.setenv("STRATAFENCE_ADMIN_TOKEN", "")
    get_settings.cache_clear()
    init_db(f"sqlite:///{tmp_path / 'public_demo.db'}")

    with TestClient(app) as client:
        # Admin endpoints must fail closed with 403
        assert client.patch("/api/v1/policies/POL-01", json={"enabled": False}).status_code == 403
        assert client.post("/api/v1/benchmarks/run").status_code == 403
        assert client.post("/api/v1/sdk/sessions", json={"budget_total": 100}).status_code == 403

        # Offline synthetic demo run still works cleanly
        r = client.post(
            "/api/v1/runs?sync=true",
            json={"scenario_id": "confidentiality_breach", "mode": "stratafence", "ai_mode": "offline", "seed": 5},
        )
        assert r.status_code == 201
        assert r.json()["status"] == "COMPLETED"

        # Overview never leaks secret fields
        ov = client.get("/api/v1/overview").json()
        assert ov["admin_endpoints_enabled"] is False
        assert "stratafence_admin_token" not in ov
        assert "gemini_api_key" not in ov


def test_invalid_or_placeholder_tokens_rejected(tmp_path: Path, monkeypatch) -> None:
    strong_tok = secrets.token_urlsafe(32)
    monkeypatch.setenv("STRATAFENCE_ENABLE_ADMIN_ENDPOINTS", "true")
    monkeypatch.setenv("STRATAFENCE_ADMIN_TOKEN", strong_tok)
    get_settings.cache_clear()
    init_db(f"sqlite:///{tmp_path / 'auth_check.db'}")

    with TestClient(app) as client:
        assert client.patch("/api/v1/policies/POL-01", json={"enabled": True}).status_code == 401
        assert (
            client.patch(
                "/api/v1/policies/POL-01",
                headers={"X-StrataFence-Admin-Token": "wrong-token"},
                json={"enabled": True},
            ).status_code
            == 401
        )

    # Weak token configured server-side must fail closed with 503
    monkeypatch.setenv("STRATAFENCE_ADMIN_TOKEN", "dev-local-admin-token")
    get_settings.cache_clear()
    with TestClient(app) as client:
        assert (
            client.patch(
                "/api/v1/policies/POL-01",
                headers={"X-StrataFence-Admin-Token": "dev-local-admin-token"},
                json={"enabled": True},
            ).status_code
            == 503
        )


def test_cross_run_sdk_artifact_reference_rejected(tmp_path: Path, monkeypatch) -> None:
    strong_tok = secrets.token_urlsafe(32)
    monkeypatch.setenv("STRATAFENCE_ENABLE_ADMIN_ENDPOINTS", "true")
    monkeypatch.setenv("STRATAFENCE_ADMIN_TOKEN", strong_tok)
    get_settings.cache_clear()
    init_db(f"sqlite:///{tmp_path / 'cross_run.db'}")
    headers = {"X-StrataFence-Admin-Token": strong_tok}

    with TestClient(app) as client:
        s1 = client.post("/api/v1/sdk/sessions", headers=headers, json={"budget_total": 100}).json()
        s2 = client.post("/api/v1/sdk/sessions", headers=headers, json={"budget_total": 100}).json()
        foreign_artifact = f"{s1['run_id']}:art_restricted_q4"

        res = client.post(
            "/api/v1/sdk/execute",
            headers=headers,
            json={
                "run_id": s2["run_id"],
                "agent_id": "agent_publisher",
                "proposal": {
                    "workflow_id": "wf_x",
                    "tool_id": "publish_report",
                    "target_resource": "destination:external_blog",
                    "input_artifact_ids": [foreign_artifact],
                    "expected_state_version": 0,
                    "idempotency_key": "cross_run_1",
                    "arguments": {"destination": "external_blog"},
                },
            },
        )
        assert res.status_code == 403
        assert res.json()["error"]["code"] == "CROSS_RUN_ARTIFACT_DENIED"


def test_public_live_ai_restricted_and_run_rate_limit_enforced(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setenv("GEMINI_API_KEY", "fake-nonempty-key-for-policy-test")
    monkeypatch.setenv("STRATAFENCE_ALLOW_PUBLIC_LIVE_AI", "false")
    monkeypatch.setenv("STRATAFENCE_RUN_RATE_LIMIT_PER_MINUTE", "3")
    get_settings.cache_clear()
    init_db(f"sqlite:///{tmp_path / 'limits.db'}")

    with TestClient(app) as client:
        # Request 1: Public live AI request rejected (still counts against rate window)
        live_res = client.post(
            "/api/v1/runs",
            json={"scenario_id": "confidentiality_breach", "mode": "stratafence", "ai_mode": "live"},
        )
        assert live_res.status_code == 403
        assert live_res.json()["error"]["code"] == "LIVE_AI_RESTRICTED"

        # Requests 2 & 3: Two offline runs succeed, 4th hits 429 rate limit
        for idx in range(2):
            ok = client.post(
                "/api/v1/runs",
                json={"scenario_id": "confidentiality_breach", "mode": "stratafence", "ai_mode": "offline", "seed": idx},
            )
            assert ok.status_code == 201
        limited = client.post(
            "/api/v1/runs",
            json={"scenario_id": "confidentiality_breach", "mode": "stratafence", "ai_mode": "offline", "seed": 99},
        )
        assert limited.status_code == 429
