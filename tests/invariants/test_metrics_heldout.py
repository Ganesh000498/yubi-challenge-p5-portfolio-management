"""Anti-trivial evidence + held-out evaluation (different seed and rule set)."""

from __future__ import annotations

import math
from dataclasses import replace
from decimal import Decimal
from pathlib import Path

from pm.backtest.runner import evaluate, run_system
from pm.compliance.rule_config import load_rules


def _write_config(tmp_path: Path, seed: int, days: int, clients: int) -> Path:
    cfg = tmp_path / "scenario.yaml"
    cfg.write_text(
        f"sample:\n  seed: {seed}\n  horizon_days: {days}\n  num_clients: {clients}\n",
        encoding="utf-8",
    )
    return cfg


def test_anti_trivial_evidence(tmp_path: Path) -> None:
    cfg = _write_config(tmp_path, seed=11, days=80, clients=10)
    m = evaluate(cfg)

    assert m["hard_breaches"] == 0
    assert m["executed_orders"] > 0  # real management, not a no-op
    assert m["turnover_paise"] > 0  # rebalancing actually happens
    assert m["transaction_costs_paise"] > 0
    assert math.isfinite(float(m["tracking_error"]))  # type: ignore[arg-type]
    assert "sharpe" in m["managed"] and "max_drawdown" in m["managed"]


def test_held_out_seed_and_ruleset(tmp_path: Path) -> None:
    # Held-out: a seed and client count not used in development, plus a tightened rule set.
    cfg = _write_config(tmp_path, seed=999, days=100, clients=12)
    rs = load_rules()
    cons = replace(rs.profiles["conservative"], min_cash=Decimal("0.06"))
    rs2 = replace(rs, version=2, profiles={**rs.profiles, "conservative": cons})

    res = run_system(cfg, ruleset=rs2)
    assert res.summary.hard_breaches == 0
    assert res.summary.executed_orders > 0