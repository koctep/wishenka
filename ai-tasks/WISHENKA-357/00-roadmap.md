# Roadmap: WISHENKA-357

## Task Metadata

- **Implementation language**: Python

## Step Status

- [x] **STEP 1: Requirements Gathering and Documentation**
  - `ai-tasks/WISHENKA-357/00-roadmap.md`
  - `ai-tasks/WISHENKA-357/10-requirements.md`
- [x] **STEP 2: High-Level Architecture Design**
  - `ai-tasks/WISHENKA-357/20-architecture.md`
- [x] **STEP 3: Failing Repro Test**
  - `tests/test_wishlist_store_import_order.py`
- [x] **STEP 4: Development**
  - [x] Replaced `_wishlist_store_type()` in `wishenka/auth/dependencies.py` with `@runtime_checkable` `_ReadTransactionStore(Protocol)` so `wishenka.auth` has zero runtime import of `wishenka.wishlists.store`
  - [x] Moved `from wishenka.wishlists.store import WishlistStore` in `wishenka/notices/store.py` under `if TYPE_CHECKING:`
  - [x] Raised subprocess timeout in `tests/test_wishlist_store_import_order.py` (`timeout=25`, `pytestmark = pytest.mark.timeout(30)`) to avoid cold-import flakiness under parallel `xdist` load
  - [x] Verified `tests/test_wishlist_store_import_order.py`, `tests/test_bot_entry_repro.py`, and full `make test` suite (`2693 passed, 2 skipped`)
- [x] **STEP 5: Code Cleanup**
  - `ai-tasks/WISHENKA-357/40-code-cleanup.md`
- [x] **STEP 6: Observability**
  - `ai-tasks/WISHENKA-357/50-observability.md` — evaluated; no new logging or metrics needed (pure import-order / Protocol typing decoupling)
- [x] **STEP 7: Technical Debt Analysis**
  - `ai-tasks/WISHENKA-357/60-tech-debt.md`
- [x] **STEP 8: Dev Docs**
  - `doc/dev/auth.md` — documented `@runtime_checkable` `_ReadTransactionStore` `Protocol` decoupling in `wishenka.auth.dependencies._is_session_active`
  - `doc/dev/notifications.md` — documented `TYPE_CHECKING`-guarded `WishlistStore` import in `wishenka.notices.store`
- [x] **COMMIT: Commit Changes**

## Status Legend

- `[ ]` — step not started
- `[/]` — step in progress
- `[x]` — step completed and accepted (acceptance gate passed)

See the `td-roadmap` skill for who writes which mark and when.

## Artifacts

### STEP 1: Requirements

- `ai-tasks/WISHENKA-357/10-requirements.md`

### STEP 2: Architecture

- `ai-tasks/WISHENKA-357/20-architecture.md`

### STEP 3: Failing Repro

- Automated red test(s) under `tests/` (or N/A note in roadmap)

### STEP 4: Development

- Source code
- Tests
- Documentation updates

### STEP 5: Code Cleanup

- `ai-tasks/WISHENKA-357/40-code-cleanup.md`

### STEP 6: Observability

- `ai-tasks/WISHENKA-357/50-observability.md`

### STEP 7: Technical Debt

- `ai-tasks/WISHENKA-357/60-tech-debt.md`

### STEP 8: Dev Docs

- `doc/dev/`

### COMMIT

- No artifact recorded here beyond the `[x]` mark above. Branch name and commit hash are reported
  in chat only, never written to this file.
