"""Report and chart generation (matplotlib, headless Agg backend).

Writes PNG charts to an output directory (default: reports/). Charts are generated from
actual run data only; no numbers are invented.
"""

from __future__ import annotations

from pathlib import Path
from typing import TYPE_CHECKING

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

from pm.agents.allocator import Allocator  # noqa: E402
from pm.backtest import baselines  # noqa: E402
from pm.compliance.rule_config import RuleSet, load_rules  # noqa: E402

if TYPE_CHECKING:
    from pm.backtest.runner import RunResult


def _aggregate_series(result: RunResult, ruleset: RuleSet) -> tuple[list[int], list[int], list[int]]:
    from pm.backtest.runner import INITIAL_CASH_PAISE, default_universe

    instruments = list(default_universe())
    n_days = result.summary.days
    managed = [
        sum(result.summary.history[c.client_id][d]["total"] for c in result.clients)
        for d in range(n_days)
    ]
    bh = [0] * n_days
    ew = [0] * n_days
    alloc = Allocator()
    for c in result.clients:
        weights = alloc.target_weights(c, ruleset)
        bh_s = baselines.buy_and_hold_series(instruments, result.prices_by_day, INITIAL_CASH_PAISE, weights)
        ew_s = baselines.equal_weight_series(instruments, result.prices_by_day, INITIAL_CASH_PAISE)
        for d in range(n_days):
            bh[d] += bh_s[d]
            ew[d] += ew_s[d]
    return managed, bh, ew


def generate_report(result: RunResult, out_dir: Path | str = "reports", ruleset: RuleSet | None = None) -> list[Path]:
    """Generate equity-curve and drawdown charts; return the written file paths."""
    ruleset = ruleset or load_rules()
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    managed, bh, ew = _aggregate_series(result, ruleset)
    days = list(range(len(managed)))

    fig, ax = plt.subplots(figsize=(9, 5))
    ax.plot(days, managed, label="managed", linewidth=1.5)
    ax.plot(days, bh, label="buy-and-hold", linewidth=1.0)
    ax.plot(days, ew, label="equal-weight", linewidth=1.0)
    ax.set_title("Aggregate portfolio value (paise)")
    ax.set_xlabel("day")
    ax.set_ylabel("value (paise)")
    ax.legend()
    fig.tight_layout()
    equity_path = out / "equity_curve.png"
    fig.savefig(equity_path, dpi=110)
    plt.close(fig)

    peak = managed[0]
    dd = []
    for v in managed:
        peak = max(peak, v)
        dd.append((peak - v) / peak if peak else 0.0)
    fig, ax = plt.subplots(figsize=(9, 4))
    ax.fill_between(days, dd, color="crimson", alpha=0.4)
    ax.set_title("Managed drawdown")
    ax.set_xlabel("day")
    ax.set_ylabel("drawdown")
    fig.tight_layout()
    dd_path = out / "drawdown.png"
    fig.savefig(dd_path, dpi=110)
    plt.close(fig)

    return [equity_path, dd_path]