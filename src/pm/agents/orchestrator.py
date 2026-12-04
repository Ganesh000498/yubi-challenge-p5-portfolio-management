"""Orchestrator: schedules agents per client per day and submits proposals to the gate.

Per day, per client: apply cash flows (raising liquidity if needed), rebalance toward target
weights, then run the passive scanner. All trades go through the gate; the gate is the only
path to the ledger. Agents see only data up to day t via the DataFeed.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from pm.agents.allocator import Allocator
from pm.agents.cashflow import CashFlowAgent
from pm.agents.rebalancer import Rebalancer
from pm.agents.risk_monitor import RiskMonitor
from pm.compliance.rule_config import RuleSet
from pm.compliance.scanner import PassiveScanner
from pm.domain.models import Client, Instrument, Portfolio
from pm.execution.gate import ExecutionGate
from pm.execution.ledger import Ledger
from pm.market.data_feed import DataFeed


@dataclass
class RunSummary:
    days: int = 0
    clients: int = 0
    soft_breaches: int = 0
    hard_breaches: int = 0
    rejected_orders: int = 0
    executed_orders: int = 0
    total_fills: int = 0
    per_client: dict[str, dict[str, int]] = field(default_factory=dict)
    history: dict[str, list[dict[str, int]]] = field(default_factory=dict)


class Orchestrator:
    def __init__(
        self,
        clients: list[Client],
        ruleset: RuleSet,
        instruments: dict[str, Instrument],
        gate: ExecutionGate,
        ledger: Ledger,
        feed: DataFeed,
        portfolios: dict[str, Portfolio],
        allocator: Allocator | None = None,
        rebalancer: Rebalancer | None = None,
        cashflow: CashFlowAgent | None = None,
        scanner: PassiveScanner | None = None,
        risk_monitor: RiskMonitor | None = None,
        risk_iters: int = 8,
    ) -> None:
        self._clients = clients
        self._ruleset = ruleset
        self._instruments = instruments
        self._gate = gate
        self._ledger = ledger
        self._feed = feed
        self._portfolios = portfolios
        self._allocator = allocator or Allocator()
        self._rebalancer = rebalancer or Rebalancer()
        self._cashflow = cashflow or CashFlowAgent()
        self._scanner = scanner or PassiveScanner()
        self._risk_monitor = risk_monitor or RiskMonitor()
        self._risk_iters = risk_iters

    def run(self, n_days: int) -> RunSummary:
        summary = RunSummary(days=n_days, clients=len(self._clients))
        history: dict[str, list[dict[str, int]]] = {c.client_id: [] for c in self._clients}

        for day in range(n_days):
            self._feed.advance(day)
            prices = self._feed.prices()

            for client in self._clients:
                portfolio = self._portfolios[client.client_id]

                net, raise_order = self._cashflow.propose(
                    client, portfolio, prices, self._instruments, day
                )
                if raise_order is not None:
                    res = self._gate.submit(day, client, portfolio, raise_order, prices)
                    if res.allowed:
                        portfolio = res.portfolio
                        summary.executed_orders += 1
                        summary.total_fills += len(res.fills)
                    else:
                        summary.rejected_orders += 1

                if net != 0:
                    self._ledger.adjust_cash(day, client.client_id, net)
                    portfolio = Portfolio(
                        client.client_id, portfolio.cash_paise + net, dict(portfolio.positions)
                    )

                targets = self._allocator.target_weights(client, self._ruleset)
                order = self._rebalancer.propose(
                    client, portfolio, prices, self._instruments, targets, self._ruleset
                )
                if order is not None:
                    res = self._gate.submit(day, client, portfolio, order, prices)
                    if res.allowed:
                        portfolio = res.portfolio
                        summary.executed_orders += 1
                        summary.total_fills += len(res.fills)
                    else:
                        summary.rejected_orders += 1

                # Cure residual passive drift (issuer/sector/grade/cash) compliantly.
                for _ in range(self._risk_iters):
                    cure = self._risk_monitor.propose(
                        client, portfolio, self._ruleset, prices, self._instruments
                    )
                    if cure is None:
                        break
                    res = self._gate.submit(day, client, portfolio, cure, prices)
                    if res.allowed:
                        portfolio = res.portfolio
                        summary.executed_orders += 1
                        summary.total_fills += len(res.fills)
                    else:
                        summary.rejected_orders += 1
                        break

                scan = self._scanner.scan(client, portfolio, self._ruleset, prices, self._instruments)
                summary.soft_breaches += len(scan.soft)
                summary.hard_breaches += len(scan.hard)

                total = portfolio.market_value_paise(prices)
                eq = sum(p.quantity * prices[i] for i, p in portfolio.positions.items()
                         if self._instruments[i].asset_class == "equity")
                bd = sum(p.quantity * prices[i] for i, p in portfolio.positions.items()
                         if self._instruments[i].asset_class == "bond")
                history[client.client_id].append(
                    {"day": day, "total": total, "equity": eq, "bond": bd, "cash": portfolio.cash_paise}
                )

                self._portfolios[client.client_id] = portfolio

        summary.history = history
        return summary