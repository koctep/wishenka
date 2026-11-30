# WISHENKA-348: Technical Debt Analysis

## Shortcuts Taken

No new shortcuts were introduced by `WISHENKA-348` because no production or test code was modified (the underlying FK failure from `7e7b7f1` was already resolved on `HEAD` in commit `57a58e3`). However, inspecting the existing share-page FK guard and view-history path reveals the following trade-offs already present on `HEAD`:

- **Pre-check (`user_exists`) instead of atomic SQL guard in `record_view`**:
  - `WishlistRepository.upsert_share_access` (`wishenka/wishlists/repository.py:1242-1260`) guards `wl_share_access` inserts atomically in SQL with `WHERE EXISTS (SELECT 1 FROM users WHERE telegram_id = :user_id)`.
  - In contrast, `RepoWishlistOps.record_view` (`wishenka/wishlists/repo_ops.py:1292-1309`) performs a separate `await self.repo.user_exists(user.telegram_id)` check before calling `WishlistRepository.record_view` (`wishenka/wishlists/repository.py:1372-1389`), which executes an unguarded `INSERT INTO wl_view_history ... VALUES (...)`.
  - Under concurrent deletion of the `users` row between `user_exists` and `record_view`, `INSERT INTO wl_view_history` remains structurally non-atomic (TOCTOU window), even though SQLite's single-writer transaction model limits practical exposure within a single unit-of-work.
- **Misleading domain exception on missing user in `record_view`**:
  - When `user_exists` returns `False`, `RepoWishlistOps.record_view` (`wishenka/wishlists/repo_ops.py:1292-1302`) raises `WishlistNotFoundError(f"Wishlist {wishlist_id} not found")`.
  - `record_share_view_if_authenticated` (`wishenka/wishlists/service.py:405`) suppresses `WishlistNotFoundError` cleanly on share-page / public-view routes, but `POST /api/history/{wishlist_id}` (`wishenka/web/routes/wishlists.py:444-451`) exposes that error directly as a 404 claiming the *wishlist* was not found when the *user* row is missing.

## Code Quality Issues

- **Untyped `service: Any` parameter in `record_share_view_if_authenticated`** (`wishenka/wishlists/service.py:397-406`):
  - `service` is annotated as `Any`, which bypasses `mypy` type checking on `service.record_view(current_user, wishlist_id)` at both call sites (`wishenka/web/routes/sharing.py:66` and `wishenka/web/routes/wishlists.py:772`). Defining a small `Protocol` (or typing against `WishlistService | RepoWishlistOps`) would preserve static type safety.
- **Test-suite hygiene (timeout markers)**:
  - Verified all 4 test files covering the 8 baseline tests declare explicit timeout markers:
    - `tests/test_wishlist_cards_browser.py:27`: `pytestmark = [pytest.mark.timeout(45), pytest.mark.browser]`
    - `tests/test_wishlist_mouse_reorder_browser.py:29`: `pytestmark = [pytest.mark.timeout(45), pytest.mark.browser]`
    - `tests/test_bot_entry_repro.py:13`: `pytestmark = [pytest.mark.timeout(45), pytest.mark.browser]` (and `@pytest.mark.timeout(90)` at line 229)
    - `tests/test_wishenka_63_repro.py:41`: `pytestmark = pytest.mark.timeout(30)`
  - No missing timeout markers or test-hygiene blockers were found in the baseline test set.

## Missing Tests

- **HTTP-level missing-user test for `GET /api/public/wishlists/{token}/view`**:
  - `RepoWishlistOps.record_view` with a missing `users` row is covered at the domain/service level (`tests/test_wishenka_75_user_fk_cascade.py`, `tests/test_wishenka_340_personal_hydration_repro.py`) and `GET /share/{token}` is exercised in `tests/test_wishenka_323_one_wishlist_rule_set.py`, but there is no dedicated HTTP test for `GET /api/public/wishlists/{token}/view` verifying that an authenticated session whose `telegram_id` has no row in `users` still receives `200 OK` without raising an FK `IntegrityError`.

## Performance Concerns

- **Extra SQLite round-trip on every `record_view` call**:
  - `RepoWishlistOps.record_view` (`wishenka/wishlists/repo_ops.py:1255-1309`) currently executes `get_wishlist_header`, `list_user_memberships_by_wishlist_ids`, `has_valid_share_access`, `user_exists`, `_next_sequence("view_history_seq")`, and `INSERT INTO wl_view_history`.
  - Folding the `users(telegram_id)` existence check into the `INSERT INTO wl_view_history ... SELECT ... WHERE EXISTS (SELECT 1 FROM users WHERE telegram_id = :user_id)` statement (matching `WishlistRepository.upsert_share_access`) would eliminate one `SELECT` round-trip per view-history write.
- **GET routes performing synchronous writes**:
  - `GET /share/{public_token}` (`wishenka/web/routes/sharing.py:44-66`) and `GET /api/public/wishlists/{token}/view` (`wishenka/web/routes/wishlists.py:759-772`) both perform up to two write operations (`upsert_share_access` and `record_view`) on the request path, which is acceptable at current SQLite WAL throughput but worth noting if public-link traffic scales significantly.

## Follow-up Tasks

- **Low — Unify `record_view` FK guard with `upsert_share_access` atomic `WHERE EXISTS` pattern**: Move the `users(telegram_id)` existence guard into `WishlistRepository.record_view` (returning `bool` like `upsert_share_access`) and remove the separate `user_exists` round-trip in `RepoWishlistOps.record_view` (`wishenka/wishlists/repo_ops.py:1292`). Jira: [WISHENKA-364](https://pypost.atlassian.net/browse/WISHENKA-364)
- **Low — Type `service` parameter in `record_share_view_if_authenticated`**: Replace `service: Any` in `wishenka/wishlists/service.py:398` with a structural `Protocol` defining `record_view(self, user: AuthenticatedUser, wishlist_id: int) -> Awaitable[ViewHistoryEntry]`. Jira: [WISHENKA-365](https://pypost.atlassian.net/browse/WISHENKA-365)
- **Low — Add HTTP regression test for `GET /api/public/wishlists/{token}/view` with missing `users` row**: Verify `200 OK` and `view_history_user_missing` warning when an authenticated caller has no row in `users`. Jira: [WISHENKA-366](https://pypost.atlassian.net/browse/WISHENKA-366)
