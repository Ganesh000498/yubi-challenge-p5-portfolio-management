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