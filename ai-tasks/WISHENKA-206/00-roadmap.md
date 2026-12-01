# Roadmap: WISHENKA-206

## Task Metadata

- **Implementation language**: JavaScript, Python

## Step Status

- [x] **STEP 1: Requirements Gathering and Documentation**
  - [x] `ai-tasks/WISHENKA-206/00-roadmap.md`
  - [x] `ai-tasks/WISHENKA-206/10-requirements.md`
- [x] **STEP 2: High-Level Architecture Design**
  - [x] `ai-tasks/WISHENKA-206/20-architecture.md`
  - Decision: delete the JS fallback literals; the catalog via `data-i18n-*` is the only source
  - Step 3 plan: red browser test (missing attribute) and red static test (no catalog copies)
  - Boundary: the `i18nAttr` helper stays in WISHENKA-207
  - Awaiting acceptance gate
- [x] **STEP 3: Failing Repro Test**
  - Red behaviour tests (4): `tests/test_receipt_modal_browser.py::test_missing_*`
  - Red static test (3 cases):
    `tests/test_receipt_static_script.py::test_scripts_keep_no_copy_of_catalog_messages`
  - Regression, green before the fix (8 cases, `en`/`ru`):
    `tests/test_receipt_modal_browser.py::test_*_is_localized`
  - Expected texts: `tests/receipt_ui_support.py` (`LOCALIZED_MESSAGES`)
  - Stale-order red test: sentinel in `#list-notice`, value read at `pagehide` (reviewer note)
  - Timeouts: module `pytestmark` (45 s browser, 30 s static)
  - Targeted run of both modules: 7 failed (the intended red), 28 passed
  - No production code changed; awaiting review
- [x] **STEP 4: Development**
  - [x] Removed the JS fallback literals in `receipt.js`, `wishlist.js` and `app.js`; each place
    reads its `data-i18n-*` attribute with `?? ''`
  - [x] Targeted run of both receipt modules: 35 passed (the 7 red tests are green, tests unchanged)
  - Step 8 note: `doc/dev/reservations.md` also mentions the English fallback, besides
    `miniapp.md` and `gift-receipt.md`
  - [x] `make analyze`: passed (Ruff, format check, Mypy)
  - [x] `make test`, second run: 2864 passed, 2 skipped, 2 failed (pre-existing
    `reminder_outbox` cases, WISHENKA-372; both also fail on an export of HEAD)
  - First run also failed once in
    `tests/test_personal_settings_browser.py::test_locale_selection_persists_after_reload`
    (`document.documentElement` was null during reload); not reproduced in the second run or in
    8 isolated runs
  - Awaiting review
- [x] **STEP 5: Code Cleanup**
  - [x] `ai-tasks/WISHENKA-206/40-code-cleanup.md`
  - [x] `make analyze`: passed (Ruff, format check, Mypy); `node --check` on the three scripts
  - [x] No code changes needed
  - [x] `make test`, one run: 2864 passed, 2 skipped, 2 failed (baseline, WISHENKA-372)
  - Step 7 candidate: `_stale_reorder` repeats setup of an existing stale-reorder test
  - Awaiting review
- [x] **STEP 6: Observability**
  - [x] `ai-tasks/WISHENKA-206/50-observability.md`
  - [x] No code changes needed: no new logs or metrics (reasons in the artifact)
  - [x] Targeted run of the i18n, receipt and SSR i18n modules: 79 passed
  - Awaiting review
- [x] **STEP 7: Technical Debt Analysis**
  - [x] `ai-tasks/WISHENKA-206/60-tech-debt.md`
  - No blockers found; four low follow-ups have no ticket yet, `i18nAttr` stays in WISHENKA-207
  - Analysis only: no code or test changes, tests not rerun
  - Awaiting review
- [x] **STEP 8: Dev Docs**
  - [x] `doc/dev/miniapp.md`, `doc/dev/gift-receipt.md`, `doc/dev/reservations.md`: English
    fallback mentions removed
  - [x] `doc/dev/i18n.md`: "no fallback copies in JS" rule and troubleshooting entry
  - [x] `doc/dev/testing.md`, `gift-receipt.md`, `miniapp.md`: new tests and module test counts
  - No code or test changes; tests collected only (35 in the two receipt modules), not run
  - Awaiting review
- [x] **COMMIT: Commit Changes**

## Status Legend

- `[ ]` — step not started
- `[/]` — step in progress
- `[x]` — step completed and accepted (acceptance gate passed)

See the `td-roadmap` skill for who writes which mark and when.

## Artifacts

### STEP 1: Requirements

- `ai-tasks/WISHENKA-206/10-requirements.md`

### STEP 2: Architecture

- `ai-tasks/WISHENKA-206/20-architecture.md`

### STEP 3: Failing Repro

- Automated red test(s) under `tests/` (or N/A note in roadmap)

### STEP 4: Development

- Source code
- Tests
- Documentation updates

### STEP 5: Code Cleanup

- `ai-tasks/WISHENKA-206/40-code-cleanup.md`

### STEP 6: Observability

- `ai-tasks/WISHENKA-206/50-observability.md`

### STEP 7: Technical Debt

- `ai-tasks/WISHENKA-206/60-tech-debt.md`

### STEP 8: Dev Docs

- `doc/dev/`

### COMMIT

- No artifact recorded here beyond the `[x]` mark above. Branch name and commit hash are reported
  in chat only, never written to this file.
