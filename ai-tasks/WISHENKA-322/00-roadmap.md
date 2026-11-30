# Roadmap: WISHENKA-322

## Task Metadata

- **Implementation language**: Python and JavaScript

## Step Status

- [x] **STEP 1: Requirements Gathering and Documentation**
  - [ ] `ai-tasks/WISHENKA-322/10-requirements.md`
- [x] **STEP 2: High-Level Architecture Design**
  - [ ] `ai-tasks/WISHENKA-322/20-architecture.md`
- [x] **STEP 3: Failing Repro Test**
  - [ ] `tests/test_wishenka_322_repro.py`
  - [ ] `tests/test_wishlist_create_form_browser.py` — committed response lost, then retried
- [x] **STEP 4: Development**
  - [x] Create and replay results in one actor-scoped transaction.
  - [x] Retain the form key across retries and reset it on changes.
  - [x] Cover replay, conflict, isolation, concurrency, expiry, rollback, and browser retry.
- [x] **STEP 5: Code Cleanup**
  - [ ] `ai-tasks/WISHENKA-322/40-code-cleanup.md`
- [x] **STEP 6: Observability**
  - [ ] `ai-tasks/WISHENKA-322/50-observability.md`
- [x] **STEP 7: Technical Debt Analysis**
  - [ ] `ai-tasks/WISHENKA-322/60-tech-debt.md`
- [x] **STEP 8: Dev Docs**
  - [ ] `doc/dev/idempotency.md`
  - [ ] `doc/dev/wishlists.md`
  - [ ] `doc/dev/miniapp.md`
- [x] **COMMIT: Commit Changes**

## Status Legend

- `[ ]` — step not started
- `[/]` — step in progress
- `[x]` — step completed and accepted (acceptance gate passed)

See the `td-roadmap` skill for who writes which mark and when.

## Artifacts

### STEP 1: Requirements

- `ai-tasks/WISHENKA-322/10-requirements.md`

### STEP 2: Architecture

- `ai-tasks/WISHENKA-322/20-architecture.md`

### STEP 3: Failing Repro

- Automated red test(s) under `tests/` (or N/A note in roadmap)

### STEP 4: Development

- Source code
- Tests
- Documentation updates

### STEP 5: Code Cleanup

- `ai-tasks/WISHENKA-322/40-code-cleanup.md`

### STEP 6: Observability

- `ai-tasks/WISHENKA-322/50-observability.md`

### STEP 7: Technical Debt

- `ai-tasks/WISHENKA-322/60-tech-debt.md`

### STEP 8: Dev Docs

- `doc/dev/`

### COMMIT

- No artifact recorded here beyond the `[x]` mark above. Branch name and commit hash are reported
  in chat only, never written to this file.
