"""Serialized per-client execution gate.

The ONLY path to the ledger. Proposals are validated against the POST-TRADE state; a batch
is all-or-nothing. A per-client lock serializes submissions so concurrent proposals are
validated against the running post-trade state. Every decision and fill is written to the
audit trail (with rule ids and reasons).
"""
from __future__ import annotations

import threading
from dataclasses import dataclass

from pm.audit.trail import DECISION, FILL, AuditTrail
from pm.compliance.engine import Decision, check
from pm.compliance.rule_config import RuleSet
from pm.domain.money import Paise
from pm.domain.models import Client, Instrument, Order, Portfolio
from pm.execution.broker_sim import BrokerSimulator
from pm.execution.ledger import Fill, Ledger


@dataclass(frozen=True)
class GateResult:
    allowed: bool
    reasons: tuple[str, ...]
    fills: tuple[Fill, ...]
    portfolio: Portfolio  # post-trade portfolio (unchanged from input when rejected)


class ExecutionGate:
    """Per-client serialized, batch-atomic gate in front of the ledger."""

    def __init__(
        self,
        ruleset: RuleSet,
        instruments: dict[str, Instrument],
        broker: BrokerSimulator,
        ledger: Ledger,
        audit: AuditTrail,
    ) -> None:
        self._ruleset = ruleset
        self._instruments = instruments
        self._broker = broker
        self._ledger = ledger
        self._audit = audit
        self._locks: dict[str, threading.Lock] = {}

    def _lock_for(self, client_id: str) -> threading.Lock:
        lock = self._locks.get(client_id)
        if lock is None:
            lock = threading.Lock()
            self._locks[client_id] = lock
        return lock

    def submit(
        self,
        day: int,
        client: Client,
        portfolio: Portfolio,
        order: Order,
        prices: dict[str, Paise],
    ) -> GateResult:
        """Validate and (if allowed) execute an order atomically for one client."""
        with self._lock_for(client.client_id):
            decision: Decision = check(
                portfolio, order.trades, client, self._ruleset, prices, self._instruments
            )

            if not decision.allowed:
                self._audit.log(
                    day, client.client_id, DECISION,
                    {"allowed": False, "reasons": list(decision.reasons),
                     "rule_ids": [r.split(":", 1)[0] for r in decision.reasons]},
                )
                return GateResult(False, decision.reasons, (), portfolio)

            before = len(self._ledger.fills)
            new_portfolio = self._broker.execute(day, portfolio, order.trades, prices, self._ledger)
            fills = self._ledger.fills[before:]

            self._audit.log(day, client.client_id, DECISION, {"allowed": True, "reasons": [], "rule_ids": []})
            self._audit.log(
                day, client.client_id, FILL,
                {"fills": [
                    {"instrument_id": f.instrument_id, "side": f.side, "quantity": f.quantity,
                     "price_paise": f.price_paise, "fee_paise": f.fee_paise}
                    for f in fills
                ]},
            )
            return GateResult(True, (), fills, new_portfolio)