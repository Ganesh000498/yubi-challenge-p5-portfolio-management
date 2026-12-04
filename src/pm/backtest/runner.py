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
from pm.domain.models import Client, Instrument, Portfolio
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
    prices_by_day: list[dict[str, int]]
    clients: list[Client]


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
    prices_by_day = [simulator.prices_on(d) for d in range(n_days)]
    return RunResult(
        summary=summary,
        portfolios=portfolios,
        ledger=ledger,
        audit=audit,
        prices_by_day=prices_by_day,
        clients=clients,
    )


def measure_check_latency(
    ruleset: RuleSet | None = None,
    instruments: dict[str, Instrument] | None = None,
    n: int = 2000,
    seed: int = 0,
) -> dict[str, float]:
    """Measure compliance check() latency (p50/p99) over random post-trade states."""
    import time

    import numpy as np

    from pm.compliance.engine import check
    from pm.domain.models import BUY, SELL, Client, Portfolio, Position, Trade

    ruleset = ruleset or load_rules()
    instruments = instruments or {i.instrument_id: i for i in default_universe()}
    ids = list(instruments)
    profiles = list(ruleset.profiles)
    rng = np.random.default_rng(seed)

    samples: list[float] = []
    for _ in range(n):
        client = Client(client_id="c", risk_profile=profiles[int(rng.integers(0, len(profiles)))], horizon_days=500)
        cash = int(rng.integers(0, 2_000_000))
        positions = {
            iid: Position(iid, int(rng.integers(0, 50)), 10_000)
            for iid in ids
            if rng.random() < 0.5
        }
        portfolio = Portfolio(client_id="c", cash_paise=cash, positions=positions)
        prices = {iid: int(rng.integers(5_000, 20_000)) for iid in ids}
        trades = tuple(
            Trade(
                ids[int(rng.integers(0, len(ids)))],
                BUY if rng.random() < 0.5 else SELL,
                int(rng.integers(1, 20)),
            )
            for _ in range(int(rng.integers(0, 4)))
        )
        t0 = time.perf_counter()
        check(portfolio, trades, client, ruleset, prices, instruments)
        samples.append((time.perf_counter() - t0) * 1000.0)

    samples.sort()
    p50 = samples[len(samples) // 2]
    p99 = samples[min(int(len(samples) * 0.99), len(samples) - 1)]
    return {"n": float(n), "p50_ms": p50, "p99_ms": p99}


def evaluate(config_path: Path | str, ruleset: RuleSet | None = None) -> dict[str, object]:
    """Run the system and compute metrics for the managed portfolio vs baselines."""
    from pm.agents.allocator import Allocator
    from pm.backtest import baselines, metrics

    res = run_system(config_path, ruleset)
    ruleset = ruleset or load_rules()
    instruments = {i.instrument_id: i for i in default_universe()}
    alloc = Allocator()

    # Managed aggregate value series (sum of client totals per day).
    n_days = res.summary.days
    managed = [
        sum(res.summary.history[c.client_id][d]["total"] for c in res.clients)
        for d in range(n_days)
    ]

    # Baselines aggregated across clients.
    bh = [0] * n_days
    ew = [0] * n_days
    for c in res.clients:
        weights = alloc.target_weights(c, ruleset)
        bh_series = baselines.buy_and_hold_series(
            list(instruments.values()), res.prices_by_day, INITIAL_CASH_PAISE, weights
        )
        ew_series = baselines.equal_weight_series(list(instruments.values()), res.prices_by_day, INITIAL_CASH_PAISE)
        for d in range(n_days):
            bh[d] += bh_series[d]
            ew[d] += ew_series[d]

    fills = res.ledger.fills
    port_weights = [
        {k: res.summary.history[c.client_id][d][k] / res.summary.history[c.client_id][d]["total"]
         for k in ("equity", "bond", "cash")}
        for c in res.clients for d in range(n_days)
    ]
    target_weights = [
        {k: float(alloc.target_weights(c, ruleset).get(k, 0)) for k in ("equity", "bond", "cash")}
        for c in res.clients for d in range(n_days)
    ]

    def block(series: list[int]) -> dict[str, float]:
        rets = metrics.simple_returns(series)
        return {
            "annualized_return": metrics.annualized_return(series),
            "volatility": metrics.volatility(rets),
            "sharpe": metrics.sharpe(rets),
            "max_drawdown": metrics.max_drawdown(series),
        }

    return {
        "hard_breaches": res.summary.hard_breaches,
        "executed_orders": res.summary.executed_orders,
        "turnover_paise": metrics.turnover_paise(fills),
        "transaction_costs_paise": metrics.transaction_costs_paise(fills),
        "tracking_error": metrics.tracking_error(port_weights, target_weights),
        "managed": block(managed),
        "buy_and_hold": block(bh),
        "equal_weight": block(ew),
    }