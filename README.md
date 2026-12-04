# Yubi Challenge — Problem 5: Autonomous Portfolio Management System

Multi-agent system that manages 50 client portfolios over a simulated two-year horizon
with **zero compliance breaches** and **zero unsuitable trades**. Agents only *propose*;
a pure, deterministic compliance engine validates every trade against the **post-trade**
state before execution.

## Quick start
```bash
make run     # end-to-end run on sample data (< 3 min)  [needs uv]
make test    # invariant + unit + property + adversarial tests
make bench   # benchmarks + ablation
```

### Run with Docker (no uv needed)
```bash
docker build -t yubi-p5 .
docker run --rm yubi-p5 run --config data/sample/scenario.sample.yaml
```

## Architecture
![Architecture](docs/architecture.png)
```
src/pm/
  domain/      money (integer paise), models
  market/      seeded simulator, no-look-ahead data feed
  clients/     seeded 50-client generator
  compliance/  rules, pure check() engine, versioned loader, passive scanner
  agents/      allocator, rebalancer, risk_monitor, cashflow, orchestrator, rogue
  execution/   serialized gate, broker sim, append-only ledger
  audit/       replayable trail
  backtest/    runner, metrics, baselines, report
  cli.py
config/        rules/*.yaml (versioned), scenarios/*.yaml
data/sample/   small seeded example configs
tests/         unit/ invariants/ property/ adversarial/
```

## Daily execution flow
![Daily execution flow](docs/daily_flow.png)
Per day, per client: apply cash flows (raising liquidity via a sell if needed), rebalance
toward target weights, then a sell-only risk-monitor cure loop for residual drift. Every
proposal passes through the batch-atomic gate, which validates the POST-TRADE state: ALLOW
executes via the broker and appends to the ledger; REJECT logs the rule id/reason and leaves
the portfolio unchanged.

## Key design rules
- Compliance `check()` is a **pure function**; evaluates post-trade state; never mutates input.
- Rules are **data** (versioned config), not code constants.
- The **only** path to the ledger is `execution/gate.py` (serialized, batch-atomic).
- Money in **integer paise**; ratios `Decimal`; explicit rounding; no float money/limits.
- All randomness via an explicit seeded `numpy.random.Generator`; no look-ahead.

## Assumptions (NOT regulatory advice)
- Rule values, instrument universe, and client risk-profile bands are **illustrative config**,
  not taken from any real regulation. See `config/rules/v1.yaml`.
- "Compliance breach" = hard-limit violation. "Unsuitable trade" = a proposal the engine rejects.
- Boundary convention: a trade landing exactly on a hard limit is **ALLOWED** (inclusive).

## Toolchain
Python 3.11 (pinned `==3.11.*`), `uv` for reproducible installs, `uv.lock` committed.