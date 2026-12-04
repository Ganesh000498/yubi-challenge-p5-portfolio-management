"""Invariant 8: the data feed never returns data later than day t (poisoned-future test)."""

import pytest

from pm.domain.models import Instrument
from pm.market.data_feed import DataFeed, LookAheadError
from pm.market.simulator import MarketSimulator, Regime


def _build() -> MarketSimulator:
    instruments = [
        Instrument("a", "equity", "tech", "iss", 5, 1),
        Instrument("b", "bond", "gov", "gov", 2, 1),
    ]
    regimes = [
        Regime("bull", 50, 0.001, 0.01),
        Regime("crash", 10, -0.02, 0.05),
        Regime("recovery", 40, 0.001, 0.01),
    ]
    return MarketSimulator(instruments, regimes, seed=7, n_days=100)


def test_feed_does_not_leak_poisoned_future() -> None:
    sim = _build()
    t = 10
    recorded = sim.prices_on(t)

    for path in sim._price_paths.values():
        path[t + 5] = 999_999

    feed = DataFeed(sim)
    feed.advance(t)
    assert feed.prices() == recorded
    with pytest.raises(LookAheadError):
        feed.prices(t + 1)


def test_feed_rejects_backwards_and_beyond_horizon() -> None:
    sim = _build()
    feed = DataFeed(sim)
    feed.advance(5)
    with pytest.raises(ValueError):
        feed.advance(4)
    with pytest.raises(IndexError):
        feed.advance(sim.n_days)


def test_simulator_is_deterministic_for_a_seed() -> None:
    a, b = _build(), _build()
    for day in (0, 5, 50, 99):
        assert a.prices_on(day) == b.prices_on(day)


def test_crash_window_produces_a_drawdown() -> None:
    sim = _build()
    start = sim.price(0, "a")
    trough = min(sim.price(d, "a") for d in range(50, 60))
    assert trough < start