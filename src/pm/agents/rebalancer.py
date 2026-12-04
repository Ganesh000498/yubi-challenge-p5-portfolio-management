"""Rebalancer: cost-aware trades to correct drift toward target weights.

Sells first (to free cash) then buys, skipping moves below a cost threshold. Quantities are
lot-aligned and buys are capped by available cash so the batch stays fundable. The gate still
validates compliance; the rebalancer only aims at targets.
"""

from __future__ import annotations

from decimal import Decimal

from pm.domain.models import BUY, SELL, Client, Instrument, Order, Portfolio, Trade

_DEFAULT_THRESHOLD = Decimal("0.01")  # skip moves smaller than 1% of portfolio


class Rebalancer:
    def __init__(self, cost_threshold_ratio: Decimal = _DEFAULT_THRESHOLD) -> None:
        self._threshold_ratio = cost_threshold_ratio

    def propose(
        self,
        client: Client,
        portfolio: Portfolio,
        prices: dict[str, int],
        instruments: dict[str, Instrument],
        target_weights: dict[str, Decimal],
        max_issuer_paise: int,
    ) -> Order | None:
        total = portfolio.market_value_paise(prices)
        if total <= 0:
            return None

        by_class: dict[str, list[str]] = {}
        current: dict[str, int] = {}
        issuer_value: dict[str, int] = {}
        for iid, pos in portfolio.positions.items():
            ac = instruments[iid].asset_class
            by_class.setdefault(ac, [])
            value = pos.quantity * prices[iid]
            current[ac] = current.get(ac, 0) + value
            issuer_value[instruments[iid].issuer] = issuer_value.get(instruments[iid].issuer, 0) + value
        for iid, inst in instruments.items():
            by_class.setdefault(inst.asset_class, [])
            if iid not in by_class[inst.asset_class]:
                by_class[inst.asset_class].append(iid)

        threshold = int(self._threshold_ratio * total)
        deltas = {
            ac: int(target_weights.get(ac, Decimal("0")) * total) - current.get(ac, 0)
            for ac in set(target_weights) | set(current)
        }

        trades: list[Trade] = []
        cash = portfolio.cash_paise

        for ac, delta in deltas.items():
            if ac == "cash" or delta >= -threshold:
                continue
            remaining = -delta
            for iid in by_class.get(ac, []):
                price = prices[iid]
                lot = instruments[iid].lot_size
                held = portfolio.positions[iid].quantity if iid in portfolio.positions else 0
                q = min(remaining // price, held)
                q = (q // lot) * lot
                if q > 0:
                    trades.append(Trade(iid, SELL, q))
                    cash += q * price
                    remaining -= q * price
                if remaining <= 0:
                    break

        for ac, delta in deltas.items():
            if ac == "cash" or delta <= threshold:
                continue
            remaining = delta
            for iid in by_class.get(ac, []):
                price = prices[iid]
                lot = instruments[iid].lot_size
                issuer = instruments[iid].issuer
                room = max_issuer_paise - issuer_value.get(issuer, 0)
                q = remaining // price
                q = min(q, room // price)
                q = (q // lot) * lot
                affordable = (cash // price // lot) * lot
                q = min(q, affordable)
                if q > 0:
                    trades.append(Trade(iid, BUY, q))
                    cash -= q * price
                    remaining -= q * price
                    issuer_value[issuer] = issuer_value.get(issuer, 0) + q * price
                if remaining <= 0:
                    break

        if not trades:
            return None
        return Order(client.client_id, tuple(trades))