# Roadmap: WISHENKA-203

## Task Metadata

- **Implementation language**: JavaScript, Python

## Step Status

- [x] **STEP 1: Requirements Gathering and Documentation**
  - [x] `ai-tasks/WISHENKA-203/10-requirements.md`
- [x] **STEP 2: High-Level Architecture Design**
  - [x] `ai-tasks/WISHENKA-203/20-architecture.md`
- [x] **STEP 3: Failing Repro Test**
  - [x] `tests/test_deleted_wishlists_browser.py`
- [x] **STEP 4: Development**
  - [x] Added `miniapp.deleted.load_failed`, `miniapp.deleted.retry`, and `miniapp.deleted.retrying` to `wishenka/i18n/catalog.py` (`en`/`ru`) and updated `tests/test_wishlist_deleted_restore.py` contract keys.
  - [x] Replaced silent `.catch(() => [])` in `wishenka/web/static/miniapp.js` with `loadDeletedWishlists()` (`{ok, items | error}`), added `count == null` support in `renderSectionHeader`, extracted `deletedWishlistCard` and `renderDeletedSectionContent` with `.deleted-section--error`, `.deleted-error[role="alert"]`, `.deleted-retry` (`pending`), and `homeRenderToken` guard.
  - [x] Added dedicated `.deleted-section`, `.deleted-section--error`, `.deleted-wishlist-card`, `.deleted-error`, `#app button.deleted-retry`, and `#app button.wishlist-card-restore` styles in `wishenka/web/static/miniapp.css`.
  - [x] Verified `tests/test_deleted_wishlists_browser.py`, `tests/test_wishlist_delete_browser.py`, `tests/test_wishlist_deleted_restore.py`, `make analyze`, and `node --check wishenka/web/static/miniapp.js`.
- [x] **STEP 5: Code Cleanup**
  - [x] `ai-tasks/WISHENKA-203/40-code-cleanup.md`
  - [x] Verified `make analyze`, `node --check wishenka/web/static/miniapp.js`, line lengths <= 100, and `pytest tests/test_deleted_wishlists_browser.py tests/test_wishlist_deleted_restore.py` (16 passed).
- [x] **STEP 6: Observability**
  - [x] `ai-tasks/WISHENKA-203/50-observability.md` — documented existing structured backend logging (`wishenka/web/routes/wishlists.py`) and Mini App UI error surfacing (`wishenka/web/static/miniapp.js`); no production code changes required.
- [x] **STEP 7: Technical Debt Analysis**
  - [x] `ai-tasks/WISHENKA-203/60-tech-debt.md`
- [x] **STEP 8: Dev Docs**
  - [x] `doc/dev/miniapp.md` — deleted-section load, error, retry and restore behaviour, styles,
    troubleshooting and known limits; removed the stale `.catch(() => [])` and non-empty-only text.
  - [x] `doc/dev/testing.md` — `tests/test_deleted_wishlists_browser.py` coverage and run command.
- [x] **COMMIT: Commit Changes**

## Status Legend

- `[ ]` — step not started
- `[/]` — step in progress
- `[x]` — step completed and accepted (acceptance gate passed)

See the `td-roadmap` skill for who writes which mark and when.

## Artifacts

### STEP 1: Requirements

- `ai-tasks/WISHENKA-203/10-requirements.md`

### STEP 2: Architecture

- `ai-tasks/WISHENKA-203/20-architecture.md`

### STEP 3: Failing Repro

- Automated red test(s) under `tests/` (or N/A note in roadmap)

### STEP 4: Development

- Source code
- Tests
- Documentation updates

### STEP 5: Code Cleanup

- `ai-tasks/WISHENKA-203/40-code-cleanup.md`

### STEP 6: Observability

- `ai-tasks/WISHENKA-203/50-observability.md`

### STEP 7: Technical Debt

- `ai-tasks/WISHENKA-203/60-tech-debt.md`

### STEP 8: Dev Docs

- `doc/dev/`

### COMMIT

- No artifact recorded here beyond the `[x]` mark above. Branch name and commit hash are reported
  in chat only, never written to this file.
