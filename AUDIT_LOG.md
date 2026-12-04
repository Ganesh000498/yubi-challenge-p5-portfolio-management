# AUDIT_LOG

Real entries only. Each time the AI makes a mistake that the user or a test catches,
append: what was wrong, the symptom, the diagnosis, and the fix. This log feeds
SUBMISSION.md section 8 (AI Assistance Audit Log).

## Template
### [phase] <short title>
- What was wrong:
- Symptom:
- Diagnosis:
- Fix:

### phase 2 — Wrong repo-root index in default rules path
- What was wrong: `DEFAULT_RULES_PATH` used `Path(__file__).resolve().parents[2]`, which
  resolves to `src/`, so the loader looked for `src/config/rules/v1.yaml`.
- Symptom: `FileNotFoundError: .../src/config/rules/v1.yaml` during test collection.
- Diagnosis: `__file__` is `src/pm/compliance/rule_config.py`; parents[2] is `src`, not the
  repo root. The config lives at `<root>/config/...`.
- Fix: use `parents[3]` (repo root). Verified correct for both the src/ layout and the
  Docker image (`/app/src/...` -> `/app/config/...`).

### phase 2 — Inconsistent Hypothesis price strategy
- What was wrong: the `prices` strategy could generate a dict missing instruments that
  positions/trades referenced, so the engine raised `KeyError` (not a compliance result).
- Symptom: 3 property tests failed with `KeyError: 'eq1'`; falsifying examples had `prices={}`.
- Diagnosis: test-data generation bug, not an engine bug. Soundness/metamorphic tests need
  every referenced instrument to have a price.
- Fix: replaced the open-ended dict strategy with `st.fixed_dictionaries` that always prices
  every instrument. Tests then pass (19 passed); no test was weakened.

### phase 4 — Recurrence of the parents-index path bug (runner)
- What was wrong: `DEFAULT_SCENARIO` in `backtest/runner.py` used `parents[2]` (-> `src/`),
  so the default scenario path resolved to `src/config/scenarios/default.yaml`.
- Symptom: `FileNotFoundError` in the baseline end-to-end test.
- Diagnosis: same root cause as the Phase 2 `rule_config` bug: for a file at
  `src/pm/<pkg>/<file>.py`, the repo root is `parents[3]`, not `parents[2]`.
- Fix: changed to `parents[3]`. Note for the future: centralize repo-root resolution in one
  helper to avoid this class of mistake recurring.

### phase 5 — Compliance-aware rebalancer: several design bugs caught by the zero-breach test
- What was wrong (multiple, found while driving hard breaches to 0):
  1. Per-batch TurnoverRule compared a single batch to an ANNUAL cap, rejecting the initial
     build from cash. Turnover is a cumulative/rolling constraint, not a post-trade state.
  2. Client generator excluded asset classes that have a positive minimum band (e.g. exclude
     equity while equity min is 50%), producing infeasible clients.
  3. Rebalancer ignored client.excluded_sectors when buying, so excluded instruments were
     proposed and rejected.
  4. Risk monitor cured only at HARD caps (too late) and was sell-only, so drift pushed an
     issuer over the hard cap while the bond class sat at its minimum (no room to sell).
  5. Universe had no low-grade equity (all grade 4-6) while conservative max grade is 3, so
     conservative clients could not hold any equity.
- Symptom: hard_breaches in the tens of thousands; executed_orders near zero.
- Diagnosis: the rebalancer/risk-monitor/universe/config were mutually inconsistent; the
  compliance engine itself was correct (it rejected the bad states).
- Fix: removed per-batch turnover from hard rules; generator no longer excludes asset
  classes; rebalancer filters excluded sectors; rebalancer AND risk monitor target SOFT caps
  (inside hard) with headroom; universe expanded to low-grade equity/bond with distinct
  issuers so every profile is feasible. Result: 50x500 run -> hard_breaches=0, rejected=0.

### phase 8 — Makefile omitted dev extras (user hit this in WSL)
- What was wrong: `test`/`lint`/`typecheck` targets ran `uv run pytest|ruff|mypy` without
  `--extra dev`, so `uv` never installed the dev dependencies.
- Symptom: `error: Failed to spawn: pytest  cause: No such file or directory (os error 2)`
  on a fresh WSL checkout (`make test`).
- Diagnosis: pytest/ruff/mypy are declared under the `dev` optional-dependency group; a plain
  `uv run` only installs the default deps. The Windows runs had used `--extra dev` manually,
  masking the Makefile bug.
- Fix: added `--extra dev` to the `test`, `lint`, and `typecheck` targets. `uv` now auto-syncs
  the dev deps on first run in any clean environment.