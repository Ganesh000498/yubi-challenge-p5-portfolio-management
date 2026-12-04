# PROGRESS

A fresh session must be able to resume from AGENTS.md + this file alone.

## Phases completed
- Phase 0: Scaffold (repo layout, pyproject + uv.lock, Dockerfile, Makefile, module stubs,
  config + data/sample, AUDIT_LOG.md, PROGRESS.md, README/SUBMISSION skeletons).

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
- Base image pinned by version; digest pinning pending (docker not verified locally).

## Commit SHA
- Pending (to be filled after `make test` is green and the user approves the commit).