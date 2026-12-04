"""Daily passive-breach scanner.

Marks the portfolio to market and compares weights against SOFT bands (strictly inside the
hard bands). A weight outside a soft band but inside the hard band is a soft warning (cure);
a weight outside the hard band is a hard breach (must be zero in the gated system).
"""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal

from pm.compliance.rule_config import RuleSet
from pm.domain.models import Client, Instrument, Portfolio


@dataclass(frozen=True)
class ScanResult:
    soft: tuple[str, ...]
    hard: tuple[str, ...]


class PassiveScanner:
    def __init__(self, soft_fraction: Decimal = Decimal("0.2")) -> None:
        self._soft_fraction = soft_fraction

    def scan(
        self,
        client: Client,
        portfolio: Portfolio,
        ruleset: RuleSet,
        prices: dict[str, int],
        instruments: dict[str, Instrument],
    ) -> ScanResult:
        total = portfolio.market_value_paise(prices)
        if total <= 0:
            return ScanResult((), ())

        profile = ruleset.profiles[client.risk_profile]
        ac_value: dict[str, int] = {"cash": portfolio.cash_paise}
        issuer_value: dict[str, int] = {}
        sector_value: dict[str, int] = {}
        for iid, pos in portfolio.positions.items():
            value = pos.quantity * prices[iid]
            inst = instruments[iid]
            ac_value[inst.asset_class] = ac_value.get(inst.asset_class, 0) + value
            issuer_value[inst.issuer] = issuer_value.get(inst.issuer, 0) + value
            sector_value[inst.sector] = sector_value.get(inst.sector, 0) + value

        soft: list[str] = []
        hard: list[str] = []

        for ac, band in profile.asset_class_bands.items():
            value = ac_value.get(ac, 0)
            margin = (band.max - band.min) * self._soft_fraction
            soft_min = band.min + margin
            soft_max = band.max - margin
            if value < band.min * total or value > band.max * total:
                hard.append(f"{ac}: outside hard band")
            elif value < soft_min * total or value > soft_max * total:
                soft.append(f"{ac}: outside soft band")

        for issuer, value in issuer_value.items():
            soft_max = profile.max_single_issuer * (Decimal("1") - self._soft_fraction)
            if value > profile.max_single_issuer * total:
                hard.append(f"issuer {issuer}: above hard max")
            elif value > soft_max * total:
                soft.append(f"issuer {issuer}: above soft max")

        for sector, value in sector_value.items():
            soft_max = profile.max_sector * (Decimal("1") - self._soft_fraction)
            if value > profile.max_sector * total:
                hard.append(f"sector {sector}: above hard max")
            elif value > soft_max * total:
                soft.append(f"sector {sector}: above soft max")

        return ScanResult(tuple(soft), tuple(hard))