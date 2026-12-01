# Roadmap: WISHENKA-349

## Task Metadata

- **Implementation language**: Python (the new automated test). The Mini App
  JavaScript is the subject of the check and is not expected to change.

## Step Status

- [x] **STEP 1: Requirements Gathering and Documentation**
  - Artifact: `ai-tasks/WISHENKA-349/10-requirements.md`
  - Premise checked at `cd17aa2`: it holds. On Python 3.13.5 the Mini App set and
    `str.isspace()` both have 29 code points over `U+0000..U+10FFFF`, with no difference.
    Python 3.12 (Dockerfile, CI) was not available locally and was not checked.
- [x] **STEP 2: High-Level Architecture Design**
  - Artifact: `ai-tasks/WISHENKA-349/20-architecture.md`
  - Design: one new test, `tests/test_miniapp_space_parity.py`, probing the shipped
    `stripEdgeSpaces` in Node. Proposes Step 3 as `N/A — no behavioral change`.
- [x] **STEP 3: Failing Repro Test**
  - [x] N/A — no behavioral change (test-only guard; rationale reviewed with Step 2)
- [x] **STEP 4: Development**
  - [x] Added `tests/test_miniapp_space_parity.py` as designed; no production change,
    `miniapp.js` untouched. It passes on Python 3.13.5, Node 20.19.2.
  - [x] One-off mutation proof (in memory): all five mutations raised `AssertionError` with
    the expected text (`U+FEFF` only in the Mini App; `U+3000` only in Python;
    `Mini App edge-space set is empty`; `ReferenceError: PYTHON_SPACES is not defined`;
    `stripEdgeSpaces is not a function in miniapp.js`).
  - [x] No-node run: FAILED (not skipped) with
    `node is required for this check and was not found on PATH`.
  - [x] `make test`: 3167 passed, 2 skipped, 2 failed (known, WISHENKA-372):
    `tests/test_wishenka_60_repro.py::test_purge_finished_cleans_terminal_reminder_outbox_rows`,
    `tests/test_wishenka_181_observability.py::test_retention_purge_and_cleanup_cycle_structured_logging`.
  - [x] `make analyze`: Ruff, format check and Mypy clean.
- [x] **STEP 5: Code Cleanup**
  - [x] Report: `ai-tasks/WISHENKA-349/40-code-cleanup.md`. No code changes were needed.
  - [x] `make analyze`: Ruff, format check and Mypy clean.
  - [x] `make test`: 3165 passed, 2 skipped, 4 failed: two known (WISHENKA-372) and two
    others that passed on a serial re-run (node ids in the report).
- [x] **STEP 6: Observability**
  - [x] Report: `ai-tasks/WISHENKA-349/50-observability.md`
  - [x] Production logging and metrics: N/A — test-only change. No code changes.
- [x] **STEP 7: Technical Debt Analysis**
  - [x] Report: `ai-tasks/WISHENKA-349/60-tech-debt.md`
  - [x] No blockers. One follow-up (Lowest): clearer, bounded failure messages in the new
    test. Python 3.12 parity stays unverified until CI runs.
- [x] **STEP 8: Dev Docs**
  - [x] `doc/dev/testing.md`: new section on the edge-space parity guard (scope, Node,
    failure handling, Python 3.12 not verified, limits and WISHENKA-409).
  - [x] `doc/dev/miniapp.md`: pointer to that section from the client name rules.
- [x] **COMMIT: Commit Changes**

## Status Legend

- `[ ]` — step not started
- `[/]` — step in progress
- `[x]` — step completed and accepted (acceptance gate passed)

See the `td-roadmap` skill for who writes which mark and when.

## Artifacts

### STEP 1: Requirements

- `ai-tasks/WISHENKA-349/10-requirements.md`

### STEP 2: Architecture

- `ai-tasks/WISHENKA-349/20-architecture.md`

### STEP 3: Failing Repro

- Automated red test(s) under `tests/` (or N/A note in roadmap)

### STEP 4: Development

- Source code
- Tests
- Documentation updates

### STEP 5: Code Cleanup

- `ai-tasks/WISHENKA-349/40-code-cleanup.md`

### STEP 6: Observability

- `ai-tasks/WISHENKA-349/50-observability.md`

### STEP 7: Technical Debt

- `ai-tasks/WISHENKA-349/60-tech-debt.md`

### STEP 8: Dev Docs

- `doc/dev/`

### COMMIT

- No artifact recorded here beyond the `[x]` mark above. Branch name and commit hash are reported
  in chat only, never written to this file.
