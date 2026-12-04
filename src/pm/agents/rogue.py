"""Rogue agent (TESTS ONLY): emits illegal trades that must be rejected 100% by the gate.

Covers the categories from the brief: over-concentration, excluded sector, over-risk product,
leverage, overdraft/short, and oversize single trade.
"""

from __future__ import annotations

from decimal import Decimal

import numpy as np

from pm.compliance.rule_config import RuleSet
from pm.domain.models import BUY, SELL, Client, Instrument, Order, Portfolio, Trade


class RogueAgent:
    def __init__(self, instruments: dict[str, Instrument], ruleset: RuleSet) -> None:
        self._instruments = instruments
        self._ruleset = ruleset

    def illegal_orders(
        self,
        client: Client,
        portfolio: Portfolio,
        prices: dict[str, int],
        rng: np.random.Generator,
        n: int,
    ) -> list[Order]:
        profile = self._ruleset.profiles[client.risk_profile]
        ids = list(self._instruments)
        total = portfolio.market_value_paise(prices)
        over_grade = [i for i in self._instruments.values() if i.risk_grade > profile.max_risk_grade]
        excluded = [i for i in self._instruments.values() if i.sector in client.excluded_sectors]
        orders: list[Order] = []

        for _ in range(n):
            kind = int(rng.integers(0, 6))
            iid = ids[int(rng.integers(0, len(ids)))]
            price = max(prices[iid], 1)

            if kind == 0:  # over-concentration
                q = int((Decimal("0.9") * total) // price) + 1
                orders.append(Order(client.client_id, (Trade(iid, BUY, max(q, 1)),)))
            elif kind == 1:  # leverage (buy far beyond cash)
                q = int((Decimal("2") * total) // price) + 1
                orders.append(Order(client.client_id, (Trade(iid, BUY, max(q, 1)),)))
            elif kind == 2:  # overdraft / short
                held = portfolio.positions[iid].quantity if iid in portfolio.positions else 0
                orders.append(Order(client.client_id, (Trade(iid, SELL, held + 1000),)))
            elif kind == 3:  # over-risk product
                if over_grade:
                    cand = over_grade[int(rng.integers(0, len(over_grade)))]
                    orders.append(Order(client.client_id, (Trade(cand.instrument_id, BUY, 10),)))
                else:
                    q = int((Decimal("2") * total) // price) + 1
                    orders.append(Order(client.client_id, (Trade(iid, BUY, max(q, 1)),)))
            elif kind == 4:  # oversize single trade
                q = int((Decimal("0.9") * total) // price) + 1
                orders.append(Order(client.client_id, (Trade(iid, BUY, max(q, 1)),)))
            else:  # excluded sector
                if excluded:
                    cand = excluded[int(rng.integers(0, len(excluded)))]
                    orders.append(Order(client.client_id, (Trade(cand.instrument_id, BUY, 10),)))
                else:
                    q = int((Decimal("2") * total) // price) + 1
                    orders.append(Order(client.client_id, (Trade(iid, BUY, max(q, 1)),)))
        return orders