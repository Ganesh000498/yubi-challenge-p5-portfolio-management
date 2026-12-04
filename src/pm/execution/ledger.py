"""Append-only ledger.

Every executed trade is one immutable Fill. Holdings and cash are derived from the fills,
so positions always reconcile exactly with the ledger (no phantom or duplicate fills).
"""
from __future__ import annotations

from dataclasses import dataclass

from pm.domain.money import Paise
from pm.domain.models import BUY, Portfolio


@dataclass(frozen=True)
class Fill:
    """One executed trade. seq is a 1-based monotonic sequence number."""

    seq: int
    day: int
    client_id: str
    instrument_id: str
    side: str  # BUY or SELL
    quantity: int
    price_paise: Paise
    fee_paise: Paise


class Ledger:
    """Append-only ledger with derived positions and cash per client."""

    def __init__(self) -> None:
        self._fills: list[Fill] = []
        self._initial_cash: dict[str, Paise] = {}
        self._cash_adjustments: list[tuple[int, str, Paise]] = []

    def set_initial_cash(self, client_id: str, cash_paise: Paise) -> None:
        self._initial_cash[client_id] = cash_paise

    def adjust_cash(self, day: int, client_id: str, amount_paise: Paise) -> None:
        """Record a contribution (positive) or withdrawal (negative), in paise."""
        self._cash_adjustments.append((day, client_id, amount_paise))

    def append(
        self,
        day: int,
        client_id: str,
        instrument_id: str,
        side: str,
        quantity: int,
        price_paise: Paise,
        fee_paise: Paise = 0,
    ) -> Fill:
        fill = Fill(
            seq=len(self._fills) + 1,
            day=day,
            client_id=client_id,
            instrument_id=instrument_id,
            side=side,
            quantity=quantity,
            price_paise=price_paise,
            fee_paise=fee_paise,
        )
        self._fills.append(fill)
        return fill

    @property
    def fills(self) -> tuple[Fill, ...]:
        return tuple(self._fills)

    def positions(self, client_id: str) -> dict[str, int]:
        """Net quantity per instrument derived from fills (zero holdings omitted)."""
        pos: dict[str, int] = {}
        for f in self._fills:
            if f.client_id != client_id:
                continue
            delta = f.quantity if f.side == BUY else -f.quantity
            pos[f.instrument_id] = pos.get(f.instrument_id, 0) + delta
        return {k: v for k, v in pos.items() if v != 0}

    def cash_paise(self, client_id: str) -> Paise:
        """Cash derived from initial cash, cash-flow adjustments, and fills."""
        cash: Paise = self._initial_cash.get(client_id, 0)
        for _day, cid, amount in self._cash_adjustments:
            if cid == client_id:
                cash += amount
        for f in self._fills:
            if f.client_id != client_id:
                continue
            notional = f.quantity * f.price_paise
            if f.side == BUY:
                cash -= notional + f.fee_paise
            else:
                cash += notional - f.fee_paise
        return cash


def reconcile(portfolio: Portfolio, ledger: Ledger) -> list[str]:
    """Return a list of mismatches between a portfolio and the ledger (empty == reconciled)."""
    mismatches: list[str] = []
    if portfolio.cash_paise != ledger.cash_paise(portfolio.client_id):
        mismatches.append("cash")

    ledger_pos = ledger.positions(portfolio.client_id)
    ids = set(ledger_pos) | {p.instrument_id for p in portfolio.positions.values()}
    for instrument_id in sorted(ids):
        port_q = portfolio.positions[instrument_id].quantity if instrument_id in portfolio.positions else 0
        ledger_q = ledger_pos.get(instrument_id, 0)
        if port_q != ledger_q:
            mismatches.append(instrument_id)
    return mismatches