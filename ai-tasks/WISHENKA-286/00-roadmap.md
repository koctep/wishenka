# Roadmap: WISHENKA-286

## Task Metadata

- **Implementation language**: Python

## Step Status

- [x] **STEP 1: Requirements Gathering and Documentation**
  - `ai-tasks/WISHENKA-286/10-requirements.md`
- [x] **STEP 2: High-Level Architecture Design**
  - `ai-tasks/WISHENKA-286/20-architecture.md`
- [x] **STEP 3: Failing Repro Test**
  - Red tests: `tests/test_url_credentials_domain.py` (new)
  - Red test: `tests/test_ssrf_configurable_settings.py::test_ssrf_observability_never_logs_url_credentials`
    (`input_classified` exclusion removed)
- [x] **STEP 4: Development**
  - [x] `extract_domain` uses `urlsplit().hostname` with port validation; `get_rule` and
    `clean_url` no longer fall back to the raw link or `netloc`
  - [x] Added `sanitize_link` (`items/ssrf.py`) and `url_truncated`
    (`items/models.py`, `items/classifier.py`)
  - [x] `fetch_preview` rejects uncleanable links (`invalid_url`) and returns only the sanitized
    URL; `fetch_and_extract` and the web preview event use sanitized values
  - [x] `_assert_no_markers` in `tests/test_url_credentials_domain.py` made case-insensitive
  - [x] `make analyze` clean; `make test`: 2930 passed, 2 skipped, 2 failed
    (reminder_outbox, WISHENKA-372). An earlier run also failed
    `test_wishlist_touch_reorder_browser.py::test_handle_and_feedback_computed_styles` once
    (not reproduced in 5 isolated runs, the whole file, or the second full run)
- [x] **STEP 5: Code Cleanup**
  - `ai-tasks/WISHENKA-286/40-code-cleanup.md`
  - `make analyze` clean; replaced two `getattr` calls in the new test; no production code changes
  - `make test`: 2930 passed, 2 skipped, 2 failed (reminder_outbox, WISHENKA-372)
- [x] **STEP 6: Observability**
  - `ai-tasks/WISHENKA-286/50-observability.md`
  - No code changes: the Step 4 logging is sufficient; no metrics system in the project
  - Targeted tests (`test_url_credentials_domain.py`, `test_ssrf_configurable_settings.py`):
    165 passed; full suite, mypy and ruff not rerun
- [x] **STEP 7: Technical Debt Analysis**
  - `ai-tasks/WISHENKA-286/60-tech-debt.md`
  - No blocker found; follow-ups without tickets: 1 HIGH (credentials can still be saved),
    2 MEDIUM (regex backtracking and input cap; exception text audit)
  - No code changes; tests and linters not rerun; awaiting review
- [x] **STEP 8: Dev Docs**
  - `doc/dev/items.md`: credential handling and known limits (WISHENKA-397..400), `sanitize_link`,
    `url_truncated`, `invalid_url`, event tables, quick add refusal, troubleshooting, new test file
  - No code or test changes; awaiting review
- [x] **COMMIT: Commit Changes**

## Status Legend

- `[ ]` — step not started
- `[/]` — step in progress
- `[x]` — step completed and accepted (acceptance gate passed)

See the `td-roadmap` skill for who writes which mark and when.

## Artifacts

### STEP 1: Requirements

- `ai-tasks/WISHENKA-286/10-requirements.md`

### STEP 2: Architecture

- `ai-tasks/WISHENKA-286/20-architecture.md`

### STEP 3: Failing Repro

- Automated red test(s) under `tests/` (or N/A note in roadmap)

### STEP 4: Development

- Source code
- Tests
- Documentation updates

### STEP 5: Code Cleanup

- `ai-tasks/WISHENKA-286/40-code-cleanup.md`

### STEP 6: Observability

- `ai-tasks/WISHENKA-286/50-observability.md`

### STEP 7: Technical Debt

- `ai-tasks/WISHENKA-286/60-tech-debt.md`

### STEP 8: Dev Docs

- `doc/dev/`

### COMMIT

- No artifact recorded here beyond the `[x]` mark above. Branch name and commit hash are reported
  in chat only, never written to this file.
