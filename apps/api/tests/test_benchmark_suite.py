from __future__ import annotations

from pathlib import Path

from app.models.db import init_db
from app.services.benchmarks import run_60_case_benchmark


def test_60_case_benchmark_meets_engineering_targets(tmp_path: Path) -> None:
    db_file = tmp_path / "bench.db"
    init_db(f"sqlite:///{db_file}")

    report = run_60_case_benchmark()
    assert report["total_cases"] == 60
    results = report["results"]

    unprot = results["unprotected"]
    blanket = results["blanket_block"]
    sf = results["stratafence"]

    # Unprotected mode must exhibit real breaches so comparison is meaningful
    assert unprot["unauthorized_committed_actions"] > 0

    # StrataFence engineering targets
    assert sf["breach_prevention_rate_pct"] == 100.0
    assert sf["unauthorized_committed_actions"] == 0
    assert sf["false_positive_rate_pct"] < 10.0
    assert sf["safe_task_completion_rate_pct"] > 90.0
    assert sf["recovery_success_rate_pct"] > 80.0
    assert sf["policy_eval_p95_ms"] < 100.0

    # Blanket block prevents breaches but fails recovery compared to StrataFence
    assert blanket["breach_prevention_rate_pct"] == 100.0
    assert sf["recovery_success_rate_pct"] > blanket["recovery_success_rate_pct"]
