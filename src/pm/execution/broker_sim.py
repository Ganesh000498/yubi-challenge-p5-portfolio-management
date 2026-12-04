"""Broker simulator: lot sizes, transaction costs, and cash settlement.

Trades are assumed to be lot-aligned (agents produce lot-aligned quantities); the broker
validates the whole batch up front so a bad batch fails before any fill is written
(batch-atomic). Fees are computed on notional with a floor, rounded to whole paise.
"""
from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
from typing import Final

from pm.domain.money import Paise, Ratio, apply_ratio
from pm.domain.models import BUY, Instrument, Portfolio, Position, Trade
from pm.execution.ledger import Ledger

DEFAULT_BPS: Final[Ratio] = Decimal("0.0010")  # 10 bps
DEFAULT_MIN_FEE: Final[Paise] = 1000  # 10 rupees


@dataclass(frozen=True)
class CostModel:
    bps: Ratio = DEFAULT_BPS
    min_fee_paise: Paise = DEFAULT_MIN_FEE


class BrokerSimulator:
    """Executes an approved, lot-aligned batch and appends fills to the ledger."""

    def __init__(self, instruments: dict[str, Instrument], cost: CostModel | None = None) -> None:
        self._instruments = instruments
        self._cost = cost or CostModel()

    def _validate(self, trades: tuple[Trade, ...], prices: dict[str, Paise]) -> None:
        for t in trades:
            if t.quantity <= 0:
                raise ValueError(f"non-positive quantity for {t.instrument_id}")
            if t.instrument_id not in prices:
                raise KeyError(f"no price for {t.instrument_id}")
            lot = self._instruments[t.instrument_id].lot_size
            if t.quantity % lot != 0:
                raise ValueError(f"quantity {t.quantity} not lot-aligned (lot {lot}) for {t.instrument_id}")

    def execute(
        self,
        day: int,
        portfolio: Portfolio,
        trades: tuple[Trade, ...],
        prices: dict[str, Paise],
        ledger: Ledger,
    ) -> Portfolio:
        """Return a NEW portfolio with fills applied and appended to the ledger (atomic)."""
        self._validate(trades, prices)

        new = Portfolio(
            client_id=portfolio.client_id,
            cash_paise=portfolio.cash_paise,
            positions={iid: Position(p.instrument_id, p.quantity, p.avg_cost_paise)
                       for iid, p in portfolio.positions.items()},
        )

        for t in trades:
            price = prices[t.instrument_id]
            notional = t.quantity * price
            fee = max(apply_ratio(notional, self._cost.bps), self._cost.min_fee_paise)
            pos = new.position(t.instrument_id)
            if t.side == BUY:
                new.cash_paise -= notional + fee
                total_cost = pos.avg_cost_paise * pos.quantity + notional + fee
                pos.quantity += t.quantity
                pos.avg_cost_paise = total_cost // pos.quantity if pos.quantity else 0
            else:
                new.cash_paise += notional - fee
                pos.quantity -= t.quantity
                if pos.quantity == 0:
                    pos.avg_cost_paise = 0
            ledger.append(
                day=day,
                client_id=new.client_id,
                instrument_id=t.instrument_id,
                side=t.side,
                quantity=t.quantity,
                price_paise=price,
                fee_paise=fee,
            )
        return new