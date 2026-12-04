"""Execution invariants.

4. Cash never negative; positions reconcile exactly with the ledger; no phantom/duplicate fills.
9. Batch atomicity: a batch with one illegal trade executes none of its trades.
12. Every decision has a logged reason and rule id; the audit trail replays the run.
"""

from __future__ import annotations

import copy
from decimal import Decimal

from pm.audit.trail import DECISION, AuditTrail
from pm.compliance.rule_config import Band, ProfileRules, RuleSet
from pm.domain.models import BUY, SELL, Client, Instrument, Order, Portfolio, Trade
from pm.execution.broker_sim import BrokerSimulator
from pm.execution.gate import ExecutionGate
from pm.execution.ledger import Ledger, reconcile

D = Decimal

INSTRUMENTS_LIST = [
    Instrument("eq1", "equity", "tech", "issA", 5, 1),
    Instrument("eq2", "equity", "health", "issB", 4, 1),
    Instrument("b1", "bond", "gov", "gov", 2, 1),
    Instrument("c1", "commodity", "energy", "issC", 6, 1),
]
INSTRUMENTS = {i.instrument_id: i for i in INSTRUMENTS_LIST}
PRICES = {iid: 10_000 for iid in INSTRUMENTS}


def _permissive_ruleset() -> RuleSet:
    profile = ProfileRules(
        asset_class_bands={
            "equity": Band(D("0"), D("1")),
            "bond": Band(D("0"), D("1")),
            "cash": Band(D("0"), D("1")),
            "commodity": Band(D("0"), D("1")),
        },
        max_single_issuer=D("1"),
        max_sector=D("1"),
        max_risk_grade=7,
        min_cash=D("0"),
        min_liquidity=D("0"),
        turnover_cap_annual=D("10"),
        max_single_trade=D("1"),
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


def _build() -> tuple[ExecutionGate, Ledger, AuditTrail, Client, Portfolio]:
    ledger = Ledger()
    ledger.set_initial_cash("c", 1_000_000)
    audit = AuditTrail()
    broker = BrokerSimulator(INSTRUMENTS)
    gate = ExecutionGate(_permissive_ruleset(), INSTRUMENTS, broker, ledger, audit)
    client = Client(client_id="c", risk_profile="test", horizon_days=500)
    portfolio = Portfolio(client_id="c", cash_paise=1_000_000)
    return gate, ledger, audit, client, portfolio


def test_invariant4_reconciliation_and_no_phantom_fills() -> None:
    gate, ledger, _audit, client, portfolio = _build()

    r1 = gate.submit(0, client, portfolio, Order("c", (Trade("eq1", BUY, 10),)), PRICES)
    portfolio = r1.portfolio
    r2 = gate.submit(1, client, portfolio, Order("c", (Trade("b1", BUY, 10),)), PRICES)
    portfolio = r2.portfolio

    assert r1.allowed and r2.allowed
    assert reconcile(portfolio, ledger) == []
    assert portfolio.cash_paise >= 0

    seqs = [f.seq for f in ledger.fills]
    assert len(seqs) == len(set(seqs)) == 2  # unique, no duplicates/phantoms


def test_invariant9_batch_atomicity() -> None:
    gate, ledger, _audit, client, portfolio = _build()
    snapshot = copy.deepcopy(portfolio)
    before = len(ledger.fills)

    # First trade is fine; second sells holdings that do not exist (illegal short).
    order = Order("c", (Trade("eq1", BUY, 10), Trade("b1", SELL, 5)))
    result = gate.submit(0, client, portfolio, order, PRICES)

    assert not result.allowed
    assert any("SHORT" in r for r in result.reasons)
    assert len(ledger.fills) == before  # nothing executed
    assert portfolio == snapshot  # no mutation


def test_invariant12_audit_replay_and_rule_ids() -> None:
    gate, _ledger, audit, client, portfolio = _build()

    gate.submit(0, client, portfolio, Order("c", (Trade("eq1", BUY, 10),)), PRICES)
    bad = gate.submit(1, client, portfolio, Order("c", (Trade("b1", SELL, 5),)), PRICES)
    assert not bad.allowed

    decisions = [e for e in audit.events if e.kind == DECISION]
    assert len(decisions) == 2

    rejected = [e for e in decisions if not e.payload["allowed"]]
    assert rejected, "expected a rejected decision"
    assert rejected[0].payload["reasons"], "rejection must log reasons"
    assert rejected[0].payload["rule_ids"], "rejection must log rule ids"
    assert all("rule_ids" in e.payload for e in decisions)

    replay = audit.replay()
    assert replay == audit.events  # replay reproduces the run in order