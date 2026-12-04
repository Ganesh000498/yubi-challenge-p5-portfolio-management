"""Cash-flow agent: handles contributions/withdrawals and raises liquidity if needed.

Returns the net cash delta for the day and, when a withdrawal would overdraw the account, a
sell order that raises enough cash from liquid instruments first.
"""

from __future__ import annotations

from pm.domain.models import SELL, Client, Instrument, Order, Portfolio, Trade


class CashFlowAgent:
    def net_flow(self, client: Client, day: int) -> int:
        return sum(e.amount_paise for e in client.cash_flows if e.day == day)

    def propose(
        self,
        client: Client,
        portfolio: Portfolio,
        prices: dict[str, int],
        instruments: dict[str, Instrument],
        day: int,
    ) -> tuple[int, Order | None]:
        """Return (net_cash_delta_paise, order_to_raise_cash_or_None)."""
        net = self.net_flow(client, day)
        if net >= 0:
            return net, None

        shortfall = -(portfolio.cash_paise + net)
        if shortfall <= 0:
            return net, None

        # Sell liquid instruments (bond first, then others) to cover the shortfall.
        order_instruments = sorted(
            instruments.values(),
            key=lambda i: (0 if i.asset_class == "bond" else 1, i.instrument_id),
        )
        trades: list[Trade] = []
        remaining = shortfall
        for inst in order_instruments:
            price = prices[inst.instrument_id]
            lot = inst.lot_size
            held = portfolio.positions[inst.instrument_id].quantity if inst.instrument_id in portfolio.positions else 0
            q = remaining // price
            q = min(q, held)
            q = (q // lot) * lot
            if q > 0:
                trades.append(Trade(inst.instrument_id, SELL, q))
                remaining -= q * price
            if remaining <= 0:
                break

        order = Order(client.client_id, tuple(trades)) if trades else None
        return net, order