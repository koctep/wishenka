# Roadmap: WISHENKA-184

## Task Metadata

- **Implementation language**: Python

## Step Status

- [x] **STEP 1: Requirements Gathering and Documentation**
  - `ai-tasks/WISHENKA-184/10-requirements.md` — business goals, user stories, scope, current-state verification on HEAD, and Definition of Done
- [x] **STEP 2: High-Level Architecture Design**
  - `ai-tasks/WISHENKA-184/20-architecture.md` — `_resolve_live_reminder_content` in `reminders.py`, `WishlistNameContractError` + `update_wishlist`/`set_member_role` on `RepoWishlistOps`/`WishlistService`, and `tests/test_wishenka_184_repro.py` plan
- [x] **STEP 3: Failing Repro Test**
  - [x] `tests/test_wishenka_184_repro.py` — red repro tests for `_resolve_live_reminder_content`, `WishlistService.update_wishlist`, `WishlistService.set_member_role`, `WishlistNameContractError`, and `wishlists.py` route delegation (4 failed)
- [x] **STEP 4: Development**
  - [x] Extracted `_resolve_live_reminder_content` in `wishenka/notices/reminders.py` and reused it in `claim_reminder` and `refresh_reminder`
  - [x] Added `WishlistNameContractError` in `wishenka/wishlists/exceptions.py`, implemented `update_wishlist` and `set_member_role` on `RepoWishlistOps` (`wishenka/wishlists/repo_ops.py`), and exposed them via `_SHARED_REPOSITORY_METHODS` on `WishlistService` (`wishenka/wishlists/service.py`)
  - [x] Mapped `WishlistNameContractError` to HTTP 422 in `execute` and delegated `update_wishlist` and `set_role` in `wishenka/web/routes/wishlists.py`; verified 193/193 targeted tests and `make analyze` pass
- [x] **STEP 5: Code Cleanup**
  - `ai-tasks/WISHENKA-184/40-code-cleanup.md` — verified `make analyze` (`312` files) and targeted pytest (`56 passed`) with zero cleanup fixes needed
- [x] **STEP 6: Observability**
  - `ai-tasks/WISHENKA-184/50-observability.md` — documented structured logs (`wishlist_updated`, `member_role_updated`, `role_change_denied`, `member_not_found`, `service_notice_skipped`) and shared events (`13 passed`)
- [x] **STEP 7: Technical Debt Analysis**
  - `ai-tasks/WISHENKA-184/60-tech-debt.md` — 0 blockers; Low/NON-BLOCKER follow-ups documented
- [x] **STEP 8: Dev Docs**
  - `doc/dev/notifications.md`, `doc/dev/wishlists.md` — documented `_resolve_live_reminder_content`, `WishlistNameContractError`, `RepoWishlistOps`/`WishlistService.update_wishlist` & `set_member_role`, and route delegation
- [x] **COMMIT: Commit Changes**

## Status Legend

- `[ ]` — step not started
- `[/]` — step in progress
- `[x]` — step completed and accepted (acceptance gate passed)

See the `td-roadmap` skill for who writes which mark and when.

## Artifacts

### STEP 1: Requirements

- `ai-tasks/WISHENKA-184/10-requirements.md`

### STEP 2: Architecture

- `ai-tasks/WISHENKA-184/20-architecture.md`

### STEP 3: Failing Repro

- Automated red test(s) under `tests/` (or N/A note in roadmap)

### STEP 4: Development

- Source code
- Tests
- Documentation updates

### STEP 5: Code Cleanup

- `ai-tasks/WISHENKA-184/40-code-cleanup.md`

### STEP 6: Observability

- `ai-tasks/WISHENKA-184/50-observability.md`

### STEP 7: Technical Debt

- `ai-tasks/WISHENKA-184/60-tech-debt.md`

### STEP 8: Dev Docs

- `doc/dev/`

### COMMIT

- No artifact recorded here beyond the `[x]` mark above. Branch name and commit hash are reported
  in chat only, never written to this file.
