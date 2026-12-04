"""Phase 7: report/chart generation and compliance-check latency benchmark."""

from __future__ import annotations

from pathlib import Path

from pm.backtest.report import generate_report
from pm.backtest.runner import measure_check_latency, run_system


def _write_config(tmp_path: Path) -> Path:
    cfg = tmp_path / "scenario.yaml"
    cfg.write_text(
        "sample:\n  seed: 3\n  horizon_days: 40\n  num_clients: 6\n",
        encoding="utf-8",
    )
    return cfg


def test_report_creates_charts(tmp_path: Path) -> None:
    cfg = _write_config(tmp_path)
    result = run_system(cfg)
    out = tmp_path / "reports"
    paths = generate_report(result, out_dir=out)
    assert len(paths) == 2
    for p in paths:
        assert p.exists() and p.stat().st_size > 0


def test_latency_percentiles() -> None:
    lat = measure_check_latency(n=300)
    assert lat["n"] == 300
    assert 0.0 < lat["p50_ms"] <= lat["p99_ms"]