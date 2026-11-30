# WISHENKA-351: Technical Debt Analysis

## Shortcuts Taken

No shortcuts or temporary workarounds were taken in `wishenka/wishlists/repo_ops.py` or `tests/test_wishenka_75_user_fk_cascade.py`. Both the domain check reorder and the integration tests use the real SQLite WAL database and FastAPI `TestClient` without mocks.

### Deviation from `20-architecture.md`

- `20-architecture.md` originally planned zero production code changes under the assumption that `RepoWishlistOps.record_view` already emitted `view_history_user_missing` on share-page visits.
- During Step 4, testing revealed that `RepoWishlistOps.record_view` (`wishenka/wishlists/repo_ops.py`) evaluated `WishlistAccessPolicy.can_view_history` *before* `self.repo.user_exists(user.telegram_id)`. Because an unregistered visitor without a `users` row also lacks a `wl_share_access` row, `can_view_history` returned `False` and logged `view_history_access_denied` instead of `view_history_user_missing`.
- Step 4 moved the `user_exists` check (lines 1388–1398) ahead of `list_user_memberships_by_wishlist_ids` / `has_valid_share_access` / `can_view_history`. This minimal change is aligned with `10-requirements.md` Requirement 1 and preserves `WishlistNotFoundError` at the domain boundary.

## Code Quality Issues

- **Check ordering trade-off (`wishenka/wishlists/repo_ops.py`, lines 1388–1398)**: Checking `user_exists` before `can_view_history` means an unauthorized request from a nonexistent `user_id` logs `view_history_user_missing` instead of `view_history_access_denied`. Both paths raise `WishlistNotFoundError` and skip `wl_view_history` insertion, so external behavior is unchanged.
- **Minor test assertion duplication (`tests/test_wishenka_75_user_fk_cascade.py`)**: `test_rejects_wishlist_user_links_for_nonexistent_user` and `test_share_page_returns_200_and_skips_history_for_missing_user` both assert `view_history_user_missing` log fields and empty `wl_view_history` rows inline. Kept inline for local test readability.
- **Timeout markers**: `tests/test_wishenka_75_user_fk_cascade.py` declares module-level `pytestmark = pytest.mark.timeout(30)` (line 31), complying with `do-testing`.

## Missing Tests

- `GET /api/public/wishlists/{token}/view` shares the same `record_share_view_if_authenticated` helper (`wishenka/wishlists/service.py`), but is not directly exercised by a missing-user test in `tests/test_wishenka_75_user_fk_cascade.py` (out of scope for `10-requirements.md`, which targets `GET /share/{public_token}`).

## Performance Concerns

None. Moving `await self.repo.user_exists(user.telegram_id)` before `list_user_memberships_by_wishlist_ids` and `has_valid_share_access` avoids two unnecessary database queries when the visitor has no `users` row.

## Follow-up Tasks

No new technical-debt follow-up tasks are required for `WISHENKA-351`.

### Pre-existing Test Failures (Unrelated)

Observed during `make test` in the repository; unrelated to `WISHENKA-351`:

- `tests/test_wishenka_60_repro.py::test_purge_finished_cleans_terminal_reminder_outbox_rows` — `NON-BLOCKER — pre-existing` — Jira: [WISHENKA-372](https://pypost.atlassian.net/browse/WISHENKA-372)
- `tests/test_wishenka_181_observability.py::test_retention_purge_and_cleanup_cycle_structured_logging` — `NON-BLOCKER — pre-existing` — Jira: [WISHENKA-372](https://pypost.atlassian.net/browse/WISHENKA-372)
