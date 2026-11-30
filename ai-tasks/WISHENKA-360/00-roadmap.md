# Roadmap: WISHENKA-360

## Task Metadata

- **Implementation language**: Python

## Step Status

- [x] **STEP 1: Requirements Gathering and Documentation**
  - `ai-tasks/WISHENKA-360/00-roadmap.md`
  - `ai-tasks/WISHENKA-360/10-requirements.md`
- [x] **STEP 2: High-Level Architecture Design**
  - `ai-tasks/WISHENKA-360/20-architecture.md`
- [x] **STEP 3: Failing Repro Test**
  - `tests/test_browser_prerequisites.py::test_extract_https_script_srcs_handles_attributes_before_src`
- [x] **STEP 4: Development**
  - [x] Implemented `_HttpsScriptParser` and `_extract_https_script_srcs` in `tests/test_browser_prerequisites.py`, updated `test_browser_cdp_urls_match_base_template` to use `_extract_https_script_srcs`, and removed `# type: ignore[name-defined]  # noqa: F821` from `test_extract_https_script_srcs_handles_attributes_before_src` (49/49 pytest, ruff, mypy pass).
- [x] **STEP 5: Code Cleanup**
  - `ai-tasks/WISHENKA-360/40-code-cleanup.md`
- [x] **STEP 6: Observability**
  - `ai-tasks/WISHENKA-360/50-observability.md`
- [x] **STEP 7: Technical Debt Analysis**
  - `ai-tasks/WISHENKA-360/60-tech-debt.md`
- [x] **STEP 8: Dev Docs**
  - `N/A` — `doc/dev/testing.md` already documents `tests/test_browser_prerequisites.py::test_browser_cdp_urls_match_base_template` at the contract level (without coupling to its internal HTML parsing implementation); `_HttpsScriptParser` and `_extract_https_script_srcs` are private test helpers in `tests/test_browser_prerequisites.py`, and no product code, architecture, configuration, or public test workflow changed.
- [x] **COMMIT: Commit Changes**

## Status Legend

- `[ ]` — step not started
- `[/]` — step in progress
- `[x]` — step completed and accepted (acceptance gate passed)

See the `td-roadmap` skill for who writes which mark and when.

## Artifacts

### STEP 1: Requirements

- `ai-tasks/WISHENKA-360/10-requirements.md`

### STEP 2: Architecture

- `ai-tasks/WISHENKA-360/20-architecture.md`

### STEP 3: Failing Repro

- Automated red test(s) under `tests/` (or N/A note in roadmap)

### STEP 4: Development

- Source code
- Tests
- Documentation updates

### STEP 5: Code Cleanup

- `ai-tasks/WISHENKA-360/40-code-cleanup.md`

### STEP 6: Observability

- `ai-tasks/WISHENKA-360/50-observability.md`

### STEP 7: Technical Debt

- `ai-tasks/WISHENKA-360/60-tech-debt.md`

### STEP 8: Dev Docs

- `doc/dev/`

### COMMIT

- No artifact recorded here beyond the `[x]` mark above. Branch name and commit hash are reported
  in chat only, never written to this file.
