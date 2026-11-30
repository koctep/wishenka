# WISHENKA-344: Technical Debt Analysis

## Shortcuts Taken

1. **Cross-module import of private batching helpers (`wishenka/wishlists/store.py`)**:
   - `_delete_revoked_share_access` imports `_chunked_unique_ids` and `_in_clause_params` from `wishenka.wishlists.repository`. Because both modules live in `wishenka.wishlists`, this avoids duplicating the 500-ID chunking logic (`_ID_BATCH_SIZE = 500`), but importing underscore-prefixed helpers across modules is a minor encapsulation shortcut.
2. **Architecture doc method-name drift (`20-architecture.md`)**:
   - `20-architecture.md` refers to `WishlistStore._flush_service`, whereas the actual persistence method in `wishenka/wishlists/store.py` is `WishlistStore._write`. The implementation correctly updated `WishlistStore._write`.

No temporary crutches, hardcoded magic numbers, or skipped access-control checks were introduced.

## Code Quality Issues

1. **Repeated single-user header + membership + share-access pattern (`wishenka/wishlists/repo_ops.py`)**:
   - `RepoWishlistOps.add_favorite` uses the same `get_wishlist_header` + `list_user_memberships_by_wishlist_ids` + member-attachment + conditional `has_valid_share_access` sequence as `RepoWishlistOps.record_view`. If additional `RepoWishlistOps` methods need this pattern, extracting a small shared helper would eliminate the duplication.
2. **Remaining per-row deletion loop for `wl_view_history` (`wishenka/wishlists/store.py`)**:
   - In `WishlistStore._write`, `deleted_hist` still executes `DELETE FROM wl_view_history WHERE id = :id` one row at a time (out of scope for `WISHENKA-344`, which targeted `wl_share_access` only).

## Missing Tests

- All tests in `tests/test_wishenka_344_repro.py` have explicit timeout markers (`pytestmark = pytest.mark.timeout(30)`), and `tests/test_favorites_access_control.py` covers denial/eligibility paths.
- Minor untested edge cases:
  - `_delete_revoked_share_access` grouping across multiple distinct `wishlist_id` values in a single call (currently tested with 1 revoked wishlist + 1 untouched wishlist).
  - Selective revocation within the same wishlist (revoking a subset of `wl_share_access` grants while keeping another grant on the same `wishlist_id`).

## Performance Concerns

- None introduced by `WISHENKA-344`:
  - `RepoWishlistOps.add_favorite` no longer queries `wl_items` or `wl_reservations`, and skips `wl_share_access` when the caller is already a member.
  - `_delete_revoked_share_access` collapses `N` per-row deletes into `ceil(N / 500)` batched `DELETE ... WHERE wishlist_id = :wid AND user_id IN (...)` statements per wishlist, leveraging the `idx_wl_share_access_wishlist` index and staying under SQLite's 999 bind-parameter limit.

## Follow-up Tasks

- **NON-BLOCKER — pre-existing**: Pre-existing `reminder_outbox` test failures observed during `make test` (`tests/test_wishenka_60_repro.py::test_purge_finished_cleans_terminal_reminder_outbox_rows`, `tests/test_wishenka_181_observability.py::test_retention_purge_and_cleanup_cycle_structured_logging`) — Jira: [WISHENKA-372](https://pypost.atlassian.net/browse/WISHENKA-372).
- *(Low priority, optional)* Promote `_chunked_unique_ids` and `_in_clause_params` in `wishenka/wishlists/repository.py` to public module-level helpers (or a shared `wishenka/wishlists/sql_helpers.py` module) if reused by additional store/repository batching paths (such as batching `deleted_hist` in `WishlistStore._write`) — Jira: [WISHENKA-378](https://pypost.atlassian.net/browse/WISHENKA-378).
