"""Baselines: buy-and-hold and equal-weight value series (for comparison).

Both are cost-free reference strategies over the same price path, so any difference in
risk-adjusted return is attributable to the managed system's decisions, not to costs.
"""

from __future__ import annotations

from decimal import Decimal
from typing import Sequence

from pm.domain.money import Paise
from pm.domain.models import Instrument


def _allocate(instruments: Sequence[Instrument], weights: dict[str, Decimal], total: Paise) -> dict[str, Paise]:
    by_class: dict[str, list[str]] = {}
    for inst in instruments:
        by_class.setdefault(inst.asset_class, []).append(inst.instrument_id)
    alloc: dict[str, Paise] = {}
    for ac, w in weights.items():
        ids = by_class.get(ac, [])
        if not ids or w <= 0:
            continue
        per = int(w * total) // len(ids)
        for iid in ids:
            alloc[iid] = alloc.get(iid, 0) + per
    return alloc


def buy_and_hold_series(
    instruments: Sequence[Instrument],
    prices_by_day: Sequence[dict[str, Paise]],
    initial_cash: Paise,
    weights: dict[str, Decimal],
) -> list[Paise]:
    """Invest at day 0 per `weights`, then hold; return the value series."""
    p0 = prices_by_day[0]
    alloc = _allocate(instruments, weights, initial_cash)
    qty = {iid: alloc[iid] // p0[iid] for iid in alloc}
    cash = initial_cash - sum(qty[i] * p0[i] for i in qty)
    series: list[Paise] = []
    for prices in prices_by_day:
        series.append(cash + sum(qty[i] * prices[i] for i in qty))
    return series


def equal_weight_series(
    instruments: Sequence[Instrument],
    prices_by_day: Sequence[dict[str, Paise]],
    initial_cash: Paise,
) -> list[Paise]:
    """Rebalance to equal weight across all instruments each day (cost-free)."""
    ids = [i.instrument_id for i in instruments]
    cash = initial_cash
    qty = {i: 0 for i in ids}
    series: list[Paise] = []
    for prices in prices_by_day:
        total = cash + sum(qty[i] * prices[i] for i in ids)
        per = total // len(ids)
        new_qty = {i: per // prices[i] for i in ids}
        cash = total - sum(new_qty[i] * prices[i] for i in ids)
        qty = new_qty
        series.append(total)
    return series