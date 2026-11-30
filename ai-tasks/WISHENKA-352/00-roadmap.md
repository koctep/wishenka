# Roadmap: WISHENKA-352

## Task Metadata

- **Implementation language**: Python

## Step Status

- [x] **STEP 1: Requirements Gathering and Documentation**
  - Artifact created: `ai-tasks/WISHENKA-352/10-requirements.md`
  - Verified on `HEAD` (`376b70b`): `tests/test_preview_resource_reuse.py` passes (47/47), and `test_concurrent_responses_do_not_share_cookies` passes 5/5 consecutive runs; the `b004048` failure was resolved in commit `5df3877`.
- [x] **STEP 2: High-Level Architecture Design**
  - `ai-tasks/WISHENKA-352/20-architecture.md` — documented `RejectCookies`/`UrlMetadataService._fetch_html` isolation and `5df3877` test barrier removal
- [x] **STEP 3: Failing Repro Test**
  - [x] *N/A — already fixed on HEAD in `5df3877`; verified `test_concurrent_responses_do_not_share_cookies` passes 5/5*
- [x] **STEP 4: Development**
  - [x] *N/A — verification-only (`tests/test_preview_resource_reuse.py` 47/47 passed)*
- [x] **STEP 5: Code Cleanup**
  - `ai-tasks/WISHENKA-352/40-code-cleanup.md` — N/A cleanup (no code changes); `make analyze` (`310` files) and `tests/test_preview_resource_reuse.py` (`47 passed`) verified
- [x] **STEP 6: Observability**
  - `ai-tasks/WISHENKA-352/50-observability.md` — N/A (verification-only task; no code changes)
- [x] **STEP 7: Technical Debt Analysis**
  - `ai-tasks/WISHENKA-352/60-tech-debt.md` — 0 blockers; 1 Low/NON-BLOCKER test-cleanup note
- [x] **STEP 8: Dev Docs**
  - *N/A — verification-only task (already resolved in `5df3877`, no code/test changes); `doc/dev/items.md` already documents `UrlMetadataService` (`CookieJar(policy=RejectCookies())`) and `tests/test_preview_resource_reuse.py`*
- [x] **COMMIT: Commit Changes**

## Status Legend

- `[ ]` — step not started
- `[/]` — step in progress
- `[x]` — step completed and accepted (acceptance gate passed)

See the `td-roadmap` skill for who writes which mark and when.

## Artifacts

### STEP 1: Requirements

- `ai-tasks/WISHENKA-352/10-requirements.md`

### STEP 2: Architecture

- `ai-tasks/WISHENKA-352/20-architecture.md`

### STEP 3: Failing Repro

- Automated red test(s) under `tests/` (or N/A note in roadmap)

### STEP 4: Development

- Source code
- Tests
- Documentation updates

### STEP 5: Code Cleanup

- `ai-tasks/WISHENKA-352/40-code-cleanup.md`

### STEP 6: Observability

- `ai-tasks/WISHENKA-352/50-observability.md`

### STEP 7: Technical Debt

- `ai-tasks/WISHENKA-352/60-tech-debt.md`

### STEP 8: Dev Docs

- `doc/dev/`

### COMMIT

- No artifact recorded here beyond the `[x]` mark above. Branch name and commit hash are reported
  in chat only, never written to this file.
