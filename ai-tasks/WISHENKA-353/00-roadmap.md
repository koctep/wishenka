# Roadmap: WISHENKA-353

## Task Metadata

- **Implementation language**: Python

## Step Status

- [x] **STEP 1: Requirements Gathering and Documentation**
  - `ai-tasks/WISHENKA-353/10-requirements.md`
- [x] **STEP 2: High-Level Architecture Design**
  - `ai-tasks/WISHENKA-353/20-architecture.md`
- [x] **STEP 3: Failing Repro Test**
  - `tests/test_wishenka_353_history_share_batch_repro.py`
- [x] **STEP 4: Development**
  - [x] Added `WishlistRepository.list_share_access_tokens_by_wishlist_ids` in `wishenka/wishlists/repository.py` using `_chunked_unique_ids` and `_in_clause_params`, returning `{}` on empty input.
  - [x] Updated `RepoWishlistOps.get_history` in `wishenka/wishlists/repo_ops.py` to batch-fetch `wl_share_access` tokens once for non-deleted, non-owner, non-member wishlists and evaluate `WishlistAccessPolicy.can_view_history` in original visit order.
  - [x] Verified `tests/test_wishenka_353_history_share_batch_repro.py`, `tests/test_wishenka_325_history_batch_repro.py`, `tests/test_history_access_control.py` (21 passed) and `make analyze` (Ruff + Mypy clean).
- [x] **STEP 5: Code Cleanup**
  - `ai-tasks/WISHENKA-353/40-code-cleanup.md`
- [x] **STEP 6: Observability**
  - `ai-tasks/WISHENKA-353/50-observability.md`
- [x] **STEP 7: Technical Debt Analysis**
  - `ai-tasks/WISHENKA-353/60-tech-debt.md`
- [x] **STEP 8: Dev Docs**
  - Updated `doc/dev/wishlists.md` (history batching diagram, opening-history flow, `WishlistRepository.list_share_access_tokens_by_wishlist_ids` API reference, `wishlist_repo_batch_read` observability table, troubleshooting, and `WISHENKA-353` test coverage).
- [x] **COMMIT: Commit Changes**

## Status Legend

- `[ ]` — step not started
- `[/]` — step in progress
- `[x]` — step completed and accepted (acceptance gate passed)

See the `td-roadmap` skill for who writes which mark and when.

## Artifacts

### STEP 1: Requirements

- `ai-tasks/WISHENKA-353/10-requirements.md`

### STEP 2: Architecture

- `ai-tasks/WISHENKA-353/20-architecture.md`

### STEP 3: Failing Repro

- Automated red test(s) under `tests/` (or N/A note in roadmap)

### STEP 4: Development

- Source code
- Tests
- Documentation updates

### STEP 5: Code Cleanup

- `ai-tasks/WISHENKA-353/40-code-cleanup.md`

### STEP 6: Observability

- `ai-tasks/WISHENKA-353/50-observability.md`

### STEP 7: Technical Debt

- `ai-tasks/WISHENKA-353/60-tech-debt.md`

### STEP 8: Dev Docs

- `doc/dev/`

### COMMIT

- No artifact recorded here beyond the `[x]` mark above. Branch name and commit hash are reported
  in chat only, never written to this file.
