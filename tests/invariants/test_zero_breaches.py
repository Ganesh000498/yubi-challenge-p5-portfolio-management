"""Invariant 2: zero hard-limit breaches across 50 clients over the full 2-year run.

Also asserts the one-command run completes in under 3 minutes (PDF mandate).
"""

from __future__ import annotations

import time
from pathlib import Path

from pm.backtest.runner import run_system


def test_zero_hard_breaches_full_run() -> None:
    t0 = time.perf_counter()
    res = run_system(Path("data/sample/scenario.sample.yaml"))
    elapsed = time.perf_counter() - t0
    s = res.summary
    assert s.days >= 500
    assert s.clients == 50
    assert s.hard_breaches == 0  # zero hard-limit breaches
    assert s.executed_orders > 0  # real management, not a no-op
    assert elapsed < 180.0  # one-command run under 3 minutes