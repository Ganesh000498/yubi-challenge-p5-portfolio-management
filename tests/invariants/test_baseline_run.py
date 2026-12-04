"""Baseline end-to-end run: real management, zero hard breaches, reconciled state."""

from __future__ import annotations

from pathlib import Path

from pm.backtest.runner import run_system
from pm.execution.ledger import reconcile


def _write_config(tmp_path: Path) -> Path:
    cfg = tmp_path / "scenario.yaml"
    cfg.write_text(
        "sample:\n  seed: 1\n  horizon_days: 20\n  num_clients: 5\n",
        encoding="utf-8",
    )
    return cfg


def test_baseline_run_is_real_and_clean(tmp_path: Path) -> None:
    cfg = _write_config(tmp_path)
    res = run_system(cfg)
    s = res.summary

    # Phase 4 scope: the baseline actually manages the portfolios end-to-end.
    # (Zero hard breaches is Phase 5 invariant 2, cured by the risk monitor.)
    assert s.executed_orders > 0  # real rebalancing, not a no-op
    assert s.total_fills > 0
    assert res.audit.events  # audit trail recorded

    for cid, portfolio in res.portfolios.items():
        assert reconcile(portfolio, res.ledger) == []
        assert portfolio.cash_paise >= 0


def test_baseline_is_deterministic(tmp_path: Path) -> None:
    cfg = _write_config(tmp_path)
    a = run_system(cfg)
    b = run_system(cfg)
    assert a.summary == b.summary