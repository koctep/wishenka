# Roadmap: WISHENKA-344

## Task Metadata

- **Implementation language**: Python

## Step Status

- [x] **STEP 1: Requirements Gathering and Documentation**
  - `ai-tasks/WISHENKA-344/10-requirements.md`
- [x] **STEP 2: High-Level Architecture Design**
  - `ai-tasks/WISHENKA-344/20-architecture.md`
- [x] **STEP 3: Failing Repro Test**
  - `tests/test_wishenka_344_repro.py`
- [x] **STEP 4: Development**
  - [x] Updated `RepoWishlistOps.add_favorite` (`wishenka/wishlists/repo_ops.py`) to use `get_wishlist_header`, `list_user_memberships_by_wishlist_ids`, and conditional `has_valid_share_access` instead of `get_wishlist`.
  - [x] Extracted `_delete_revoked_share_access` in `wishenka/wishlists/store.py` and updated `WishlistStore._flush_service` to batch `DELETE FROM wl_share_access` by `wishlist_id` using `_chunked_unique_ids` and `_in_clause_params`.
  - [x] Added edge-case tests in `tests/test_wishenka_344_repro.py` for member favorites skipping `wl_share_access` and >500-user chunked revocation; all 18 tests in `tests/test_wishenka_344_repro.py` and `tests/test_favorites_access_control.py` pass, and `make analyze` passes.
- [x] **STEP 5: Code Cleanup**
  - `ai-tasks/WISHENKA-344/40-code-cleanup.md`
- [x] **STEP 6: Observability**
  - `ai-tasks/WISHENKA-344/50-observability.md`
- [x] **STEP 7: Technical Debt Analysis**
  - `ai-tasks/WISHENKA-344/60-tech-debt.md`
- [x] **STEP 8: Dev Docs**
  - `doc/dev/wishlists.md`
- [x] **COMMIT: Commit Changes**

## Status Legend

- `[ ]` — step not started
- `[/]` — step in progress
- `[x]` — step completed and accepted (acceptance gate passed)

See the `td-roadmap` skill for who writes which mark and when.

## Artifacts

### STEP 1: Requirements

- `ai-tasks/WISHENKA-344/10-requirements.md`

### STEP 2: Architecture

- `ai-tasks/WISHENKA-344/20-architecture.md`

### STEP 3: Failing Repro

- Automated red test(s) under `tests/` (or N/A note in roadmap)

### STEP 4: Development

- Source code
- Tests
- Documentation updates

### STEP 5: Code Cleanup

- `ai-tasks/WISHENKA-344/40-code-cleanup.md`

### STEP 6: Observability

- `ai-tasks/WISHENKA-344/50-observability.md`

### STEP 7: Technical Debt

- `ai-tasks/WISHENKA-344/60-tech-debt.md`

### STEP 8: Dev Docs

- `doc/dev/`

### COMMIT

- No artifact recorded here beyond the `[x]` mark above. Branch name and commit hash are reported
  in chat only, never written to this file.
