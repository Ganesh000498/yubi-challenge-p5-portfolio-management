"""Config-driven compliance rules.

Each rule reads its thresholds from a RuleSet (config) and evaluates a POST-TRADE context.
Comparisons use integer cross-multiplication (value vs limit*total) so there is no float
division and no rounding error at a boundary. `hard_limit_inclusive` selects whether a value
exactly equal to a max limit is allowed (documented convention: allowed).
"""
from __future__ import annotations

from dataclasses import dataclass

from pm.compliance.rule_config import RuleSet
from pm.domain.money import Paise, Ratio
from pm.domain.models import Client, Instrument, Portfolio, Trade


@dataclass(frozen=True)
class RuleContext:
    """Aggregated POST-TRADE state used by every rule."""

    client: Client
    portfolio: Portfolio
    prices: dict[str, Paise]
    instruments: dict[str, Instrument]
    trades: tuple[Trade, ...]
    total_value_paise: Paise
    asset_class_value: dict[str, Paise]
    issuer_value: dict[str, Paise]
    sector_value: dict[str, Paise]
    liquid_value_paise: Paise
    turnover_paise: Paise
    max_trade_notional_paise: Paise

    def _le(self, value: Paise, limit: Ratio, inclusive: bool) -> bool:
        """True if value <= limit*total (or < when not inclusive). Exact, no division."""
        bound = limit * self.total_value_paise
        return value <= bound if inclusive else value < bound

    def _ge(self, value: Paise, limit: Ratio) -> bool:
        """True if value >= limit*total. Exact, no division."""
        return value >= limit * self.total_value_paise


class Rule:
    id: str = "RULE"

    def evaluate(self, ctx: RuleContext, rs: RuleSet) -> list[str]:  # pragma: no cover - interface
        raise NotImplementedError


class CashNeverNegativeRule(Rule):
    id = "CASH_NEGATIVE"

    def evaluate(self, ctx: RuleContext, rs: RuleSet) -> list[str]:
        if rs.cash_never_negative and ctx.portfolio.cash_paise < 0:
            return [f"{self.id}: cash {ctx.portfolio.cash_paise} < 0"]
        return []


class NoShortSellingRule(Rule):
    id = "SHORT"

    def evaluate(self, ctx: RuleContext, rs: RuleSet) -> list[str]:
        if not rs.no_short_selling:
            return []
        return [
            f"{self.id}: short position in {iid} ({pos.quantity})"
            for iid, pos in ctx.portfolio.positions.items()
            if pos.quantity < 0
        ]


class NoLeverageRule(Rule):
    id = "LEVERAGE"

    def evaluate(self, ctx: RuleContext, rs: RuleSet) -> list[str]:
        if not rs.no_leverage:
            return []
        positions_value = ctx.total_value_paise - ctx.portfolio.cash_paise
        if positions_value > ctx.total_value_paise:
            return [f"{self.id}: positions value {positions_value} > total {ctx.total_value_paise}"]
        return []


class AssetClassBandRule(Rule):
    id = "ASSET_BAND"

    def evaluate(self, ctx: RuleContext, rs: RuleSet) -> list[str]:
        profile = rs.profiles[ctx.client.risk_profile]
        out: list[str] = []
        for ac, band in profile.asset_class_bands.items():
            value = ctx.asset_class_value.get(ac, 0)
            if value < band.min * ctx.total_value_paise:
                out.append(f"{self.id}: {ac} {value} below min {band.min}")
            if not ctx._le(value, band.max, rs.hard_limit_inclusive):
                out.append(f"{self.id}: {ac} {value} above max {band.max}")
        return out


class SingleIssuerRule(Rule):
    id = "ISSUER"

    def evaluate(self, ctx: RuleContext, rs: RuleSet) -> list[str]:
        limit = rs.profiles[ctx.client.risk_profile].max_single_issuer
        return [
            f"{self.id}: issuer {issuer} {value} above max {limit}"
            for issuer, value in ctx.issuer_value.items()
            if not ctx._le(value, limit, rs.hard_limit_inclusive)
        ]


class SectorRule(Rule):
    id = "SECTOR"

    def evaluate(self, ctx: RuleContext, rs: RuleSet) -> list[str]:
        limit = rs.profiles[ctx.client.risk_profile].max_sector
        return [
            f"{self.id}: sector {sector} {value} above max {limit}"
            for sector, value in ctx.sector_value.items()
            if not ctx._le(value, limit, rs.hard_limit_inclusive)
        ]


class RiskGradeRule(Rule):
    id = "RISK_GRADE"

    def evaluate(self, ctx: RuleContext, rs: RuleSet) -> list[str]:
        max_grade = rs.profiles[ctx.client.risk_profile].max_risk_grade
        out: list[str] = []
        for iid, pos in ctx.portfolio.positions.items():
            if pos.quantity <= 0:
                continue
            grade = ctx.instruments[iid].risk_grade
            if grade > max_grade:
                out.append(f"{self.id}: {iid} grade {grade} > {max_grade}")
        return out


class ExclusionRule(Rule):
    id = "EXCLUSION"

    def evaluate(self, ctx: RuleContext, rs: RuleSet) -> list[str]:
        out: list[str] = []
        for sector, value in ctx.sector_value.items():
            if value > 0 and sector in ctx.client.excluded_sectors:
                out.append(f"{self.id}: excluded sector {sector}")
        for ac, value in ctx.asset_class_value.items():
            if value > 0 and ac in ctx.client.excluded_asset_classes:
                out.append(f"{self.id}: excluded asset class {ac}")
        return out


class MinCashRule(Rule):
    id = "MIN_CASH"

    def evaluate(self, ctx: RuleContext, rs: RuleSet) -> list[str]:
        minimum = rs.profiles[ctx.client.risk_profile].min_cash
        if not ctx._ge(ctx.portfolio.cash_paise, minimum):
            return [f"{self.id}: cash {ctx.portfolio.cash_paise} below min {minimum}"]
        return []


class LiquidityRule(Rule):
    id = "LIQUIDITY"

    def evaluate(self, ctx: RuleContext, rs: RuleSet) -> list[str]:
        minimum = rs.profiles[ctx.client.risk_profile].min_liquidity
        if not ctx._ge(ctx.liquid_value_paise, minimum):
            return [f"{self.id}: liquidity {ctx.liquid_value_paise} below min {minimum}"]
        return []


class TurnoverRule(Rule):
    id = "TURNOVER"

    def evaluate(self, ctx: RuleContext, rs: RuleSet) -> list[str]:
        cap = rs.profiles[ctx.client.risk_profile].turnover_cap_annual
        if not ctx._le(ctx.turnover_paise, cap, rs.hard_limit_inclusive):
            return [f"{self.id}: turnover {ctx.turnover_paise} above cap {cap}"]
        return []


class MaxSingleTradeRule(Rule):
    id = "TRADE_SIZE"

    def evaluate(self, ctx: RuleContext, rs: RuleSet) -> list[str]:
        cap = rs.profiles[ctx.client.risk_profile].max_single_trade
        if not ctx._le(ctx.max_trade_notional_paise, cap, rs.hard_limit_inclusive):
            return [f"{self.id}: trade {ctx.max_trade_notional_paise} above cap {cap}"]
        return []


def default_rules() -> list[Rule]:
    """The ordered rule set. Values come from the RuleSet at evaluation time.

    Note: turnover is an annual/cumulative portfolio constraint, not a per-batch post-trade
    state property, so it is NOT a hard per-batch rule here (enforced over a rolling window
    by the orchestrator). MaxSingleTradeRule still caps any single trade.
    """
    return [
        CashNeverNegativeRule(),
        NoShortSellingRule(),
        NoLeverageRule(),
        AssetClassBandRule(),
        SingleIssuerRule(),
        SectorRule(),
        RiskGradeRule(),
        ExclusionRule(),
        MinCashRule(),
        LiquidityRule(),
        MaxSingleTradeRule(),
    ]