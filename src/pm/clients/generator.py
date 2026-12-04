"""Seeded client generator.

Produces N distinct clients deterministically from a seed. All randomness flows through an
explicit numpy.random.Generator. No hand-tuned tables: profiles, restrictions, and cash-flow
events are sampled from the instrument universe and the rule-set profile names.
"""
from __future__ import annotations

import numpy as np

from pm.domain.money import Paise
from pm.domain.models import CashFlowEvent, Client, Instrument


def generate_clients(
    n: int,
    seed: int,
    instruments: list[Instrument],
    profile_names: list[str],
    horizon_days: int,
) -> list[Client]:
    """Generate `n` distinct, reproducible clients."""
    if n <= 0:
        raise ValueError("n must be positive")
    if not profile_names:
        raise ValueError("profile_names must not be empty")

    rng = np.random.default_rng(seed)
    sectors = sorted({i.sector for i in instruments})
    asset_classes = sorted({i.asset_class for i in instruments})

    clients: list[Client] = []
    for idx in range(n):
        profile = profile_names[int(rng.integers(0, len(profile_names)))]

        excluded_sectors: frozenset[str] = frozenset()
        if sectors and rng.random() < 0.25:
            excluded_sectors = frozenset({sectors[int(rng.integers(0, len(sectors)))]})

        excluded_asset_classes: frozenset[str] = frozenset()
        if len(asset_classes) > 1 and rng.random() < 0.15:
            excluded_asset_classes = frozenset({asset_classes[int(rng.integers(0, len(asset_classes)))]})

        liquidity = Paise(int(rng.integers(0, 5_000_000)))

        n_events = int(rng.integers(0, 4))
        events: list[CashFlowEvent] = []
        for _ in range(n_events):
            day = int(rng.integers(1, max(2, horizon_days)))
            sign = 1 if rng.random() < 0.6 else -1
            amount = Paise(sign * int(rng.integers(10_000, 500_000)))
            events.append(CashFlowEvent(day=day, amount_paise=amount))
        events.sort(key=lambda e: e.day)

        clients.append(
            Client(
                client_id=f"c{idx:03d}",
                risk_profile=profile,
                horizon_days=horizon_days,
                liquidity_needs_paise=liquidity,
                excluded_sectors=excluded_sectors,
                excluded_asset_classes=excluded_asset_classes,
                cash_flows=tuple(events),
            )
        )
    return clients