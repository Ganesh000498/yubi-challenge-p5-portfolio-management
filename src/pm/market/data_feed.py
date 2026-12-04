"""No-look-ahead data feed.

Wraps a MarketSimulator and exposes ONLY data up to the current day t. The feed has a
one-way cursor: it can advance, but querying any day later than the current day raises
LookAheadError. This is the only object agents are allowed to read market data from.
"""
from __future__ import annotations

from pm.domain.money import Paise
from pm.market.simulator import MarketSimulator


class LookAheadError(RuntimeError):
    """Raised when code tries to read market data later than the current day."""


class DataFeed:
    """One-way, no-look-ahead view of the market."""

    def __init__(self, simulator: MarketSimulator) -> None:
        self._sim = simulator
        self._day = 0

    @property
    def day(self) -> int:
        return self._day

    def advance(self, day: int) -> None:
        """Move the cursor forward to `day` (never backwards, never past the horizon)."""
        if day < self._day:
            raise ValueError(f"cannot move backwards from day {self._day} to {day}")
        if day >= self._sim.n_days:
            raise IndexError(f"day {day} out of range [0, {self._sim.n_days})")
        self._day = day

    def prices(self, day: int | None = None) -> dict[str, Paise]:
        """Prices for `day` (default: current day). Never later than the current day."""
        return self._sim.prices_on(self._resolve(day))

    def price(self, instrument_id: str, day: int | None = None) -> Paise:
        """Price for one instrument on `day` (default: current day)."""
        return self._sim.price(self._resolve(day), instrument_id)

    def _resolve(self, day: int | None) -> int:
        d = self._day if day is None else day
        if d > self._day:
            raise LookAheadError(f"day {d} is in the future (current day {self._day})")
        return d