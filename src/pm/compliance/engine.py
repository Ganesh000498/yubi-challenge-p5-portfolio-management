"""Pure compliance engine.

check(portfolio, trades, client, ruleset, prices, instruments) -> Decision

Guarantees:
- Pure: no dependency on agents; never mutates its inputs (deep-copies the portfolio).
- Evaluates the POST-TRADE state: trades are applied to a copy, then every rule runs.
- All-or-nothing: a single ALLOW means the whole batch is compliant post-trade.

Money convention: trades are applied at the current price with zero fee for the purpose of
the compliance state (fees are applied later by the execution simulator). This keeps the
compliance check a pure function of (state, trades, prices).
"""
from __future__ import annotations

from dataclasses import dataclass

from pm.compliance.rule_config import RuleSet
from pm.compliance.rules import Rule, RuleContext, default_rules
from pm.domain.money import Paise
from pm.domain.models import BUY, Client, Instrument, Portfolio, Position, Trade


@dataclass(frozen=True)
class Decision:
    """The result of a compliance check. reasons are 'RULE_ID: message' strings."""

    allowed: bool
    reasons: tuple[str, ...]

    def __bool__(self) -> bool:
        return self.allowed


def _copy_portfolio(portfolio: Portfolio) -> Portfolio:
    return Portfolio(
        client_id=portfolio.client_id,
        cash_paise=portfolio.cash_paise,
        positions={iid: Position(p.instrument_id, p.quantity, p.avg_cost_paise)
                   for iid, p in portfolio.positions.items()},
    )


def apply_trades(
    portfolio: Portfolio, trades: tuple[Trade, ...], prices: dict[str, Paise]
) -> Portfolio:
    """Return a NEW portfolio with the trades applied at current prices (zero fee)."""
    new = _copy_portfolio(portfolio)
    for t in trades:
        price = prices[t.instrument_id]
        notional = t.quantity * price
        pos = new.position(t.instrument_id)
        if t.side == BUY:
            new.cash_paise -= notional
            total_cost = pos.avg_cost_paise * pos.quantity + notional
            pos.quantity += t.quantity
            pos.avg_cost_paise = total_cost // pos.quantity if pos.quantity else 0
        else:
            new.cash_paise += notional
            pos.quantity -= t.quantity
            if pos.quantity == 0:
                pos.avg_cost_paise = 0
    return new


def _build_context(
    post: Portfolio,
    trades: tuple[Trade, ...],
    client: Client,
    ruleset: RuleSet,
    prices: dict[str, Paise],
    instruments: dict[str, Instrument],
) -> RuleContext:
    total = post.market_value_paise(prices)
    asset_class_value: dict[str, Paise] = {}
    issuer_value: dict[str, Paise] = {}
    sector_value: dict[str, Paise] = {}
    liquid = post.cash_paise

    asset_class_value["cash"] = post.cash_paise
    for iid, pos in post.positions.items():
        value = pos.quantity * prices[iid]
        inst = instruments[iid]
        asset_class_value[inst.asset_class] = asset_class_value.get(inst.asset_class, 0) + value
        issuer_value[inst.issuer] = issuer_value.get(inst.issuer, 0) + value
        sector_value[inst.sector] = sector_value.get(inst.sector, 0) + value
        if inst.asset_class in ruleset.liquidity_classes:
            liquid += value

    turnover = sum(t.quantity * prices[t.instrument_id] for t in trades)
    max_trade = max((t.quantity * prices[t.instrument_id] for t in trades), default=0)

    return RuleContext(
        client=client,
        portfolio=post,
        prices=prices,
        instruments=instruments,
        trades=trades,
        total_value_paise=total,
        asset_class_value=asset_class_value,
        issuer_value=issuer_value,
        sector_value=sector_value,
        liquid_value_paise=liquid,
        turnover_paise=turnover,
        max_trade_notional_paise=max_trade,
    )


def check(
    portfolio: Portfolio,
    trades: tuple[Trade, ...],
    client: Client,
    ruleset: RuleSet,
    prices: dict[str, Paise],
    instruments: dict[str, Instrument],
    rules: list[Rule] | None = None,
) -> Decision:
    """Validate a batch of trades against the POST-TRADE state. Pure; never mutates inputs."""
    rule_list = default_rules() if rules is None else rules
    post = apply_trades(portfolio, trades, prices)
    ctx = _build_context(post, trades, client, ruleset, prices, instruments)

    if ctx.total_value_paise <= 0:
        return Decision(allowed=False, reasons=("VALUE: total portfolio value <= 0",))

    reasons: list[str] = []
    for rule in rule_list:
        reasons.extend(rule.evaluate(ctx, ruleset))
    return Decision(allowed=not reasons, reasons=tuple(reasons))