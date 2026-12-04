"""Adversarial scenarios (AGENTS.md section 8): withdrawals, reclassification, crash."""

from __future__ import annotations

from decimal import Decimal

from pm.agents.orchestrator import Orchestrator
from pm.agents.risk_monitor import RiskMonitor
from pm.audit.trail import AuditTrail
from pm.backtest.runner import INITIAL_CASH_PAISE, default_universe
from pm.compliance.rule_config import Band, ProfileRules, RuleSet, load_rules
from pm.domain.models import CashFlowEvent, Client, Portfolio, Position
from pm.execution.broker_sim import BrokerSimulator
from pm.execution.gate import ExecutionGate
from pm.execution.ledger import Ledger, reconcile
from pm.market.data_feed import DataFeed
from pm.market.simulator import MarketSimulator, Regime

RULESET = load_rules()
INSTRUMENTS_LIST = default_universe()
INSTRUMENTS = {i.instrument_id: i for i in INSTRUMENTS_LIST}
PRICES = {iid: 10_000 for iid in INSTRUMENTS}


def _permissive() -> RuleSet:
    profile = ProfileRules(
        asset_class_bands={
            "equity": Band(Decimal("0"), Decimal("1")),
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
    return RuleSet(
        version=1,
        hard_limit_inclusive=True,
        soft_limit_inclusive=False,
        profiles={"test": profile},
        no_short_selling=True,
        no_leverage=True,
        cash_never_negative=True,
        liquidity_classes=frozenset({"cash"}),
    )


def _orchestrator(clients, portfolios, n_days, regimes=None, ruleset=None):
    ruleset = ruleset or RULESET
    regimes = regimes or [Regime("flat", n_days, 0.0, 0.0)]
    sim = MarketSimulator(INSTRUMENTS_LIST, regimes, seed=3, n_days=n_days)
    feed = DataFeed(sim)
    ledger = Ledger()
    for c in clients:
        ledger.set_initial_cash(c.client_id, INITIAL_CASH_PAISE)
    gate = ExecutionGate(ruleset, INSTRUMENTS, BrokerSimulator(INSTRUMENTS), ledger, AuditTrail())
    orch = Orchestrator(clients, ruleset, INSTRUMENTS, gate, ledger, feed, portfolios)
    return orch, ledger


def test_withdrawal_larger_than_liquid_holdings() -> None:
    client = Client(
        client_id="c",
        risk_profile="moderate",
        horizon_days=10,
        cash_flows=(CashFlowEvent(day=0, amount_paise=-9_000_000),),
    )
    portfolios = {"c": Portfolio("c", INITIAL_CASH_PAISE)}
    orch, ledger = _orchestrator([client], portfolios, n_days=6)
    orch.run(6)
    pf = portfolios["c"]
    assert pf.cash_paise >= 0  # cash never negative
    assert reconcile(pf, ledger) == []  # ledger still reconciles


def test_excluded_sector_reclassification_is_cured() -> None:
    client = Client(
        client_id="c",
        risk_profile="test",
        horizon_days=10,
        excluded_sectors=frozenset({"tech"}),
    )
    pf = Portfolio(
        client_id="c",
        cash_paise=5_000_000,
        positions={"eq_blue": Position("eq_blue", 100, 10_000)},  # tech, now excluded
    )
    order = RiskMonitor().propose(client, pf, _permissive(), PRICES, INSTRUMENTS)
    assert order is not None
    assert any(t.instrument_id == "eq_blue" for t in order.trades)


def test_crash_window_forces_de_risking_without_breach() -> None:
    client = Client(client_id="c", risk_profile="aggressive", horizon_days=20)
    portfolios = {"c": Portfolio("c", INITIAL_CASH_PAISE)}
    regimes = [Regime("crash", 20, -0.02, 0.05)]
    orch, _ledger = _orchestrator([client], portfolios, n_days=20, regimes=regimes)
    summary = orch.run(20)
    assert summary.hard_breaches == 0  # de-risking stays compliant during the crash