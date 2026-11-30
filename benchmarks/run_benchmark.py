"""Runs the 60-case StrataFence seeded benchmark and writes benchmarks/latest_report.json."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "apps" / "api"))

from app.models.db import init_db  # noqa: E402
from app.services.benchmarks import run_60_case_benchmark  # noqa: E402


def main() -> None:
    bench_db = ROOT / "apps" / "api" / "data" / "bench_cli.db"
    if bench_db.exists():
        bench_db.unlink()
    init_db(f"sqlite:///{bench_db}")
    report = run_60_case_benchmark()
    out_path = ROOT / "benchmarks" / "latest_report.json"
    out_path.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
