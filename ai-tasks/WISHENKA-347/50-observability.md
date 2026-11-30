# WISHENKA-347: Observability Implementation

## Logging Implementation

### Added Logs

N/A — no production code was modified in `WISHENKA-347` (only unit tests were added in `tests/test_history_access_control.py`).

Existing production logging in `wishenka/wishlists/repo_ops.py` already covers the tested `WishlistService` history and membership paths:

- **WARNING**: `RepoWishlistOps.record_view` (`wishenka/wishlists/repo_ops.py`) — logs `view_history_deleted_wishlist_denied`, `view_history_access_denied`, and `view_history_user_missing` with `wishlist_id` and `user_id` before raising `WishlistNotFoundError`.
- **INFO**: `RepoWishlistOps.record_view` (`wishenka/wishlists/repo_ops.py`) — logs `view_history_recorded` with `wishlist_id` and `user_id` after persisting the view entry.
- **INFO**: `RepoWishlistOps.get_history` (`wishenka/wishlists/repo_ops.py`) — logs `"Viewing history listed for user %s (count=%s)"`.
- **INFO**: `RepoWishlistOps.remove_member` (`wishenka/wishlists/repo_ops.py`) — schedules `defer_commit_log` with `event="view_history_access_revoked"`, `reason="member_removed"`, `wishlist_id`, `user_id`, and `actor_id` when view history rows are revoked.

`WishlistService.in_memory()` (`wishenka/wishlists/service.py`) fails closed with `WishlistNotFoundError` for `record_view`, `get_history`, and `remove_member` without emitting logs.

### Log Structure

Log format used (existing production implementation):
- Structured logs: yes (`extra={...}` event fields in `wishenka/wishlists/repo_ops.py`; N/A for new code)
- Includes context: yes (`wishlist_id`, `user_id`, `actor_id`, `event`, `reason`; N/A for new code)
- Log levels: `INFO`, `WARNING` (existing); none added in `WISHENKA-347`

## Metrics Implementation (if applicable)

### Performance Metrics

N/A — test-only change; no new performance metrics added.

### Business Metrics

N/A — test-only change; no new business metrics added.

### System Health Metrics

N/A — test-only change; no new system health metrics added.

## Monitoring Integration

N/A — no monitoring integration changes required for unit tests:
- [ ] Prometheus metrics (N/A)
- [ ] Grafana dashboards (N/A)
- [ ] Alerting rules (N/A)
- [ ] Log aggregation (ELK, Loki, etc.) (N/A)

## Validation Results

Validation results:
- [x] Verified `git diff` touches only `tests/test_history_access_control.py` (no production code changes)
- [x] Verified existing structured `WARNING`/`INFO` logging in `RepoWishlistOps.record_view`, `RepoWishlistOps.get_history`, and `RepoWishlistOps.remove_member` (`wishenka/wishlists/repo_ops.py`)
- [x] Large data structures are not logged (test-only change; existing logs emit scalar IDs and counts only)

## Notes

- `WISHENKA-347` adds four direct `WishlistService` unit tests (`test_service_record_view_allows_authorized_users_and_fails_closed`, `test_service_get_history_filters_unauthorized_and_deleted_and_respects_limit`, `test_service_remove_member_revokes_history_unless_share_access_retained`, and `test_service_in_memory_history_and_remove_member_fail_closed`) in `tests/test_history_access_control.py`.
- Because no production code paths were added or altered, no new production logging or metrics are applicable.
