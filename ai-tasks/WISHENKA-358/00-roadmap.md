# Roadmap: WISHENKA-358

## Task Metadata

- **Implementation language**: Python

## Step Status

- [x] **STEP 1: Requirements Gathering and Documentation**
  - `ai-tasks/WISHENKA-358/10-requirements.md`
- [x] **STEP 2: High-Level Architecture Design**
  - `ai-tasks/WISHENKA-358/20-architecture.md`
- [x] **STEP 3: Failing Repro Test**
  - [ ] `tests/test_preview_resource_reuse.py::test_concurrent_responses_do_not_share_cookies`
- [x] **STEP 4: Development**
  - [x] Use a read-only repository for preview authorization.
  - [x] Verify concurrent requests, access denials, and unchanged item state.
  - [x] Focused tests pass; full suite has only the WISHENKA-372 baseline failures.
- [x] **STEP 5: Code Cleanup**
  - `ai-tasks/WISHENKA-358/40-code-cleanup.md`
- [x] **STEP 6: Observability**
  - `ai-tasks/WISHENKA-358/50-observability.md`
- [x] **STEP 7: Technical Debt Analysis**
  - `ai-tasks/WISHENKA-358/60-tech-debt.md`
- [x] **STEP 8: Dev Docs**
  - `doc/dev/items.md` — preview read transaction, concurrency, and troubleshooting
- [x] **COMMIT: Commit Changes**

## Status Legend

- `[ ]` — step not started
- `[/]` — step in progress
- `[x]` — step completed and accepted (acceptance gate passed)

See the `td-roadmap` skill for who writes which mark and when.

## Artifacts

### STEP 1: Requirements

- `ai-tasks/WISHENKA-358/10-requirements.md`

### STEP 2: Architecture

- `ai-tasks/WISHENKA-358/20-architecture.md`

### STEP 3: Failing Repro

- Automated red test(s) under `tests/` (or N/A note in roadmap)

### STEP 4: Development

- Source code
- Tests
- Documentation updates

### STEP 5: Code Cleanup

- `ai-tasks/WISHENKA-358/40-code-cleanup.md`

### STEP 6: Observability

- `ai-tasks/WISHENKA-358/50-observability.md`

### STEP 7: Technical Debt

- `ai-tasks/WISHENKA-358/60-tech-debt.md`

### STEP 8: Dev Docs

- `doc/dev/`

### COMMIT

- No artifact recorded here beyond the `[x]` mark above. Branch name and commit hash are reported
  in chat only, never written to this file.
