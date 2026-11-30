# Roadmap: WISHENKA-351

## Task Metadata

- **Implementation language**: Python

## Step Status

- [x] **STEP 1: Requirements Gathering and Documentation**
  - `ai-tasks/WISHENKA-351/10-requirements.md`
- [x] **STEP 2: High-Level Architecture Design**
  - `ai-tasks/WISHENKA-351/20-architecture.md`
- [x] **STEP 3: Failing Repro Test**
  - [ ] N/A — no behavioral change (`20-architecture.md`)
- [x] **STEP 4: Development**
  - [x] Moved `user_exists` check before `WishlistAccessPolicy.can_view_history` in `RepoWishlistOps.record_view` (`wishenka/wishlists/repo_ops.py`) so missing-user view-history skips emit `view_history_user_missing` instead of `view_history_access_denied` when `wl_share_access` is absent.
  - [x] Strengthened `test_rejects_wishlist_user_links_for_nonexistent_user` and added `test_share_page_returns_200_and_skips_history_for_missing_user` in `tests/test_wishenka_75_user_fk_cascade.py` (with module-level `pytestmark = pytest.mark.timeout(30)`), asserting `view_history_user_missing` warning log (`wishlist_id`, `user_id`), zero `wl_view_history` rows, and HTTP 200 on `GET /share/{public_token}`.
- [x] **STEP 5: Code Cleanup**
  - `ai-tasks/WISHENKA-351/40-code-cleanup.md`
- [x] **STEP 6: Observability**
  - `ai-tasks/WISHENKA-351/50-observability.md`
- [x] **STEP 7: Technical Debt Analysis**
  - `ai-tasks/WISHENKA-351/60-tech-debt.md`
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

- `ai-tasks/WISHENKA-351/10-requirements.md`

### STEP 2: Architecture

- `ai-tasks/WISHENKA-351/20-architecture.md`

### STEP 3: Failing Repro

- Automated red test(s) under `tests/` (or N/A note in roadmap)

### STEP 4: Development

- Source code
- Tests
- Documentation updates

### STEP 5: Code Cleanup

- `ai-tasks/WISHENKA-351/40-code-cleanup.md`

### STEP 6: Observability

- `ai-tasks/WISHENKA-351/50-observability.md`

### STEP 7: Technical Debt

- `ai-tasks/WISHENKA-351/60-tech-debt.md`

### STEP 8: Dev Docs

- `doc/dev/`

### COMMIT

- No artifact recorded here beyond the `[x]` mark above. Branch name and commit hash are reported
  in chat only, never written to this file.
