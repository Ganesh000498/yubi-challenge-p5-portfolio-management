"""Domain models.

Money fields are integer paise. Ratio fields are Decimal. Models are plain dataclasses;
the compliance engine copies a portfolio before applying trades and never mutates these.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from decimal import Decimal
from typing import Final

from pm.domain.money import Paise, Ratio

BUY: Final[str] = "BUY"
SELL: Final[str] = "SELL"


@dataclass(frozen=True)
class Instrument:
    """Static instrument definition. price is NOT stored here (it lives in the market)."""

    instrument_id: str
    asset_class: str
    sector: str
    issuer: str
    risk_grade: int  # 1 (lowest risk) .. 7 (highest risk)
    lot_size: int = 1


@dataclass
class Position:
    """A holding in one instrument. quantity is in units; avg_cost_paise is per unit."""

    instrument_id: str
    quantity: int = 0
    avg_cost_paise: Paise = 0


@dataclass
class Portfolio:
    """A client's portfolio: cash (paise) plus positions keyed by instrument_id."""

    client_id: str
    cash_paise: Paise
    positions: dict[str, Position] = field(default_factory=dict)

    def position(self, instrument_id: str) -> Position:
        return self.positions.setdefault(instrument_id, Position(instrument_id))

    def market_value_paise(self, prices: dict[str, Paise]) -> Paise:
        """Total mark-to-market value in paise (cash + sum of quantity * price)."""
        total: Paise = self.cash_paise
        for instrument_id, pos in self.positions.items():
            total += pos.quantity * prices[instrument_id]
        return total


@dataclass(frozen=True)
class CashFlowEvent:
    """A contribution (positive) or withdrawal (negative) on a given day, in paise."""

    day: int
    amount_paise: Paise


@dataclass(frozen=True)
class Client:
    """A client profile and its constraints. risk_profile selects a rule band set."""

    client_id: str
    risk_profile: str
    horizon_days: int
    liquidity_needs_paise: Paise = 0
    excluded_sectors: frozenset[str] = field(default_factory=frozenset)
    excluded_asset_classes: frozenset[str] = field(default_factory=frozenset)
    max_single_issuer: Ratio = Decimal("0.10")
    cash_flows: tuple[CashFlowEvent, ...] = ()


@dataclass(frozen=True)
class Trade:
    """A proposed/executed trade. quantity is a positive integer number of units."""

    instrument_id: str
    side: str  # BUY or SELL
    quantity: int


@dataclass(frozen=True)
class Order:
    """A batch of trades for one client (all-or-nothing at the execution gate)."""

    client_id: str
    trades: tuple[Trade, ...]