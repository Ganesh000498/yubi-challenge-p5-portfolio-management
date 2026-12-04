"""Quantitative metrics: Sharpe, max drawdown, tracking error, turnover, costs.

All inputs are per-day series in integer paise (values) or Decimal/Fraction weights.
Returns are computed from integer-paise values; float is used only for the final
statistics (not for money or limit comparisons).
"""

from __future__ import annotations

import math
from typing import Sequence

from pm.domain.money import Paise
from pm.execution.ledger import Fill

PERIODS_PER_YEAR = 252


def simple_returns(values: Sequence[Paise]) -> list[float]:
    out: list[float] = []
    for prev, cur in zip(values, values[1:]):
        out.append((cur - prev) / prev if prev else 0.0)
    return out


def annualized_return(values: Sequence[Paise], periods: int = PERIODS_PER_YEAR) -> float:
    if len(values) < 2 or values[0] <= 0:
        return 0.0
    total = values[-1] / values[0]
    return float(total ** (periods / (len(values) - 1)) - 1.0)


def volatility(returns: Sequence[float], periods: int = PERIODS_PER_YEAR) -> float:
    if len(returns) < 2:
        return 0.0
    mean = sum(returns) / len(returns)
    var = sum((r - mean) ** 2 for r in returns) / (len(returns) - 1)
    return math.sqrt(var) * math.sqrt(periods)


def sharpe(returns: Sequence[float], periods: int = PERIODS_PER_YEAR, rf: float = 0.0) -> float:
    vol = volatility(returns, periods)
    if vol == 0:
        return 0.0
    mean = sum(returns) / len(returns) if returns else 0.0
    return (mean * periods - rf) / vol


def max_drawdown(values: Sequence[Paise]) -> float:
    """Return the maximum drawdown as a positive fraction (0.2 == 20% peak-to-trough)."""
    peak = values[0] if values else 0
    mdd = 0.0
    for v in values:
        peak = max(peak, v)
        if peak > 0:
            mdd = max(mdd, (peak - v) / peak)
    return mdd


def tracking_error(
    portfolio_weights: Sequence[dict[str, float]],
    target_weights: Sequence[dict[str, float]],
    periods: int = PERIODS_PER_YEAR,
) -> float:
    """Annualized tracking error from daily active weight differences."""
    diffs: list[float] = []
    for pw, tw in zip(portfolio_weights, target_weights):
        keys = set(pw) | set(tw)
        diffs.append(math.sqrt(sum((pw.get(k, 0.0) - tw.get(k, 0.0)) ** 2 for k in keys)))
    if len(diffs) < 2:
        return 0.0
    mean = sum(diffs) / len(diffs)
    var = sum((d - mean) ** 2 for d in diffs) / (len(diffs) - 1)
    return math.sqrt(var) * math.sqrt(periods)


def turnover_paise(fills: Sequence[Fill]) -> Paise:
    """Total traded notional (one-way) in paise."""
    return sum(f.quantity * f.price_paise for f in fills)


def transaction_costs_paise(fills: Sequence[Fill]) -> Paise:
    return sum(f.fee_paise for f in fills)