# Roadmap: WISHENKA-104

## Task Metadata

- **Implementation language**: Python, JavaScript

## Step Status

- [x] **STEP 1: Requirements Gathering and Documentation**
  - `ai-tasks/WISHENKA-104/00-roadmap.md`
  - `ai-tasks/WISHENKA-104/10-requirements.md`
- [x] **STEP 2: High-Level Architecture Design**
  - `ai-tasks/WISHENKA-104/20-architecture.md`
- [x] **STEP 3: Failing Repro Test**
  - `tests/test_wishenka_104_csp_oob_repro.py`
- [x] **STEP 4: Development**
  - [x] Iteration 1: Extracted `wishenka/web/templates/partials/item_quick_add_input.html` and `wishenka/web/templates/partials/item_oob_resets.html`, updated `wishenka/web/templates/partials/item_quick_add.html` to include `item_quick_add_input.html`, and refactored `wishenka/web/routes/items_ui.py` (`_render_created_item_response`, `edit_item_ui`, `archive_item_ui`, `restore_item_ui`) to use `_render_item_oob_resets()` without hardcoded OOB HTML literals.
  - [x] Iteration 2: Added `triggerHaptic(kind)` (`Telegram.WebApp.HapticFeedback` guarded by `isVersionAtLeast('6.1')`) and `trackQuickAddViewport()` (`window.visualViewport` -> `--quick-add-keyboard-offset`) to `wishenka/web/static/app.js`, and updated `.quick-add-container` and `main:has(#quick-add-bar)` in `wishenka/web/static/miniapp.css` to use `var(--quick-add-keyboard-offset, 0px)`.
  - [x] Iteration 3: Fixed formatting and mypy typing in `wishenka/web/routes/items_ui.py` and `tests/test_wishenka_104_csp_oob_repro.py`; verified `make analyze` and targeted CSP/OOB repro tests pass.
- [x] **STEP 5: Code Cleanup**
  - `ai-tasks/WISHENKA-104/40-code-cleanup.md`
  - Wrapped `main:has(#quick-add-bar)` `padding-bottom` in `wishenka/web/static/miniapp.css` to <= 100 chars; verified `make analyze`, `node --check`, and `tests/test_wishenka_104_csp_oob_repro.py`.
- [x] **STEP 6: Observability**
  - `ai-tasks/WISHENKA-104/50-observability.md`
- [x] **STEP 7: Technical Debt Analysis**
  - `ai-tasks/WISHENKA-104/60-tech-debt.md`
- [x] **STEP 8: Dev Docs**
  - `doc/dev/items.md`
  - `doc/dev/miniapp.md`
- [x] **COMMIT: Commit Changes**

## Status Legend

- `[ ]` — step not started
- `[/]` — step in progress
- `[x]` — step completed and accepted (acceptance gate passed)

See the `td-roadmap` skill for who writes which mark and when.

## Artifacts

### STEP 1: Requirements

- `ai-tasks/WISHENKA-104/10-requirements.md`

### STEP 2: Architecture

- `ai-tasks/WISHENKA-104/20-architecture.md`

### STEP 3: Failing Repro

- Automated red test(s) under `tests/` (or N/A note in roadmap)

### STEP 4: Development

- Source code
- Tests
- Documentation updates

### STEP 5: Code Cleanup

- `ai-tasks/WISHENKA-104/40-code-cleanup.md`

### STEP 6: Observability

- `ai-tasks/WISHENKA-104/50-observability.md`

### STEP 7: Technical Debt

- `ai-tasks/WISHENKA-104/60-tech-debt.md`

### STEP 8: Dev Docs

- `doc/dev/`

### COMMIT

- No artifact recorded here beyond the `[x]` mark above. Branch name and commit hash are reported
  in chat only, never written to this file.
