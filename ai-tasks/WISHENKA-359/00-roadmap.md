# Roadmap: WISHENKA-359

## Task Metadata

- **Implementation language**: Python

## Step Status

- [x] **STEP 1: Requirements Gathering and Documentation**
  - `ai-tasks/WISHENKA-359/10-requirements.md` — documented business goals, user stories, scope, and Definition of Done
- [x] **STEP 2: High-Level Architecture Design**
  - `ai-tasks/WISHENKA-359/20-architecture.md` — documented component design, CDP header/cookie interfaces, and Step 3 failing repro plan
- [x] **STEP 3: Failing Repro Test**
  - `tests/test_conftest_open_page.py` — red tests for cookie-mode `accept_language` forwarding, `Settings.session_cookie_name`, and anonymous `accept_language` forwarding
- [x] **STEP 4: Development**
  - `tests/browser_cdp.py`, `tests/conftest.py`, `tests/test_conftest_open_page.py` — `CdpPage.set_extra_headers` reused by `set_bearer`; `_open_page` reads `Settings().session_cookie_name` and forwards `Accept-Language` in cookie/anonymous modes; 16/16 targeted tests, `ruff`, and `mypy` pass
- [x] **STEP 5: Code Cleanup**
  - `ai-tasks/WISHENKA-359/40-code-cleanup.md` — verified `make analyze` (`310` files) and targeted tests (`6 passed`) with zero cleanup fixes needed
- [x] **STEP 6: Observability**
  - `ai-tasks/WISHENKA-359/50-observability.md` — documented N/A justification (test-infrastructure only; avoids leaking tokens/cookies)
- [x] **STEP 7: Technical Debt Analysis**
  - `ai-tasks/WISHENKA-359/60-tech-debt.md` — 0 blockers, 3 Low/NON-BLOCKER follow-ups documented
- [x] **STEP 8: Dev Docs**
  - `doc/dev/testing.md` — documented `CdpPage.set_extra_headers`, `_open_page` `accept_language` forwarding across `bearer`/`cookie`/anonymous modes, and `Settings().session_cookie_name`
- [x] **COMMIT: Commit Changes**

## Status Legend

- `[ ]` — step not started
- `[/]` — step in progress
- `[x]` — step completed and accepted (acceptance gate passed)

See the `td-roadmap` skill for who writes which mark and when.

## Artifacts

### STEP 1: Requirements

- `ai-tasks/WISHENKA-359/10-requirements.md`

### STEP 2: Architecture

- `ai-tasks/WISHENKA-359/20-architecture.md`

### STEP 3: Failing Repro

- Automated red test(s) under `tests/` (or N/A note in roadmap)

### STEP 4: Development

- Source code
- Tests
- Documentation updates

### STEP 5: Code Cleanup

- `ai-tasks/WISHENKA-359/40-code-cleanup.md`

### STEP 6: Observability

- `ai-tasks/WISHENKA-359/50-observability.md`

### STEP 7: Technical Debt

- `ai-tasks/WISHENKA-359/60-tech-debt.md`

### STEP 8: Dev Docs

- `doc/dev/`

### COMMIT

- No artifact recorded here beyond the `[x]` mark above. Branch name and commit hash are reported
  in chat only, never written to this file.
