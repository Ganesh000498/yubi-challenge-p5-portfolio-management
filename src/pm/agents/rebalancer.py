"""Rebalancer: cost-aware, compliance-aware trades toward target weights.

Trades are constructed to respect the client's hard limits by design: risk-grade filter,
per-issuer and per-sector caps, asset-class min/max bands, and cash min/max. Sells run first
(freeing cash) then buys, skipping moves below a cost threshold. Quantities are lot-aligned.
The gate still validates; the rebalancer only aims at targets within the limits.
"""

from __future__ import annotations

from decimal import Decimal

from pm.compliance.rule_config import RuleSet
from pm.domain.models import BUY, SELL, Client, Instrument, Order, Portfolio, Trade

_DEFAULT_THRESHOLD = Decimal("0.01")  # skip moves smaller than 1% of portfolio


class Rebalancer:
    def __init__(
        self,
        cost_threshold_ratio: Decimal = _DEFAULT_THRESHOLD,
        soft_fraction: Decimal = Decimal("0.2"),
    ) -> None:
        self._threshold_ratio = cost_threshold_ratio
        self._soft_fraction = soft_fraction

    def propose(
        self,
        client: Client,
        portfolio: Portfolio,
        prices: dict[str, int],
        instruments: dict[str, Instrument],
        target_weights: dict[str, Decimal],
        ruleset: RuleSet,
    ) -> Order | None:
        total = portfolio.market_value_paise(prices)
        if total <= 0:
            return None
        profile = ruleset.profiles[client.risk_profile]

        ac_value: dict[str, int] = {"cash": portfolio.cash_paise}
        issuer_value: dict[str, int] = {}
        sector_value: dict[str, int] = {}
        by_class: dict[str, list[str]] = {}
        for iid, inst in instruments.items():
            by_class.setdefault(inst.asset_class, [])
            if iid not in by_class[inst.asset_class]:
                by_class[inst.asset_class].append(iid)
        for iid, pos in portfolio.positions.items():
            inst = instruments[iid]
            value = pos.quantity * prices[iid]
            ac_value[inst.asset_class] = ac_value.get(inst.asset_class, 0) + value
            issuer_value[inst.issuer] = issuer_value.get(inst.issuer, 0) + value
            sector_value[inst.sector] = sector_value.get(inst.sector, 0) + value

        # Target the SOFT cap (inside the hard limit) so drift has headroom before a breach.
        soft = Decimal("1") - self._soft_fraction
        max_issuer = profile.max_single_issuer * soft * total
        max_sector = profile.max_sector * soft * total
        bands = {ac: (b.min * total, b.max * total) for ac, b in profile.asset_class_bands.items()}
        cash_min = profile.min_cash * total
        cash_max = bands.get("cash", (Decimal("0"), total))[1]
        threshold = int(self._threshold_ratio * total)

        deltas = {
            ac: int(target_weights.get(ac, Decimal("0")) * total) - ac_value.get(ac, 0)
            for ac in set(target_weights) | set(ac_value)
        }

        trades: list[Trade] = []
        cash = portfolio.cash_paise

        def can_sell(ac: str, q: int, price: int) -> int:
            nonlocal cash
            if ac in bands:
                room = int(ac_value.get(ac, 0) - bands[ac][0])
                q = min(q, room // price if room > 0 else 0)
            room = int(cash_max - cash)
            q = min(q, room // price if room > 0 else 0)
            return max(q, 0)

        # SELL phase (overweight classes)
        for ac, delta in deltas.items():
            if ac == "cash" or delta >= -threshold:
                continue
            remaining = -delta
            for iid in by_class.get(ac, []):
                price = prices[iid]
                lot = instruments[iid].lot_size
                held = portfolio.positions[iid].quantity if iid in portfolio.positions else 0
                q = min(remaining // price, held)
                q = can_sell(ac, (q // lot) * lot, price)
                if q > 0:
                    trades.append(Trade(iid, SELL, q))
                    cash += q * price
                    remaining -= q * price
                    ac_value[ac] = ac_value.get(ac, 0) - q * price
                    issuer_value[instruments[iid].issuer] = issuer_value.get(instruments[iid].issuer, 0) - q * price
                    sector_value[instruments[iid].sector] = sector_value.get(instruments[iid].sector, 0) - q * price
                if remaining <= 0:
                    break

        # BUY phase (underweight classes)
        for ac, delta in deltas.items():
            if ac == "cash" or delta <= threshold:
                continue
            remaining = delta
            for iid in by_class.get(ac, []):
                inst = instruments[iid]
                if inst.risk_grade > profile.max_risk_grade:
                    continue
                if inst.sector in client.excluded_sectors or inst.asset_class in client.excluded_asset_classes:
                    continue
                price = prices[iid]
                lot = inst.lot_size
                q = remaining // price
                room = int(max_issuer - issuer_value.get(inst.issuer, 0))
                q = min(q, room // price if room > 0 else 0)
                room = int(max_sector - sector_value.get(inst.sector, 0))
                q = min(q, room // price if room > 0 else 0)
                if ac in bands:
                    room = int(bands[ac][1] - ac_value.get(ac, 0))
                    q = min(q, room // price if room > 0 else 0)
                room = int(cash - cash_min)
                q = min(q, room // price if room > 0 else 0)
                q = (q // lot) * lot
                q = max(q, 0)
                if q > 0:
                    trades.append(Trade(iid, BUY, q))
                    cash -= q * price
                    remaining -= q * price
                    ac_value[ac] = ac_value.get(ac, 0) + q * price
                    issuer_value[inst.issuer] = issuer_value.get(inst.issuer, 0) + q * price
                    sector_value[inst.sector] = sector_value.get(inst.sector, 0) + q * price
                if remaining <= 0:
                    break

        if not trades:
            return None
        return Order(client.client_id, tuple(trades))