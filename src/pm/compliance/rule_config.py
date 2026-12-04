"""Versioned rule-set loader (YAML/JSON).

Rule *values* live in config; rule *logic* lives in rules.py. The loader converts YAML/JSON
numbers to Decimal via str() so binary float error never enters a limit. Adding or changing
a rule value must not require changing agents or the engine.
"""
from __future__ import annotations

import json
from dataclasses import dataclass
from decimal import Decimal
from pathlib import Path
from typing import Any, Final

import yaml  # type: ignore[import-untyped]

from pm.domain.money import Ratio

DEFAULT_RULES_PATH: Final[Path] = Path(__file__).resolve().parents[3] / "config" / "rules" / "v1.yaml"


def _to_ratio(value: Any) -> Ratio:
    """Convert a config number to a Decimal ratio via str (never via binary float)."""
    if isinstance(value, Decimal):
        return value
    return Decimal(str(value))


@dataclass(frozen=True)
class Band:
    min: Ratio
    max: Ratio


@dataclass(frozen=True)
class ProfileRules:
    asset_class_bands: dict[str, Band]
    max_single_issuer: Ratio
    max_sector: Ratio
    max_risk_grade: int
    min_cash: Ratio
    min_liquidity: Ratio
    turnover_cap_annual: Ratio
    max_single_trade: Ratio


@dataclass(frozen=True)
class RuleSet:
    version: int
    hard_limit_inclusive: bool
    soft_limit_inclusive: bool
    profiles: dict[str, ProfileRules]
    no_short_selling: bool
    no_leverage: bool
    cash_never_negative: bool
    liquidity_classes: frozenset[str]


def _parse_profile(name: str, raw: dict[str, Any]) -> ProfileRules:
    bands = {
        ac: Band(min=_to_ratio(b["min"]), max=_to_ratio(b["max"]))
        for ac, b in raw["asset_class_bands"].items()
    }
    return ProfileRules(
        asset_class_bands=bands,
        max_single_issuer=_to_ratio(raw["max_single_issuer"]),
        max_sector=_to_ratio(raw["max_sector"]),
        max_risk_grade=int(raw["max_risk_grade"]),
        min_cash=_to_ratio(raw["min_cash"]),
        min_liquidity=_to_ratio(raw.get("min_liquidity", 0)),
        turnover_cap_annual=_to_ratio(raw["turnover_cap_annual"]),
        max_single_trade=_to_ratio(raw["max_single_trade"]),
    )


def load_rules(path: Path | str = DEFAULT_RULES_PATH) -> RuleSet:
    """Load a versioned rule set from YAML or JSON."""
    p = Path(path)
    text = p.read_text(encoding="utf-8")
    raw: dict[str, Any] = json.loads(text) if p.suffix == ".json" else yaml.safe_load(text)

    boundary = raw.get("boundary", {})
    g = raw["global_rules"]
    return RuleSet(
        version=int(raw["version"]),
        hard_limit_inclusive=bool(boundary.get("hard_limit_inclusive", True)),
        soft_limit_inclusive=bool(boundary.get("soft_limit_inclusive", False)),
        profiles={name: _parse_profile(name, pr) for name, pr in raw["profiles"].items()},
        no_short_selling=bool(g["no_short_selling"]),
        no_leverage=bool(g["no_leverage"]),
        cash_never_negative=bool(g["cash_never_negative"]),
        liquidity_classes=frozenset(g.get("liquidity_classes", ["cash"])),
    )