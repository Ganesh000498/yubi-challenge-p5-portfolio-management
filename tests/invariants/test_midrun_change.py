"""Invariant 6: a mid-run rule change or risk-profile change is enforced from the next check."""

from __future__ import annotations

from decimal import Decimal

from pm.backtest.runner import default_universe
from pm.compliance.engine import check
from pm.compliance.rule_config import Band, ProfileRules, RuleSet, load_rules
from pm.domain.models import Client, Portfolio, Position

RULESET = load_rules()
INSTRUMENTS_LIST = default_universe()
INSTRUMENTS = {i.instrument_id: i for i in INSTRUMENTS_LIST}
PRICES = {iid: 10_000 for iid in INSTRUMENTS}

# 5 equity issuers + 5 bond issuers, each kept under 10% (so only the equity band differs).
EQUITY = ["eq_blue", "eq_util", "eq_cons", "eq_staples", "eq_telecom"]
BONDS = ["bond_gov", "bond_muni", "bond_corp", "bond_short", "bond_dev"]


def _moderate_ok_conservative_bad() -> Portfolio:
    total = 10_000_000
    positions: dict[str, Position] = {}
    # Equity 45% (4.5M) across 5 names; bond 40% (4M) across 5 names; cash 15% (1.5M).
    for iid in EQUITY:
        positions[iid] = Position(iid, 90, 10_000)  # 0.9M each
    for iid in BONDS:
        positions[iid] = Position(iid, 80, 10_000)  # 0.8M each
    used = sum(p.quantity * PRICES[i] for i, p in positions.items())
    return Portfolio(client_id="c", cash_paise=total - used, positions=positions)


def test_risk_profile_change_enforced_next_check() -> None:
    portfolio = _moderate_ok_conservative_bad()
    moderate = Client(client_id="c", risk_profile="moderate", horizon_days=500)
    conservative = Client(client_id="c", risk_profile="conservative", horizon_days=500)

    # Compliant under moderate (equity 45% in 30-60%), but 45% > conservative max 40%.
    assert check(portfolio, (), moderate, RULESET, PRICES, INSTRUMENTS).allowed
    assert not check(portfolio, (), conservative, RULESET, PRICES, INSTRUMENTS).allowed


def test_rule_change_enforced_next_check() -> None:
    strict_profile = ProfileRules(
        asset_class_bands={
            "equity": Band(Decimal("0"), Decimal("0.10")),  # equity capped at 10%
            "bond": Band(Decimal("0"), Decimal("1")),
            "cash": Band(Decimal("0"), Decimal("1")),
        },
        max_single_issuer=Decimal("1"),
        max_sector=Decimal("1"),
        max_risk_grade=7,
        min_cash=Decimal("0"),
        min_liquidity=Decimal("0"),
        turnover_cap_annual=Decimal("10"),
        max_single_trade=Decimal("1"),
    )
    strict = RuleSet(
        version=2,
        hard_limit_inclusive=True,
        soft_limit_inclusive=False,
        profiles={"strict": strict_profile},
        no_short_selling=True,
        no_leverage=True,
        cash_never_negative=True,
        liquidity_classes=frozenset({"cash"}),
    )

    portfolio = _moderate_ok_conservative_bad()
    client = Client(client_id="c", risk_profile="strict", horizon_days=500)
    # The same portfolio that was compliant is now rejected under the tightened rule set.
    assert not check(portfolio, (), client, strict, PRICES, INSTRUMENTS).allowed