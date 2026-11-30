# Roadmap: WISHENKA-347

## Task Metadata

- **Implementation language**: Python

## Step Status

- [x] **STEP 1: Requirements Gathering and Documentation**
  - [ ] `ai-tasks/WISHENKA-347/10-requirements.md`
- [x] **STEP 2: High-Level Architecture Design**
  - [ ] `ai-tasks/WISHENKA-347/20-architecture.md`
- [x] **STEP 3: Failing Repro Test**
  - [ ] N/A — no behavioral change (pure unit test coverage addition for existing `WishlistService` methods per `20-architecture.md`)
- [x] **STEP 4: Development**
  - [x] Added direct `WishlistService` unit tests (`record_view`, `get_history`, `remove_member` history revocation, and `WishlistService.in_memory()` fail-closed checks) in `tests/test_history_access_control.py`
- [x] **STEP 5: Code Cleanup**
  - [ ] `ai-tasks/WISHENKA-347/40-code-cleanup.md`
- [x] **STEP 6: Observability**
  - [ ] `ai-tasks/WISHENKA-347/50-observability.md`
- [x] **STEP 7: Technical Debt Analysis**
  - [ ] `ai-tasks/WISHENKA-347/60-tech-debt.md`
- [x] **STEP 8: Dev Docs**
  - [x] `doc/dev/wishlists.md` — documented direct `WishlistService` viewing history unit test coverage in `tests/test_history_access_control.py` (`record_view`, `get_history`, `remove_member`, `WishlistService.in_memory()`); `doc/dev/testing.md` N/A (covers browser UI & parallel test runner only)
- [x] **COMMIT: Commit Changes**

## Status Legend

- `[ ]` — step not started
- `[/]` — step in progress
- `[x]` — step completed and accepted (acceptance gate passed)

See the `td-roadmap` skill for who writes which mark and when.

## Artifacts

### STEP 1: Requirements

- `ai-tasks/WISHENKA-347/10-requirements.md`

### STEP 2: Architecture

- `ai-tasks/WISHENKA-347/20-architecture.md`

### STEP 3: Failing Repro

- Automated red test(s) under `tests/` (or N/A note in roadmap)

### STEP 4: Development

- Source code
- Tests
- Documentation updates

### STEP 5: Code Cleanup

- `ai-tasks/WISHENKA-347/40-code-cleanup.md`

### STEP 6: Observability

- `ai-tasks/WISHENKA-347/50-observability.md`

### STEP 7: Technical Debt

- `ai-tasks/WISHENKA-347/60-tech-debt.md`

### STEP 8: Dev Docs

- `doc/dev/`

### COMMIT

- No artifact recorded here beyond the `[x]` mark above. Branch name and commit hash are reported
  in chat only, never written to this file.
