"""Invariant 5: same seed + config => byte-identical ledger and audit trail."""

from __future__ import annotations

from pathlib import Path

from pm.backtest.runner import run_system


def _write_config(tmp_path: Path, seed: int, days: int, clients: int) -> Path:
    cfg = tmp_path / "scenario.yaml"
    cfg.write_text(
        f"sample:\n  seed: {seed}\n  horizon_days: {days}\n  num_clients: {clients}\n",
        encoding="utf-8",
    )
    return cfg


def test_determinism(tmp_path: Path) -> None:
    cfg = _write_config(tmp_path, seed=5, days=60, clients=8)
    a = run_system(cfg)
    b = run_system(cfg)
    assert a.ledger.fills == b.ledger.fills
    assert a.audit.events == b.audit.events
    assert a.summary == b.summary