# Roadmap: WISHENKA-297

## Task Metadata

- **Implementation language**: Python

## Step Status

- [x] **STEP 1: Requirements Gathering and Documentation**
  - `ai-tasks/WISHENKA-297/00-roadmap.md`
  - `ai-tasks/WISHENKA-297/10-requirements.md`
- [x] **STEP 2: High-Level Architecture Design**
  - `ai-tasks/WISHENKA-297/20-architecture.md`
- [x] **STEP 3: Failing Repro Test**
  - `tests/test_browser_nonroot_provisioning.py`
- [x] **STEP 4: Development**
  - [x] Added `managed_cache_dir(env)` and managed cache candidate discovery with `WISHENKA_CHROMIUM_BIN` -> `PATH` -> managed cache precedence in `tests/browser_support.py`.
  - [x] Created stdlib-only `tests/browser_provision.py` (`platform_tag`, `provision_chromium`, safe zip extraction, `--version` verification, idempotency, and CLI).
  - [x] Updated `Makefile` `deps-browser` recipe to use `apt-get` only when root or `sudo -n true` succeeds on Debian, otherwise `$(PYTHON) -m tests.browser_provision`.
- [x] **STEP 5: Code Cleanup**
  - `ai-tasks/WISHENKA-297/40-code-cleanup.md`
- [x] **STEP 6: Observability**
  - `ai-tasks/WISHENKA-297/50-observability.md`
- [x] **STEP 7: Technical Debt Analysis**
  - `ai-tasks/WISHENKA-297/60-tech-debt.md`
- [x] **STEP 8: Dev Docs**
  - `doc/dev/testing.md`
  - `doc/dev/infrastructure.md`
- [x] **COMMIT: Commit Changes**

## Status Legend

- `[ ]` — step not started
- `[/]` — step in progress
- `[x]` — step completed and accepted (acceptance gate passed)

See the `td-roadmap` skill for who writes which mark and when.

## Artifacts

### STEP 1: Requirements

- `ai-tasks/WISHENKA-297/10-requirements.md`

### STEP 2: Architecture

- `ai-tasks/WISHENKA-297/20-architecture.md`

### STEP 3: Failing Repro

- Automated red test(s) under `tests/` (or N/A note in roadmap)

### STEP 4: Development

- Source code
- Tests
- Documentation updates

### STEP 5: Code Cleanup

- `ai-tasks/WISHENKA-297/40-code-cleanup.md`

### STEP 6: Observability

- `ai-tasks/WISHENKA-297/50-observability.md`

### STEP 7: Technical Debt

- `ai-tasks/WISHENKA-297/60-tech-debt.md`

### STEP 8: Dev Docs

- `doc/dev/`

### COMMIT

- No artifact recorded here beyond the `[x]` mark above. Branch name and commit hash are reported
  in chat only, never written to this file.
