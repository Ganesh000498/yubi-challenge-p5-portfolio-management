"""Allocator: target asset-class weights from the client's profile bands.

Uses the midpoint of each band as the target, zeroes excluded classes, then renormalizes
to sum to 1. Respects exclusions by construction but is never relied on for compliance.
"""

from __future__ import annotations

from decimal import Decimal

from pm.compliance.rule_config import RuleSet
from pm.domain.models import Client


class Allocator:
    """Computes target asset-class weights (Decimal, summing to 1)."""

    def target_weights(self, client: Client, ruleset: RuleSet) -> dict[str, Decimal]:
        profile = ruleset.profiles[client.risk_profile]
        weights: dict[str, Decimal] = {}
        for asset_class, band in profile.asset_class_bands.items():
            if asset_class in client.excluded_asset_classes:
                weights[asset_class] = Decimal("0")
            else:
                weights[asset_class] = (band.min + band.max) / Decimal("2")
        total = sum(weights.values())
        if total > 0:
            weights = {k: v / total for k, v in weights.items()}
        return weights