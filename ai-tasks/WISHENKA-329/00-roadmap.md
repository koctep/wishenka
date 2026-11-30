# Roadmap: WISHENKA-329

## Task Metadata

- **Implementation language**: Python

## Step Status

- [x] **STEP 1: Requirements Gathering and Documentation**
  - `ai-tasks/WISHENKA-329/10-requirements.md`
- [x] **STEP 2: High-Level Architecture Design**
  - `ai-tasks/WISHENKA-329/20-architecture.md`
- [x] **STEP 3: Failing Repro Test**
  - `tests/test_wishenka_329_user_store_busy_config_repro.py`
- [x] **STEP 4: Development**
  - [x] Added configurable `busy_timeout_ms: int = 5000` (with positive non-bool `int` validation) to `UserStore.__init__` in `wishenka/users/store.py` and propagated it to `create_async_engine`, `configure_immediate_transactions`, and `initialize()`.
  - [x] Extracted unified storage error-translation helpers (`_raise_if_busy`, `_raise_storage_error`) in `wishenka/users/store.py` across `_immediate`, `_read`, and `initialize`.
  - [x] Added centralized `install_user_store_busy_handler(app)` (sharing `_install_busy_handler` with `install_inventory_busy_handler`) in `wishenka/web/app.py` and simplified `wishenka/web/routes/auth.py` and `wishenka/web/routes/profile.py` to log route warnings and re-raise `UserStoreBusyError`.
- [x] **STEP 5: Code Cleanup**
  - `ai-tasks/WISHENKA-329/40-code-cleanup.md`
- [x] **STEP 6: Observability**
  - `ai-tasks/WISHENKA-329/50-observability.md`
- [x] **STEP 7: Technical Debt Analysis**
  - `ai-tasks/WISHENKA-329/60-tech-debt.md`
- [x] **STEP 8: Dev Docs**
  - `doc/dev/users.md`
  - `doc/dev/architecture.md`
- [x] **COMMIT: Commit Changes**

## Status Legend

- `[ ]` — step not started
- `[/]` — step in progress
- `[x]` — step completed and accepted (acceptance gate passed)

See the `td-roadmap` skill for who writes which mark and when.

## Artifacts

### STEP 1: Requirements

- `ai-tasks/WISHENKA-329/10-requirements.md`

### STEP 2: Architecture

- `ai-tasks/WISHENKA-329/20-architecture.md`

### STEP 3: Failing Repro

- Automated red test(s) under `tests/` (or N/A note in roadmap)

### STEP 4: Development

- Source code
- Tests
- Documentation updates

### STEP 5: Code Cleanup

- `ai-tasks/WISHENKA-329/40-code-cleanup.md`

### STEP 6: Observability

- `ai-tasks/WISHENKA-329/50-observability.md`

### STEP 7: Technical Debt

- `ai-tasks/WISHENKA-329/60-tech-debt.md`

### STEP 8: Dev Docs

- `doc/dev/`

### COMMIT

- No artifact recorded here beyond the `[x]` mark above. Branch name and commit hash are reported
  in chat only, never written to this file.
