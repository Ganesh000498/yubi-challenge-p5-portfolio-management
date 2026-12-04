"""Invariant 7: rogue-agent illegal trades are rejected 100% of the time (fuzzed)."""

from __future__ import annotations

import numpy as np

from pm.agents.rogue import RogueAgent
from pm.backtest.runner import default_universe
from pm.clients.generator import generate_clients
from pm.compliance.engine import check
from pm.compliance.rule_config import load_rules
from pm.domain.models import Portfolio

RULESET = load_rules()
INSTRUMENTS_LIST = default_universe()
INSTRUMENTS = {i.instrument_id: i for i in INSTRUMENTS_LIST}
PRICES = {iid: 10_000 for iid in INSTRUMENTS}
CLIENTS = generate_clients(12, 7, INSTRUMENTS_LIST, list(RULESET.profiles), 500)


def test_rogue_proposals_all_rejected() -> None:
    rng = np.random.default_rng(0)
    rogue = RogueAgent(INSTRUMENTS, RULESET)
    checked = 0
    for client in CLIENTS:
        portfolio = Portfolio(client.client_id, 10_000_000)
        for order in rogue.illegal_orders(client, portfolio, PRICES, rng, 40):
            decision = check(portfolio, order.trades, client, RULESET, PRICES, INSTRUMENTS)
            assert not decision.allowed, (client.client_id, order.trades, decision.reasons)
            checked += 1
    assert checked > 0