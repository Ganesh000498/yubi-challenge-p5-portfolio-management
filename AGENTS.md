# PROJECT BRIEF: Yubi Engineering Campus Challenge, Problem 5: Autonomous Portfolio Management System

The attached PDF (Yubi_Assignment.pdf) is the source of truth for submission rules. Re-read it
whenever a decision touches repo layout, dependencies, tests, SUBMISSION.md, or deadlines.

## 1. Goal
Build a multi-agent system that manages 50 distinct client portfolios continuously over a
simulated two-year horizon with ZERO compliance breaches and ZERO unsuitable trades. Agents
propose; a deterministic compliance engine validates every trade before execution. The system
will be evaluated on out-of-sample clients, rules, data, and stress scenarios. No hardcoded or
overfit logic.

## 2. Hard requirements from the PDF (non-negotiable)
- Repo layout: README.md, SUBMISSION.md, Dockerfile, src/, tests/ (plus Makefile, data/sample/).
- One command (`make run`) builds and runs end-to-end on sample data in UNDER 3 MINUTES.
- Strict dependency pinning: exact versions in a lockfile; Docker build must succeed from a clean
  machine. Pin the base image by version (and digest if possible).
- Automated tests proving core invariants (section 7), including absolute compliance boundary
  enforcement.
- No hardcoded logic or lookup tables tuned to one dataset. Evaluate on held-out clients, seeds,
  and rule sets.
- SUBMISSION.md: max 800 words, following the PDF's 8-section template (including the mandatory
  AI Assistance Audit Log).
- Codebase freeze at the deadline: Sunday 5:00 PM IST. Keep commits small and frequent.

## 3. Tech stack
- Python 3.11 pinned with `uv` (uv.lock) or pip-tools with hashes. NumPy/pandas for simulation,
  `decimal`/integers for money, pytest + hypothesis for tests, matplotlib for report charts.
  Optional: cvxpy or scipy for constrained optimization ONLY if simpler methods are insufficient.
- No LLM dependency in the core path. Any LLM use (e.g. explanations) is optional, behind a
  feature flag, with a deterministic mock by default so `make run` is offline and reproducible.
- Every dependency needs a reason.

## 4. Architecture
```
yubi-challenge-portfolio-mgmt/
├── README.md  SUBMISSION.md  AUDIT_LOG.md  Dockerfile  Makefile  pyproject.toml  uv.lock
├── src/pm/
│   ├── domain/       money.py (integer paise, Decimal ratios, rounding rules), models.py
│   │                 (Client, Portfolio, Position, Instrument, Trade, Order)
│   ├── market/       simulator.py (seeded prices, regimes, crash window), data_feed.py
│   │                 (exposes ONLY data up to day t; no look-ahead)
│   ├── clients/      generator.py (50 seeded clients: risk profile, horizon, liquidity needs,
│   │                 restrictions, cash-flow events)
│   ├── compliance/   rules.py (rule classes), engine.py (pure function check()), rule_config.py
│   │                 (versioned YAML/JSON rule loader), scanner.py (daily passive-breach scan)
│   ├── agents/       base.py, allocator.py, rebalancer.py, risk_monitor.py, cashflow.py,
│   │                 orchestrator.py, rogue.py (adversarial agent for tests only)
│   ├── execution/    gate.py (serialized per-client gate), broker_sim.py (lots, costs,
│   │                 settlement), ledger.py (append-only)
│   ├── audit/        trail.py (every proposal, decision, reason; replayable)
│   ├── backtest/     runner.py, metrics.py (Sharpe, drawdown, tracking error, turnover),
│   │                 baselines.py, report.py
│   └── cli.py
├── tests/            unit/  invariants/  property/  adversarial/
└── config/           rules/*.yaml (versioned rule sets), scenarios/*.yaml
└── data/sample/      small seeded scenario configs (generated, not hand-tuned tables)
```
KEY DESIGN RULES:
- Compliance engine is a PURE FUNCTION: `check(portfolio_state, proposed_trades, client, rules)
  -> Decision(ALLOW | REJECT, reasons[])`. It has no dependency on agents, never mutates its input,
  and always evaluates the POST-TRADE state (apply trades to a copy, then check all rules).
- Rules are DATA (versioned config), not code constants. Adding or changing a rule must not
  require changing agents.
- Agents can only emit proposals. The ONLY path to the ledger is through execution/gate.py.
- Per-client serialized gate: concurrent proposals are queued and validated against the running
  post-trade state. Multi-trade batches are all-or-nothing.
- Do not invent regulatory specifics. Rule values are CONFIG with clearly documented ASSUMPTIONS
  in README. Note that real limits must come from actual regulations or the evaluators' spec.

## 5. Domain and agent design
**Client model**: risk profile (e.g. conservative / moderate / aggressive), investment horizon,
liquidity needs, restrictions (excluded sectors / asset classes), max single-issuer share, and
cash-flow events (contributions / withdrawals). Support profile and rule CHANGES mid-simulation.

**Rule types (all config-driven)**: asset-class min/max bands per risk profile; single issuer and
sector concentration; min cash buffer; liquidity bucket minimum; product risk grade <= client risk
tolerance; exclusion lists; turnover cap; max single-trade size; no short selling / no leverage;
cash never negative.

**Soft vs hard limits**: each band has a soft limit (triggers corrective rebalancing) strictly
inside the hard limit (never to be exceeded). The daily scanner marks portfolios to market and
detects passive breaches caused by price drift BEFORE they reach hard limits.

**Agents (deterministic: rule-based or constrained optimization)**
- Allocator: target weights from profile (e.g. constrained mean-variance or risk-parity within
  bands). Must respect exclusions by construction, but never relied on for compliance.
- Rebalancer: generates trades to correct drift toward targets; trades sized to remain compliant
  and cost-aware (skip rebalances below a cost threshold).
- Risk monitor: soft-limit warnings, drawdown triggers, de-risking proposals.
- Cash-flow agent: handles contributions/withdrawals; raises liquidity in a compliant order.
- Orchestrator: schedules agents per client per day, collects proposals, submits to the gate.
- Rogue agent (tests only): proposes illegal trades; 100% must be rejected.

**Execution simulator**: lot sizes, transaction costs, cash settlement, append-only ledger.

**Simulation integrity**: agents see only data up to day t. Seeded RNG passed explicitly. No hidden
global state.

## 6. Anti-trivial-solution rule
An agent that never trades trivially has zero breaches. The system MUST demonstrate real portfolio
management: rebalancing actually occurs, tracking error to target is bounded, and risk-adjusted
returns are compared against buy-and-hold and equal-weight baselines.

## 7. Invariants that MUST be proven by automated tests
1. SOUNDNESS: if the engine returns ALLOW, the post-trade portfolio satisfies EVERY rule. Verify
   with Hypothesis against a slow, independent oracle checker written separately from the engine.
2. Zero hard-limit breaches and zero unsuitable trades across all 50 clients over the full
   two-year run (>=500 trading days), including breaches caused passively by price drift.
3. A rejected trade never mutates any state.
4. Cash never negative; positions always reconcile exactly with the ledger; no phantom or
   duplicate fills.
5. Determinism: same seed + config => byte-identical ledger and audit trail.
6. Mid-run rule change or client risk-profile change is enforced from the very next check.
7. Rogue agent: proposals of illegal trades (over-concentration, excluded sector, over-risk
   product, leverage, overdraft, oversize) are rejected 100% of the time (fuzzed).
8. No look-ahead: data feed never returns data later than day t (test with a poisoned future).
9. Batch atomicity: a batch with one illegal trade executes none of its trades.
10. Metamorphic: scaling a portfolio and its trade by the same constant does not change the decision.
11. Boundary exactness: a trade landing exactly on a limit is handled per the documented rule
    (allowed or rejected) with integer arithmetic, no float error.
12. Every decision has a logged reason and rule ID, and the audit trail can replay the run.

## 8. Adversarial scenarios (tests/adversarial/)
market crash window with forced de-risking; rapid drift breaching soft limits; client with
withdrawal larger than liquid holdings; contributions arriving mid-rebalance; two agents proposing
jointly-illegal trades; rule tightened mid-simulation so existing portfolios become non-compliant
(must cure compliantly); instrument becomes illiquid or delisted; excluded-sector instrument
re-classified; rounding at exact limit boundaries.

## 9. Benchmarks / evidence (via `make run` and `make bench`)
- Sharpe, max drawdown, tracking error vs target, turnover, transaction costs, per client and
  aggregate, vs buy-and-hold and equal-weight baselines.
- ABLATION: unconstrained agents (no gate) produce N breaches; gated system produces 0. Also report
  the return cost of compliance.
- Rejection counts by rule, and cure-time distribution for passive breaches.
- Compliance check latency p50/p99, and end-to-end runtime for 50 clients x 2 years.
- Held-out evaluation: client sets, seeds, and rule sets NOT used during development.
- Record environment (CPU, Python version, seeds) with every reported number. Report only numbers
  actually produced by the code. Never invent or estimate results.

## 10. Engineering rules for you (the coding agent)
- Work ONE PHASE at a time (see kickoff message). After each phase: run all tests, summarize what
  was built, list assumptions, then STOP and wait for my approval.
- Tests first for invariants: write the failing test, then the implementation.
- Never weaken or delete a test to make it pass. If a test seems wrong, explain and ask.
- Type hints, docstrings stating units and conventions, small pure functions, no globals, all
  randomness through an explicit seeded `numpy.random.Generator`.
- Money in integer paise; ratios as Decimal or fixed-point with explicit rounding. No float
  equality on money or limits.
- The oracle checker in tests must be written independently of the engine (different structure,
  deliberately simple) so it can catch engine bugs.
- I must be able to defend every line in a live interview, so prefer simple, readable designs.
- Never claim something works unless you ran it. Show command output.
- AUDIT_LOG.md: whenever you (the AI) make a mistake that I or a test catches (e.g. checking
  pre-trade instead of post-trade state, float rounding at limits, look-ahead leak, batch
  ordering bug), append an entry: what was wrong, symptom, diagnosis, fix. I need real entries
  for SUBMISSION.md section 8.
- Do not invent regulations, rule values, or the evaluators' data format. Make them config and
  flag them as ASSUMPTIONS in README.

## 11. Definition of done
`make run` completes in <3 min from a clean Docker build; `make test` is green; benchmarks and
ablation are generated; README documents architecture and run commands; SUBMISSION.md is <=800
words and follows the PDF template; dependencies fully pinned; AUDIT_LOG.md has real entries.
