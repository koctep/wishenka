# Roadmap: WISHENKA-169

## Task Metadata

- **Implementation language**: Python

## Step Status

- [x] **STEP 1: Requirements Gathering and Documentation**
  - `ai-tasks/WISHENKA-169/10-requirements.md` — business requirements, user stories, scope, and Definition of Done documented; bug confirmed present on HEAD.
- [x] **STEP 2: High-Level Architecture Design**
  - `ai-tasks/WISHENKA-169/20-architecture.md` — `_NON_FAILURE_EXIT_STATUSES` shared across `pytest_unconfigure` and `pytest_terminal_summary`, plus `tests/test_conftest_run_cleanup.py` test plan
- [x] **STEP 3: Failing Repro Test**
  - [x] `tests/test_conftest_run_cleanup.py` — red repro for exit status `5` (`NO_TESTS_COLLECTED`) (2 failed, 8 passed)
- [x] **STEP 4: Development**
  - [x] Added `_NON_FAILURE_EXIT_STATUSES` (`OK`, `NO_TESTS_COLLECTED`) in `tests/conftest.py` and updated `pytest_unconfigure` and `pytest_terminal_summary` to treat exit status `5` as non-failing.
- [x] **STEP 5: Code Cleanup**
  - `ai-tasks/WISHENKA-169/40-code-cleanup.md` — verified `make analyze` (`311` files) and targeted pytest (`15 passed`) with zero cleanup fixes needed
- [x] **STEP 6: Observability**
  - `ai-tasks/WISHENKA-169/50-observability.md` — N/A production logging/metrics (test-harness only; diagnosis notice preserved for failures, suppressed for `OK` and `NO_TESTS_COLLECTED`)
- [x] **STEP 7: Technical Debt Analysis**
  - `ai-tasks/WISHENKA-169/60-tech-debt.md` — analyzed `tests/conftest.py` and `tests/test_conftest_run_cleanup.py`; no blockers or required follow-up debt items found (timeout markers verified present)
- [x] **STEP 8: Dev Docs**
  - `doc/dev/testing.md` — updated run-directory cleanup and `"test files kept for diagnosis: ..."` troubleshooting notes to document that exit status `5` (`NO_TESTS_COLLECTED`) is treated as non-failing via `_NON_FAILURE_EXIT_STATUSES` in `tests/conftest.py`
- [x] **COMMIT: Commit Changes**

## Status Legend

- `[ ]` — step not started
- `[/]` — step in progress
- `[x]` — step completed and accepted (acceptance gate passed)

See the `td-roadmap` skill for who writes which mark and when.

## Artifacts

### STEP 1: Requirements

- `ai-tasks/WISHENKA-169/10-requirements.md`

### STEP 2: Architecture

- `ai-tasks/WISHENKA-169/20-architecture.md`

### STEP 3: Failing Repro

- Automated red test(s) under `tests/` (or N/A note in roadmap)

### STEP 4: Development

- Source code
- Tests
- Documentation updates

### STEP 5: Code Cleanup

- `ai-tasks/WISHENKA-169/40-code-cleanup.md`

### STEP 6: Observability

- `ai-tasks/WISHENKA-169/50-observability.md`

### STEP 7: Technical Debt

- `ai-tasks/WISHENKA-169/60-tech-debt.md`

### STEP 8: Dev Docs

- `doc/dev/`

### COMMIT

- No artifact recorded here beyond the `[x]` mark above. Branch name and commit hash are reported
  in chat only, never written to this file.
