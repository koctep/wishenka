# WISHENKA-346: Technical Debt Analysis

## Shortcuts Taken

No temporary workaround was introduced. The notification queries use the shared predicate
specified by the architecture and retain the existing owner, member, and reservation paths.

## Code Quality Issues

- **NON-BLOCKER, Medium:** `wishenka/notices/access.py` centralizes the membership and
  current-share-token predicate across notification queries, but equivalent logic remains
  separately expressed in `WishlistRepository.list_favorite_ids` and
  `WishlistRepository.list_favorite_wishlist_ids` in `wishenka/wishlists/repository.py`.
  A future change to access rules could update one implementation without the other.
  Consolidate the common grant predicate across these boundaries, or add an explicit contract
  test comparing the access decisions. Preserve the distinct owner and list-status rules of
  each caller.

## Missing Tests

The new regression module covers stale and rotated grants, valid share access, owner and member
paths, scheduling, and claim/refresh denial. It declares a module-wide 30-second timeout. The
cross-domain consistency contract described above is not explicitly tested.

## Performance Concerns

The added checks are correlated SQL existence checks. Membership has a unique
`(wishlist_id, user_id)` index; share access and favorites have `(user_id, wishlist_id)` primary
keys. No performance regression was established, and no optimization is proposed without a
representative workload.

## Follow-up Tasks

- **NON-BLOCKER, Medium:** Consolidate or contract-test the grant predicate used by notification
  queries and wishlist favorite reads, as described under Code Quality Issues.
  Jira: [WISHENKA-373](https://pypost.atlassian.net/browse/WISHENKA-373)
- **NON-BLOCKER — pre-existing:** Retention cleanup failures reproduced at base commit
  `1cf8e3ac5891bf3e5be6690ac67128e188db71f1`:
  - `tests/test_wishenka_60_repro.py::test_purge_finished_cleans_terminal_reminder_outbox_rows`
  - `tests/test_wishenka_181_observability.py::test_retention_purge_and_cleanup_cycle_structured_logging`
  - Jira: [WISHENKA-372](https://pypost.atlassian.net/browse/WISHENKA-372)
