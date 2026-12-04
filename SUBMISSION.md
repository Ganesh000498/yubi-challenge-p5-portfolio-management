# Problem 5 — Autonomous Portfolio Management System

Candidate Name: Ganesh V
Institution & Roll Identifier: Madras Institute of Technology, Anna University | 2023503045
GitHub Repository Link: https://github.com/Ganesh000498/yubi-challenge-p5-portfolio-management
Target Commit Hash: d3ec34236c14328e53dc52524326ea36c9a982ba

## 1. Problem Definition
Continuously manage 50 distinct client portfolios over a simulated two-year horizon
(>=500 trading days) with ZERO compliance breaches and ZERO unsuitable trades, while still
performing real portfolio management (not a no-op). The system is evaluated on held-out
clients, seeds, rules and stress scenarios, so no logic may be hardcoded to one dataset.

## 2. Solution Approach with usecase
A multi-agent system proposes trades; a deterministic, pure compliance engine is the only
authority. Usecase: a wealth manager onboarding 50 clients with different risk profiles,
horizons, liquidity needs and exclusions. Each day the agents rebalance toward targets,
handle cash-flow events, and cure passive drift; every proposal is validated against the
POST-TRADE state before a serialized gate writes it to an append-only ledger.

## 3. User Interface Design wherever applicable
CLI (`python -m pm.cli run|bench --config ...`) prints a run summary; `bench` also emits
charts to `reports/` (equity curve vs baselines, drawdown). No GUI; deterministic text output.

## 4. System Architecture & Technical Approach
Layered `src/pm/`: domain (integer-paise money, Decimal ratios), market (seeded simulator,
no-look-ahead feed), clients (seeded generator), compliance (config-driven rules + pure
`check()` + passive scanner), agents (allocator, rebalancer, risk_monitor, cashflow,
orchestrator, rogue), execution (serialized gate, broker sim, ledger), audit (replayable
trail), backtest (runner, metrics, baselines, report). Rules are versioned YAML data, not code.
The only path to the ledger is the gate. All randomness is an explicit seeded numpy Generator.

## 5. Invariants, Concurrency & Edge Conditions
Proven by automated tests: soundness (ALLOW => post-trade satisfies every rule, checked vs an
independent Fraction oracle with Hypothesis); zero hard breaches over 50x500; rejected trade
mutates nothing; cash never negative and ledger reconciles exactly; determinism (identical
ledger+audit); mid-run rule/profile change enforced next check; rogue fuzz 100% rejected;
no look-ahead (poisoned future); batch atomicity; metamorphic scaling; exact integer boundary.
Concurrency: per-client serialized gate, all-or-nothing batches.

## 6. Empirical Benchmarks & Performance Metrics
Environment: Python 3.11, seed 12345, 50 clients x 500 days, development laptop.
Full run 25.2s (<3 min). Compliance latency p50=0.042ms, p99=0.195ms (n=2000).
Executed orders=22996, rejected=0, fills=43956, soft breaches=15, HARD BREACHES=0.

| Strategy | Annual return | Sharpe | Max drawdown |
|---|---|---|---|
| Managed | -3.8% | -0.40 | 29.5% |
| Buy-and-hold | -0.1% | 0.01 | 27.3% |
| Equal-weight | -0.5% | -0.03 | 30.4% |

Managed trails buy-and-hold by ~3.7 pts/yr: the crash-heavy synthetic market punishes active
rebalancing, and turnover (1.38e9 paise) plus costs (4.4e7 paise) are the likely drag; raising
the rebalancer cost threshold to cut turnover is a possible improvement.
ABLATION (120 days x 10 clients): ungated agents = 34,632 hard breaches; gated = 0. Tests: 37 passed.

## 7. Trade-Off Analysis & Scalability Limits
Compliance is a pure function (simple, defensible, testable) but recomputes the full post-trade
state each check; O(rules x positions) per check, fine at 50 clients but linear in clients.
Rule-as-data adds a config layer but lets rules change without touching agents. Integer money
avoids float error at the cost of explicit rounding code. Limits: single-process, in-memory;
no real settlement, corporate actions, or taxes; synthetic universe and rule values are
ASSUMPTIONS, not regulation.

## 8. AI Assistance Audit Log (Mandatory)
AI tools used (detailed): Kilo Code, used as the VS Code extension, was the primary coding
agent for the entire implementation (design, code, tests, docs); the model behind it in this
project was Claude (Opus 4.x, via OpenRouter). Cursor was used only to create AGENTS.md (the
project brief), not to write any code. No Antigravity or other AI coding tools were used.
All code was AI-generated under human direction and verified by the test suite. Real entries (see AUDIT_LOG.md):
- Wrong repo-root index (`parents[2]` vs `parents[3]`) in default rules/scenario paths;
  symptom FileNotFoundError; fixed to `parents[3]`.
- Hypothesis price strategy omitted referenced instruments -> KeyError; fixed with
  fixed_dictionaries pricing every instrument (no test weakened).
- Rebalancer/risk-monitor/universe inconsistency caused tens of thousands of hard breaches;
  fixed by removing per-batch turnover, targeting SOFT caps with headroom, filtering
  exclusions, and adding low-grade equity so every profile is feasible -> hard_breaches=0.
- Makefile omitted dev extras -> `pytest` not found on a fresh WSL checkout; fixed with `--extra dev`.