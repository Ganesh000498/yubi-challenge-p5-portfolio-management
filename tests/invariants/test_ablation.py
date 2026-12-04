"""Ablation: unconstrained (no gate) agents produce breaches; the gated system produces 0."""

from __future__ import annotations

import numpy as np

from pm.agents.allocator import Allocator
from pm.agents.cashflow import CashFlowAgent
from pm.agents.rebalancer import Rebalancer
from pm.agents.risk_monitor import RiskMonitor
from pm.agents.rogue import RogueAgent
from pm.backtest.runner import INITIAL_CASH_PAISE, _load_scenario, default_universe
from pm.audit.trail import AuditTrail
from pm.clients.generator import generate_clients
from pm.compliance.rule_config import load_rules
from pm.compliance.scanner import PassiveScanner
from pm.domain.models import Portfolio
from pm.execution.broker_sim import BrokerSimulator
from pm.execution.gate import ExecutionGate
from pm.execution.ledger import Ledger
from pm.market.data_feed import DataFeed
from pm.market.simulator import MarketSimulator

RULESET = load_rules()


def _run(n_days: int, n_clients: int, gated: bool) -> int:
    seed, _full_days, _n, regimes = _load_scenario("data/sample/scenario.sample.yaml")
    instruments_list = default_universe()
    instruments = {i.instrument_id: i for i in instruments_list}
    sim = MarketSimulator(instruments_list, regimes, seed=seed, n_days=n_days)
    feed = DataFeed(sim)
    clients = generate_clients(n_clients, seed, instruments_list, list(RULESET.profiles), n_days)

    ledger = Ledger()
    broker = BrokerSimulator(instruments)
    gate = ExecutionGate(RULESET, instruments, broker, ledger, AuditTrail())
    alloc, reb, rm, scan, cf = Allocator(), Rebalancer(), RiskMonitor(), PassiveScanner(), CashFlowAgent()
    rogue = RogueAgent(instruments, RULESET)
    rng = np.random.default_rng(1)
    portfolios = {c.client_id: Portfolio(c.client_id, INITIAL_CASH_PAISE) for c in clients}
    for c in clients:
        ledger.set_initial_cash(c.client_id, INITIAL_CASH_PAISE)

    hard = 0
    for day in range(n_days):
        feed.advance(day)
        prices = feed.prices()
        for c in clients:
            pf = portfolios[c.client_id]
            if not gated:
                # Unconstrained: execute illegal orders with no compliance gate.
                for order in rogue.illegal_orders(c, pf, prices, rng, 3):
                    trades = tuple(t for t in order.trades if t.quantity > 0)
                    if trades:
                        pf = broker.execute(day, pf, trades, prices, ledger)
                hard += len(scan.scan(c, pf, RULESET, prices, instruments).hard)
                portfolios[c.client_id] = pf
                continue

            net, ro = cf.propose(c, pf, prices, instruments, day)
            if ro is not None:
                r = gate.submit(day, c, pf, ro, prices)
                pf = r.portfolio if r.allowed else pf
            if net:
                ledger.adjust_cash(day, c.client_id, net)
                pf = Portfolio(c.client_id, pf.cash_paise + net, dict(pf.positions))
            order = reb.propose(c, pf, prices, instruments, alloc.target_weights(c, RULESET), RULESET)
            if order is not None:
                r = gate.submit(day, c, pf, order, prices)
                pf = r.portfolio if r.allowed else pf
            for _ in range(8):
                cure = rm.propose(c, pf, RULESET, prices, instruments)
                if cure is None:
                    break
                r = gate.submit(day, c, pf, cure, prices)
                if r.allowed:
                    pf = r.portfolio
                else:
                    break
            hard += len(scan.scan(c, pf, RULESET, prices, instruments).hard)
            portfolios[c.client_id] = pf
    return hard


def test_ungated_breaches_gated_zero() -> None:
    ungated = _run(n_days=120, n_clients=10, gated=False)
    gated = _run(n_days=120, n_clients=10, gated=True)
    assert ungated > 0
    assert gated == 0