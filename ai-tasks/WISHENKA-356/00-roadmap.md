# Roadmap: WISHENKA-356

## Task Metadata

- **Implementation language**: Python

## Step Status

- [x] **STEP 1: Requirements Gathering and Documentation**
  - `ai-tasks/WISHENKA-356/10-requirements.md`
  - Business goal and functional requirements documented for aligning the anonymous public wishlist view verification with the giver projection contract (aggregate availability visible and updated on reservation, individual reservation details hidden, recipient isolation preserved).
- [x] **STEP 2: High-Level Architecture Design**
  - `ai-tasks/WISHENKA-356/20-architecture.md`
  - Verified current state of `tests/test_bot_entry_repro.py` and `GET /api/public/wishlists/{token}/view` after commit `5df3877`; documented remaining docstring/assertion alignment and `N/A — no behavioral change` for Step 3.
- [x] **STEP 3: Failing Repro Test**
  - [x] *N/A — no behavioral change (production contract and core assertions already in place via `5df3877`)*
- [x] **STEP 4: Development**
  - [x] Updated `tests/test_bot_entry_repro.py::test_anonymous_public_api_does_not_disclose_reservations` docstring to reflect the anonymous visitor (prospective giver) projection contract and added `my_reserved_quantity == 0` and `my_reservation_status is None` assertions; verified with `pytest tests/test_bot_entry_repro.py` (10 passed), `ruff check`, and `mypy`.
- [x] **STEP 5: Code Cleanup**
  - `ai-tasks/WISHENKA-356/40-code-cleanup.md`
  - Verified `make analyze` (ruff check, ruff format --check, mypy: 307 files clean) and `td-log run test --task WISHENKA-356 -- make test` (2693 passed, 2 skipped, 7 warnings); confirmed timeout markers and no cleanup issues in `tests/test_bot_entry_repro.py`.
- [x] **STEP 6: Observability**
  - `ai-tasks/WISHENKA-356/50-observability.md`
  - Evaluated observability requirements: N/A — test-only change in `tests/test_bot_entry_repro.py` (no production code modified, no new production logging or metrics needed).
- [x] **STEP 7: Technical Debt Analysis**
  - `ai-tasks/WISHENKA-356/60-tech-debt.md`
  - Analyzed `tests/test_bot_entry_repro.py` and WISHENKA-356 diff: no blocking technical debt or missing timeout markers; recorded minor pre-existing test-hygiene observations (module-wide `browser` marker on API-only tests, repeated inline `import httpx`).
- [x] **STEP 8: Dev Docs**
  - Updated `doc/dev/bot-scenarios.md` to replace the stale note about `tests/test_bot_entry_repro.py::test_anonymous_public_api_does_not_disclose_reservations` with the current anonymous public `/view` giver projection verification behavior.
- [x] **COMMIT: Commit Changes**

## Status Legend

- `[ ]` — step not started
- `[/]` — step in progress
- `[x]` — step completed and accepted (acceptance gate passed)

See the `td-roadmap` skill for who writes which mark and when.

## Artifacts

### STEP 1: Requirements

- `ai-tasks/WISHENKA-356/10-requirements.md`

### STEP 2: Architecture

- `ai-tasks/<JIRA-TASK-ID>/20-architecture.md`

### STEP 3: Failing Repro

- Automated red test(s) under `tests/` (or N/A note in roadmap)

### STEP 4: Development

- Source code
- Tests
- Documentation updates

### STEP 5: Code Cleanup

- `ai-tasks/<JIRA-TASK-ID>/40-code-cleanup.md`

### STEP 6: Observability

- `ai-tasks/<JIRA-TASK-ID>/50-observability.md`

### STEP 7: Technical Debt

- `ai-tasks/<JIRA-TASK-ID>/60-tech-debt.md`

### STEP 8: Dev Docs

- `doc/dev/`

### COMMIT

- No artifact recorded here beyond the `[x]` mark above. Branch name and commit hash are reported
  in chat only, never written to this file.
