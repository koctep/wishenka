# WISHENKA-348: Observability Implementation

## Evaluation Summary

No new production logging or metrics were added for `WISHENKA-348`. The underlying foreign-key failure from `7e7b7f1` was already resolved on `HEAD` in commit `57a58e3` (`WISHENKA-323`), and the existing structured logging in `RepoWishlistOps` and the web routes already covers both normal execution and the missing-user / error paths without logging sensitive or large payloads.

## Logging Implementation

### Added Logs

No new log statements were added in `WISHENKA-348`:

- **EMERG**: none (not used by this service)
- **ALERT**: none (not used by this service)
- **CRIT**: none (not used by this service)
- **ERR**: none added
- **WARNING**: none added
- **NOTICE**: none (not used by this service)
- **INFO**: none added
- **DEBUG**: none added

### Existing Logs Covering This Path

All share-page and public-view paths already emit structured `extra` events:

- **`RepoWishlistOps.get_wishlist_by_public_token`** (`wishenka/wishlists/repo_ops.py`):
  - **WARNING** `public_token_not_found`: emitted when `public_token` does not resolve to a wishlist.
  - **WARNING** `deleted_wishlist_access_attempt` (`wishlist_id`): emitted when a deleted wishlist is requested via public token.
  - **INFO** `share_access_granted` (`wishlist_id`, `user_id`): deferred via `self.repo.defer_commit_log` and flushed after commit when an authenticated non-owner is granted `wl_share_access`.
  - **INFO** `public_wishlist_resolved` (`wishlist_id`, `identified`, `user_id`, `projection_mode`, `items_count`): emitted after projecting the view (`anonymous_gifter`, `anonymous_safe`, `gifter`, or `recipient_safe`).
- **`RepoWishlistOps.record_view`** (`wishenka/wishlists/repo_ops.py`), invoked via `record_share_view_if_authenticated` (`wishenka/wishlists/service.py`):
  - **WARNING** `view_history_deleted_wishlist_denied` (`wishlist_id`, `user_id`): emitted when recording a view on a deleted wishlist.
  - **WARNING** `view_history_access_denied` (`wishlist_id`, `user_id`): emitted when `WishlistAccessPolicy.can_view_history` denies access.
  - **WARNING** `view_history_user_missing` (`wishlist_id`, `user_id`): emitted by the `user_exists(user.telegram_id)` guard added in `57a58e3` before raising `WishlistNotFoundError` (suppressed by `record_share_view_if_authenticated`), preventing `wl_view_history` foreign-key failures while keeping the skip observable.
  - **INFO** `view_history_recorded` (`wishlist_id`, `user_id`): emitted when a view-history entry is persisted.
- **`view_public_share`** (`wishenka/web/routes/sharing.py`):
  - **WARNING** `wishlist_shared_view_failed`: emitted on `WishlistNotFoundError` / `WishlistDeletedError`.
  - **INFO** `wishlist_shared_view` (`wishlist_id`, `is_recipient`, `is_collaborative`): emitted on successful share-page render.
- **`public_wishlist_view`** (`wishenka/web/routes/wishlists.py`):
  - **WARNING** `public_entry_unavailable`: emitted on `WishlistNotFoundError` / `WishlistDeletedError` / `PermissionDeniedError`.
  - **INFO** `public_entry_viewed` (`wishlist_id`, `identified`): emitted on successful public API view.

### Log Structure

- Structured logs: yes (`extra` dict with `event` key and scalar identifiers/flags/counts)
- Includes context: yes (`wishlist_id`, `user_id`, `identified`, `projection_mode`, `items_count`, `is_recipient`, `is_collaborative`; public tokens, titles, and item contents are omitted)
- Log levels: `INFO` and `WARNING` (existing `ERROR` storage logs in `wishenka/web/dependencies.py` and `wishenka/wishlists/store.py` remain unchanged)

## Metrics Implementation (if applicable)

No metric system (Prometheus, counters, histograms) exists in this repository, and none was added for `WISHENKA-348`.

### Performance Metrics

- **Response time**: none added (HTTP request `duration_ms` is already recorded by `RequestLoggingMiddleware`)
- **Throughput**: none added
- **Error rate**: none added (storage errors emit `wishlist_store_error`)

### Business Metrics

None added; share-view and view-history outcomes are captured by the domain `INFO`/`WARNING` events listed above.

### System Health Metrics

None added.

- **Resource usage**: none
- **Component status**: none

## Monitoring Integration

- [ ] Prometheus metrics (not applicable — no metrics stack in repository)
- [ ] Grafana dashboards (not applicable)
- [ ] Alerting rules (not applicable)
- [x] Log aggregation (existing structured JSON logs already cover `view_history_user_missing`, `public_wishlist_resolved`, `wishlist_shared_view`, and `public_entry_viewed`)

## Validation Results

- [x] Logs are correctly formatted (verified by code inspection of `wishenka/wishlists/repo_ops.py`, `wishenka/web/routes/sharing.py`, and `wishenka/web/routes/wishlists.py`)
- [ ] Metrics are collected correctly (not applicable — no metrics system in repository)
- [x] Logging works in error scenarios (`view_history_user_missing`, `wishlist_shared_view_failed`, `public_entry_unavailable`, `public_token_not_found`, `deleted_wishlist_access_attempt` are present on error/skip branches)
- [x] Large data structures are not logged (events log only scalar IDs, booleans, `projection_mode`, and `items_count`)
- [ ] Metrics are available for monitoring (not applicable)

## Notes

- Because `WISHENKA-348` requires no production or test code changes on `HEAD`, no new observability code or tests were added. Step 5 (`ai-tasks/WISHENKA-348/40-code-cleanup.md`) already verified `make analyze` and all 8 baseline share-page/public-view tests pass.
