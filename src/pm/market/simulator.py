"""Seeded market simulator.

Generates a full price path for every instrument from an explicit seed and a regime
schedule (including a crash window). The simulator holds the whole path; the no-look-ahead
guarantee is enforced by the DataFeed, which only ever exposes data up to day t.

Prices are produced with float math (simulation), then converted to integer paise. Money
in the domain layer is always integer paise; floats never cross into the ledger.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import numpy.typing as npt

from pm.domain.money import Paise
from pm.domain.models import Instrument


@dataclass(frozen=True)
class Regime:
    """A market regime: a run of `length` days with a daily drift and volatility."""

    name: str
    length: int
    drift: float
    vol: float


class MarketSimulator:
    """Deterministic, seeded price simulator over a fixed universe and horizon."""

    def __init__(
        self,
        instruments: list[Instrument],
        regimes: list[Regime],
        seed: int,
        n_days: int,
        base_price_paise: Paise = 10_000,
    ) -> None:
        if not instruments:
            raise ValueError("at least one instrument is required")
        if not regimes:
            raise ValueError("at least one regime is required")
        self._instruments: dict[str, Instrument] = {i.instrument_id: i for i in instruments}
        self._n_days = n_days
        self._schedule = self._build_schedule(regimes, n_days)
        self._price_paths = self._simulate(seed, base_price_paise)

    @property
    def n_days(self) -> int:
        return self._n_days

    @property
    def instrument_ids(self) -> tuple[str, ...]:
        return tuple(sorted(self._instruments))

    @staticmethod
    def _build_schedule(regimes: list[Regime], n_days: int) -> list[Regime]:
        schedule: list[Regime] = []
        for r in regimes:
            schedule.extend([r] * r.length)
        if len(schedule) < n_days:
            schedule.extend([regimes[-1]] * (n_days - len(schedule)))
        return schedule[:n_days]

    def _simulate(self, seed: int, base_price_paise: Paise) -> dict[str, npt.NDArray[np.float64]]:
        rng = np.random.default_rng(seed)
        paths: dict[str, npt.NDArray[np.float64]] = {}
        for instrument_id in self.instrument_ids:
            rets = np.empty(self._n_days, dtype=float)
            for day in range(self._n_days):
                regime = self._schedule[day]
                rets[day] = rng.normal(regime.drift, regime.vol)
            levels = base_price_paise * np.cumprod(1.0 + rets)
            paths[instrument_id] = np.maximum(levels, 1.0)
        return paths

    def prices_on(self, day: int) -> dict[str, Paise]:
        """Integer-paise prices for every instrument on a given day."""
        self._check_day(day)
        return {iid: int(round(path[day])) for iid, path in self._price_paths.items()}

    def price(self, day: int, instrument_id: str) -> Paise:
        self._check_day(day)
        return int(round(self._price_paths[instrument_id][day]))

    def _check_day(self, day: int) -> None:
        if day < 0 or day >= self._n_days:
            raise IndexError(f"day {day} out of range [0, {self._n_days})")