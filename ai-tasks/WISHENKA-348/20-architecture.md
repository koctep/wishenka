# WISHENKA-348: Fix baseline share-page and public wishlist view failures

## Research

### Current State Verification on HEAD (`2f0d9a5`)

All eight baseline tests listed in the task description were executed on `HEAD` (`2f0d9a5`) via `td-log run test --task WISHENKA-348 -- .venv/bin/pytest ...` and **all 8 passed** (`8 passed, 1 warning in 6.01s`):

- `tests/test_wishlist_cards_browser.py::test_page_loads_offline_with_real_assets[share]` — PASSED
- `tests/test_wishlist_cards_browser.py::test_share_page_toggles_cards[click]` — PASSED
- `tests/test_wishlist_cards_browser.py::test_share_page_toggles_cards[Enter]` — PASSED
- `tests/test_wishlist_cards_browser.py::test_share_page_toggles_cards[Space]` — PASSED
- `tests/test_wishlist_mouse_reorder_browser.py::test_share_page_has_no_handle_and_cannot_reorder` — PASSED
- `tests/test_bot_entry_repro.py::test_shared_link_hides_reservation_from_recipient` — PASSED
- `tests/test_bot_entry_repro.py::test_anonymous_public_api_does_not_disclose_reservations` — PASSED
- `tests/test_wishenka_63_repro.py::test_public_api_endpoints_anonymous_recipient_and_gifter_views` — PASSED

### Root Cause Analysis (`7e7b7f1` vs `HEAD`)

1. **Origin of the failure at `7e7b7f1` (`WISHENKA-303`)**:
   - Commit `7e7b7f1` added `record_share_view_if_authenticated(service, current_user, dto.id)` to both `GET /share/{public_token}` (`wishenka/web/routes/sharing.py`) and `GET /api/public/wishlists/{token}/view` (`wishenka/web/routes/wishlists.py`).
   - `record_share_view_if_authenticated` (`wishenka/wishlists/service.py`) calls `service.record_view(current_user, wishlist_id)` inside `with contextlib.suppress(WishlistNotFoundError):`.
   - `wl_view_history.user_id` and `wl_share_access.user_id` both reference `users(telegram_id)` with `ON DELETE CASCADE` (`PRAGMA foreign_keys = ON`).
   - `WishlistRepository.upsert_share_access` (`913ac35`, `WISHENKA-302`) already guarded inserts with `WHERE EXISTS (SELECT 1 FROM users WHERE telegram_id = :user_id)`.
   - However, at `7e7b7f1`, `RepoWishlistOps.record_view` (`wishenka/wishlists/repo_ops.py`) did **not** check `self.repo.user_exists(user.telegram_id)` before calling `self.repo.record_view(entry)`. When an authenticated wishlist owner (or member) whose `telegram_id` had no row in `users` opened a share page or public wishlist view, `WishlistAccessPolicy.can_view_history` returned `True`, and `INSERT INTO wl_view_history` failed with `sqlite3.IntegrityError: FOREIGN KEY constraint failed`, bubbling up as `RuntimeError: Wishlist storage operation failed` (HTTP 500).
2. **Resolution already present on `HEAD` (`57a58e3`, `WISHENKA-323`)**:
   - Commit `57a58e3` added the `user_exists` guard in `RepoWishlistOps.record_view` (`wishenka/wishlists/repo_ops.py`, lines 1292–1302): if `await self.repo.user_exists(user.telegram_id)` is `False`, it logs `view_history_user_missing` and raises `WishlistNotFoundError`, which `record_share_view_if_authenticated` suppresses cleanly.
   - `WishlistRepository.upsert_share_access` (`wishenka/wishlists/repository.py`, lines 1242–1260) also guards `wl_share_access` inserts with `WHERE EXISTS (SELECT 1 FROM users WHERE telegram_id = :user_id)`.

## Implementation Plan

No production code changes are required because the underlying foreign-key defect from `7e7b7f1` is already resolved on `HEAD` (`2f0d9a5`) and all eight baseline share-page and public-view tests pass.

**Mandatory — Failing Repro (next Step 3):** `N/A — no behavioral change` — the baseline share-page and public-view foreign-key failure from commit `7e7b7f1` is already fixed on `HEAD` (`2f0d9a5` via `57a58e3`), and all 8 target tests already pass without modification.

## Architecture

### Module Interaction Diagram

```mermaid
flowchart LR
    WebShare["web/routes/sharing.py\nGET /share/{public_token}"] -->|"get_wishlist_by_public_token"| Ops["wishlists/repo_ops.py\nRepoWishlistOps"]
    WebPublic["web/routes/wishlists.py\nGET /api/public/wishlists/{token}/view"] -->|"get_wishlist_by_public_token"| Ops
    WebShare -->|"record_share_view_if_authenticated"| Helper["wishlists/service.py\nrecord_share_view_if_authenticated"]
    WebPublic -->|"record_share_view_if_authenticated"| Helper
    Helper -->|"suppress(WishlistNotFoundError)"| Ops
    Ops -->|"upsert_share_access\n(WHERE EXISTS users)"| Repo["wishlists/repository.py\nWishlistRepository"]
    Ops -->|"user_exists + record_view"| Repo
    Repo --> DB[("SQLite WAL\nusers, wl_share_access,\nwl_view_history")]
```

### Modules and Responsibilities

- **`wishenka/web/routes/sharing.py`** (`view_public_share`): Resolves the public wishlist via `RepoWishlistOps.get_wishlist_by_public_token`, invokes `record_share_view_if_authenticated`, and renders `share_wishlist.html` with Surprise Invariant role context.
- **`wishenka/web/routes/wishlists.py`** (`public_wishlist_view`): Resolves the public wishlist via `RepoWishlistOps.get_wishlist_by_public_token`, invokes `record_share_view_if_authenticated`, and returns the role-projected JSON payload.
- **`wishenka/wishlists/service.py`** (`record_share_view_if_authenticated`): Skips anonymous visitors (`current_user is None`) and suppresses `WishlistNotFoundError` when view-history recording is not permitted or the user row is absent.
- **`wishenka/wishlists/repo_ops.py`** (`RepoWishlistOps`): Enforces access policy (`WishlistAccessPolicy.can_view_history`), verifies `user_exists(user.telegram_id)` before `record_view`, and grants `wl_share_access` for authenticated non-owners.
- **`wishenka/wishlists/repository.py`** (`WishlistRepository`): Executes SQLite queries against `wl_share_access` (guarded by `EXISTS` in `users`) and `wl_view_history` under `PRAGMA foreign_keys = ON`.

### Architectural Patterns & Interfaces

- **Repository Pattern & Shared Rule Set (`RepoWishlistOps`)**: Web routes delegate domain access control, role projection, and view-history recording to `RepoWishlistOps` backed by `WishlistRepository`.
- **Fail-Safe View Recording**: `record_share_view_if_authenticated(service, current_user, wishlist_id)` decouples page rendering from view-history persistence errors (`WishlistNotFoundError`) so missing `users` rows never break share-page rendering.
- **Database Integrity**: SQLite enforces `users(telegram_id)` foreign keys with `ON DELETE CASCADE`; application-layer existence checks (`user_exists` and `WHERE EXISTS`) prevent `IntegrityError` when session-authenticated callers lack a persisted `users` row.

## Q&A

- **Why do all 8 baseline tests pass on HEAD without code changes?**
  The missing `user_exists` guard in `RepoWishlistOps.record_view` at `7e7b7f1` was already added in commit `57a58e3` (`WISHENKA-323`), which prevents the `wl_view_history` foreign-key `IntegrityError` when an authenticated user lacks a row in `users`.
- **Are any architectural or schema changes needed for `WISHENKA-348`?**
  No. The existing `RepoWishlistOps` + `WishlistRepository` + `record_share_view_if_authenticated` architecture satisfies all functional and non-functional requirements in `10-requirements.md`.
