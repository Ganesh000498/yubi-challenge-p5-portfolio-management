# PROGRESS

A fresh session must be able to resume from AGENTS.md + this file alone.

## Phases completed
- Phase 0: Scaffold (repo layout, pyproject + uv.lock, Dockerfile, Makefile, module stubs,
  config + data/sample, AUDIT_LOG.md, PROGRESS.md, README/SUBMISSION skeletons).
- Phase 1: Domain core — integer-paise money + Decimal ratio rounding (ROUND_HALF_UP,
  float rejected); models (Client, Portfolio, Position, Instrument, Trade, Order,
  CashFlowEvent); append-only Ledger with exact reconcile(); seeded MarketSimulator
  (regimes incl. crash window, deterministic per seed); no-look-ahead DataFeed
  (one-way cursor, LookAheadError). Tests: money rounding, ledger reconciliation,
  invariant 8 (poisoned future), simulator determinism, crash drawdown. 15 passed.
- Phase 2: Compliance engine — config-driven rule classes (asset bands, issuer/sector
  concentration, risk grade, exclusions, min cash, liquidity, turnover, trade size,
  no short/leverage, cash>=0); versioned YAML loader (Decimal via str, never float);
  pure check() on POST-TRADE state (deep-copies input, all-or-nothing, non-positive
  value rejected). Independent Fraction-based oracle + Hypothesis tests for invariants
  1 (soundness), 3 (no mutation on reject), 10 (metamorphic scaling), 11 (boundary
  exactness). 19 passed; ruff + mypy clean. AUDIT_LOG: 2 entries.
- Phase 3: Execution layer — seeded 50-client generator (distinct profiles/restrictions/
  cash-flows, numpy Generator); BrokerSimulator (lot validation, bps+min fee, cash
  settlement, atomic batch); AuditTrail (append-only, replayable, rule ids + reasons);
  ExecutionGate (per-client lock = serialized, batch-atomic, only path to ledger).
  Tests: invariants 4 (reconcile, no phantom/duplicate fills, cash>=0), 9 (atomicity),
  12 (audit replay + rule ids). 22 passed; ruff + mypy clean.
- Phase 4: Agents + orchestration + baseline run — Allocator (band midpoints, exclusions),
  Rebalancer (cost-aware, lot-aligned, issuer-capped, cash-limited), CashFlowAgent
  (contributions/withdrawals + liquidity raising), PassiveScanner (soft/hard bands),
  Orchestrator (per client/day: cashflow -> rebalance -> scan, all via gate), runner + CLI.
  Ledger extended with cash-flow adjustments (reconcile still exact). BASELINE RUNS:
  `python -m pm.cli run` = 500 days x 50 clients in ~4s. 24 passed; ruff + mypy clean.
  NOTE: naive baseline has many rejections/breaches; Phase 5 risk monitor cures to zero.
- Phase 5: Risk monitor (soft-cap de-risking, sell-only cure, excluded/grade/cash handling),
  compliance-aware rebalancer (issuer/sector/class/cash soft caps, grade + exclusion filter),
  rogue agent, orchestrator cure loop. Invariants 2 (50x500 hard_breaches=0, rejected=0),
  6 (mid-run rule/profile change enforced next check), 7 (rogue fuzz 100% rejected);
  ablation (ungated>0, gated=0); adversarial suite (large withdrawal, reclassification,
  crash de-risking). 32 passed; ruff + mypy clean. AUDIT_LOG: +1 consolidated entry.
- Phase 6: Baselines (buy-and-hold, equal-weight) + metrics (Sharpe, max drawdown,
  tracking error, turnover, transaction costs) + evaluate() + held-out (seed 999, 12
  clients, tightened v2 rule set) + determinism (invariant 5: identical ledger+audit).
  Anti-trivial evidence: executed_orders>0, turnover>0, tracking error finite.
  Full-run metrics: managed Sharpe -0.40, maxDD 29.5%, TE 0.085, 0 hard breaches,
  turnover 1.38e9 paise, costs 4.4e7 paise. 35 passed; ruff + mypy clean.
- Phase 7: Benchmarks + reporting — report.generate_report() (equity-curve + drawdown
  PNGs via matplotlib Agg), runner.measure_check_latency() (p50/p99 over random
  post-trade states), CLI `bench` (full-run wall time + latency + charts). BENCH:
  full_run 25.2s (<3min), check latency p50 0.042ms / p99 0.195ms (n=2000),
  hard_breaches=0, executed_orders=22996. 37 passed; ruff + mypy clean.
- Phase 8: Submission — SUBMISSION.md (<=800 words, 8-section template + AI audit log,
  candidate details), Makefile dev-extras fix, AUDIT_LOG entry. Target commit = code commit.

## Decisions approved by the user
- Use the existing GitHub repo (cloned into this folder); user pushes, never the agent.
- Source of truth: AGENTS.md + the assignment PDF text (PDF at
  C:\Users\ganes\OneDrive\Dokumen\Yubi Assignment.pdf; this model cannot read PDF input).
- Toolchain: Python 3.11.18 + uv 0.13.12 (installed). Lockfile = uv.lock.
- Boundary convention (assumption): trade landing exactly on a hard limit is ALLOWED.
- Rule values, instrument universe, risk profiles are config-driven ASSUMPTIONS.

## Open assumptions (to confirm before Phase 8 / submission)
- "Compliance breach" = hard-limit violation; "unsuitable trade" = engine REJECT.
- Instrument universe, profile bands, and rule numbers are illustrative, not regulatory.
- Base image `python:3.11.18-slim-bookworm` verified present on Docker Hub; digest pin optional.
- Docker build/run not executed locally (docker not installed on the dev host); Dockerfile
  sets `PATH=/app/.venv/bin` so the synced venv is used.

## Commit SHA
- Phase 0: d7244942919d5ddad6fafb70972612ddc2b78bcf (pushed to origin/main).
- Phase 1: 69a65567f6a24bcd94b269dbff1e8d219ef176b5 (pushed to origin/main).
- Phase 2: 98cf8dff214c95d788f0a122580140e68e07c109 (pushed to origin/main).
- Phase 3: 3447f0ef3e6fc766d5ce51af050dc383771418fc (pushed to origin/main).
- Phase 4: b66d68cc271fd68fd093dab7298be31f4eb662c8 (pushed to origin/main).
- Phase 5: e02c33826ce0ab4c211e3aeeb56632104ae32518 (pushed to origin/main).
- Phase 6: 316b8160174c59eda60e5462ee252019052a00c9 (pushed to origin/main).
- Phase 7: 3d3858f (pushed to origin/main).
- Phase 8: 3894931 (code) + 45bf8a4 (docs) (pushed to origin/main).
- Final HEAD at submission: 687c96b773c0fcad23641d2925c2ec1ed406b40b (docs-only after d3ec342).
- SUBMISSION target commit (Dockerfile PATH fix): d3ec34236c14328e53dc52524326ea36c9a982ba.
- Push command (user runs): `git push origin main`