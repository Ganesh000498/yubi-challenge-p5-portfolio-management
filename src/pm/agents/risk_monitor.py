"""Risk monitor: soft-limit warnings, drawdown triggers, and de-risking proposals.

Produces sell-only cure orders that reduce over-limit issuers/sectors, drop over-grade
products, and raise cash when below the minimum. Sells are sized so they do not push an
asset class below its hard minimum or cash above its hard maximum. The gate still validates.
"""

from __future__ import annotations

from decimal import Decimal

from pm.compliance.rule_config import RuleSet
from pm.domain.models import SELL, Client, Instrument, Order, Portfolio, Trade


class RiskMonitor:
    def __init__(self, soft_fraction: Decimal = Decimal("0.2")) -> None:
        self._soft_fraction = soft_fraction

    def propose(
        self,
        client: Client,
        portfolio: Portfolio,
        ruleset: RuleSet,
        prices: dict[str, int],
        instruments: dict[str, Instrument],
    ) -> Order | None:
        total = portfolio.market_value_paise(prices)
        if total <= 0:
            return None
        profile = ruleset.profiles[client.risk_profile]

        ac_value: dict[str, int] = {"cash": portfolio.cash_paise}
        issuer_value: dict[str, int] = {}
        sector_value: dict[str, int] = {}
        held: dict[str, int] = {iid: p.quantity for iid, p in portfolio.positions.items()}
        for iid, q in held.items():
            inst = instruments[iid]
            value = q * prices[iid]
            ac_value[inst.asset_class] = ac_value.get(inst.asset_class, 0) + value
            issuer_value[inst.issuer] = issuer_value.get(inst.issuer, 0) + value
            sector_value[inst.sector] = sector_value.get(inst.sector, 0) + value

        max_issuer = profile.max_single_issuer * total
        max_sector = profile.max_sector * total
        # Cure at SOFT thresholds so there is room to sell before a hard breach can occur.
        soft_issuer = max_issuer * (Decimal("1") - self._soft_fraction)
        soft_sector = max_sector * (Decimal("1") - self._soft_fraction)
        bands = {ac: (b.min * total, b.max * total) for ac, b in profile.asset_class_bands.items()}
        cash_min = profile.min_cash * total
        cash_max = bands.get("cash", (Decimal("0"), total))[1]

        cash = portfolio.cash_paise
        sells: dict[str, int] = {}

        def add_sell(iid: str, q: int) -> None:
            nonlocal cash
            q = int(q)
            if q <= 0:
                return
            inst = instruments[iid]
            price = prices[iid]
            lot = inst.lot_size
            q = (q // lot) * lot
            ac = inst.asset_class
            if ac in bands:
                room = int(ac_value.get(ac, 0) - bands[ac][0])
                q = min(q, room // price if room > 0 else 0)
            room = int(cash_max - cash)
            q = min(q, room // price if room > 0 else 0)
            q = min(q, held.get(iid, 0))
            q = (q // lot) * lot
            if q <= 0:
                return
            sells[iid] = sells.get(iid, 0) + q
            held[iid] = held.get(iid, 0) - q
            cash += q * price
            ac_value[ac] = ac_value.get(ac, 0) - q * price
            issuer_value[inst.issuer] = issuer_value.get(inst.issuer, 0) - q * price
            sector_value[inst.sector] = sector_value.get(inst.sector, 0) - q * price

        # 0. Excluded sectors / asset classes: sell down to zero.
        for iid, q in list(held.items()):
            inst = instruments[iid]
            if q > 0 and (inst.sector in client.excluded_sectors or inst.asset_class in client.excluded_asset_classes):
                add_sell(iid, q)

        # 1. Over-grade products: sell down to zero.
        for iid, q in list(held.items()):
            if q > 0 and instruments[iid].risk_grade > profile.max_risk_grade:
                add_sell(iid, q)

        # 2. Issuer concentration: sell the excess above the soft cap.
        for issuer, value in list(issuer_value.items()):
            excess = int(value - soft_issuer)
            if excess > 0:
                for iid, q in held.items():
                    if q > 0 and instruments[iid].issuer == issuer:
                        add_sell(iid, excess // prices[iid] + 1)
                        if issuer_value.get(issuer, 0) <= soft_issuer:
                            break

        # 3. Sector concentration: sell the excess above the soft cap.
        for sector, value in list(sector_value.items()):
            excess = int(value - soft_sector)
            if excess > 0:
                for iid, q in held.items():
                    if q > 0 and instruments[iid].sector == sector:
                        add_sell(iid, excess // prices[iid] + 1)
                        if sector_value.get(sector, 0) <= soft_sector:
                            break

        # 4. Cash below minimum: raise from the largest overweight non-cash class.
        if cash < cash_min:
            deficit = int(cash_min - cash)
            for ac in sorted(ac_value, key=lambda a: ac_value[a], reverse=True):
                if ac == "cash" or ac_value[ac] <= bands.get(ac, (Decimal("0"), total))[0]:
                    continue
                for iid, q in held.items():
                    if q > 0 and instruments[iid].asset_class == ac:
                        add_sell(iid, deficit // prices[iid] + 1)
                        if cash >= cash_min:
                            break
                if cash >= cash_min:
                    break

        if not sells:
            return None
        trades = tuple(Trade(iid, SELL, q) for iid, q in sells.items() if q > 0)
        if not trades:
            return None
        return Order(client.client_id, trades)