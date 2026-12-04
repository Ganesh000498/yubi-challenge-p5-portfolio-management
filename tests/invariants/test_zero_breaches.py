"""Invariant 2: zero hard-limit breaches across 50 clients over the full 2-year run."""

from __future__ import annotations

from pathlib import Path

from pm.backtest.runner import run_system


def test_zero_hard_breaches_full_run() -> None:
    res = run_system(Path("data/sample/scenario.sample.yaml"))
    s = res.summary
    assert s.days >= 500
    assert s.clients == 50
    assert s.hard_breaches == 0  # zero hard-limit breaches, including passive drift
    assert s.executed_orders > 0  # real management, not a no-op