"""Backtest runner: wires the full system for a baseline end-to-end run.

Builds a synthetic instrument universe, a seeded market, 50 seeded clients, the ledger,
broker, gate, audit trail, and orchestrator, then runs the horizon and returns a summary.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import yaml  # type: ignore[import-untyped]

from pm.agents.orchestrator import Orchestrator, RunSummary
from pm.audit.trail import AuditTrail
from pm.clients.generator import generate_clients
from pm.compliance.rule_config import RuleSet, load_rules
from pm.domain.money import Paise
from pm.domain.models import Instrument, Portfolio
from pm.execution.broker_sim import BrokerSimulator
from pm.execution.gate import ExecutionGate
from pm.execution.ledger import Ledger
from pm.market.data_feed import DataFeed
from pm.market.simulator import MarketSimulator, Regime

DEFAULT_SCENARIO = Path(__file__).resolve().parents[3] / "config" / "scenarios" / "default.yaml"
INITIAL_CASH_PAISE: Paise = 10_000_000  # 100,000 rupees per client (ASSUMPTION)


def default_universe() -> list[Instrument]:
    """A small synthetic universe spanning risk grades 1-7 with distinct issuers/sectors.

    Designed so every client profile (conservative/moderate/aggressive) has enough low-grade
    instruments to satisfy its asset-class bands and single-issuer cap. (ASSUMPTION.)
    """
    return [
        Instrument("eq_blue", "equity", "tech", "issA", 2, 1),
        Instrument("eq_util", "equity", "utility", "issB", 3, 1),
        Instrument("eq_cons", "equity", "consumer", "issC", 3, 1),
        Instrument("eq_staples", "equity", "staples", "issL", 2, 1),
        Instrument("eq_telecom", "equity", "telecom", "issM", 3, 1),
        Instrument("eq_health", "equity", "health", "issD", 4, 1),
        Instrument("eq_bank", "equity", "finance", "issE", 5, 1),
        Instrument("eq_energy", "equity", "energy", "issF", 6, 1),
        Instrument("eq_ind", "equity", "industrial", "issN", 5, 1),
        Instrument("eq_mat", "equity", "materials", "issO", 4, 1),
        Instrument("bond_gov", "bond", "gov", "gov", 1, 1),
        Instrument("bond_muni", "bond", "infra", "issG", 2, 1),
        Instrument("bond_corp", "bond", "finance", "issH", 3, 1),
        Instrument("bond_short", "bond", "treasury", "issI", 1, 1),
        Instrument("bond_dev", "bond", "development", "issJ", 2, 1),
        Instrument("bond_green", "bond", "green", "issK", 3, 1),
        Instrument("bond_idx", "bond", "index", "issP", 2, 1),
        Instrument("bond_smart", "bond", "smart", "issQ", 3, 1),
    ]


def _load_scenario(config_path: Path | str) -> tuple[int, int, int, list[Regime]]:
    base = yaml.safe_load(DEFAULT_SCENARIO.read_text(encoding="utf-8"))
    cfg = yaml.safe_load(Path(config_path).read_text(encoding="utf-8"))
    if "market" not in cfg:
        cfg["market"] = base["market"]
    s = cfg.get("sample", cfg)
    seed = int(s.get("seed", base["seed"]))
    n_days = int(s.get("horizon_days", base["horizon_days"]))
    n_clients = int(s.get("num_clients", base["num_clients"]))
    regimes = [Regime(name=r["name"], length=int(r["length"]), drift=float(r["drift"]), vol=float(r["vol"]))
               for r in cfg["market"]["regimes"]]
    return seed, n_days, n_clients, regimes


def run(config_path: Path | str, ruleset: RuleSet | None = None) -> RunSummary:
    """Run the full baseline backtest and return a summary."""
    return run_system(config_path, ruleset).summary


@dataclass
class RunResult:
    summary: RunSummary
    portfolios: dict[str, Portfolio]
    ledger: Ledger
    audit: AuditTrail


def run_system(config_path: Path | str, ruleset: RuleSet | None = None) -> RunResult:
    """Run the full baseline backtest and return the summary plus final state."""
    seed, n_days, n_clients, regimes = _load_scenario(config_path)
    ruleset = ruleset or load_rules()

    instruments_list = default_universe()
    instruments = {i.instrument_id: i for i in instruments_list}

    simulator = MarketSimulator(instruments_list, regimes, seed=seed, n_days=n_days)
    feed = DataFeed(simulator)

    clients = generate_clients(n_clients, seed, instruments_list, list(ruleset.profiles), n_days)

    ledger = Ledger()
    audit = AuditTrail()
    broker = BrokerSimulator(instruments)
    gate = ExecutionGate(ruleset, instruments, broker, ledger, audit)

    portfolios: dict[str, Portfolio] = {}
    for client in clients:
        ledger.set_initial_cash(client.client_id, INITIAL_CASH_PAISE)
        portfolios[client.client_id] = Portfolio(client.client_id, INITIAL_CASH_PAISE)

    orchestrator = Orchestrator(
        clients=clients,
        ruleset=ruleset,
        instruments=instruments,
        gate=gate,
        ledger=ledger,
        feed=feed,
        portfolios=portfolios,
    )
    summary = orchestrator.run(n_days)
    return RunResult(summary=summary, portfolios=portfolios, ledger=ledger, audit=audit)