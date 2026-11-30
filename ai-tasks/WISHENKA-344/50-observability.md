# WISHENKA-344: Observability Implementation

## Logging Implementation

### Added Logs

- **INFO**: `wishenka/wishlists/store.py` (`WishlistStore._write`, `wishlist_store_write` event) — added `"deleted_share_access_count": len(deleted_sa)` to structured `extra` context so batched `wl_share_access` revocations performed by `_delete_revoked_share_access` are observable alongside other deleted-entity counts.
- **INFO** *(existing, verified)*: `wishenka/wishlists/repository.py` (`upsert_favorite`, called by `RepoWishlistOps.add_favorite`) — logs `favorite_added` with `user_id` and `wishlist_id`.
- **WARNING** *(existing, verified)*: `wishenka/wishlists/repo_ops.py` (`RepoWishlistOps.add_favorite`) — structured logs with `extra` (`event`, `wishlist_id`, `user_id`) on all three denial paths (`favorite_deleted_wishlist_denied`, `favorite_own_wishlist_denied`, `favorite_access_denied`), without logging wishlist titles or PII.

### Log Structure

Log format used:
- Structured logs: yes (`extra={"event": ..., ...}`)
- Includes context: yes (`wishlist_id`, `user_id`, `scoped`, entity/deletion counts)
- Log levels: `INFO`, `WARNING` (syslog-compatible Python `logging` levels)

## Metrics Implementation (if applicable)

Not applicable — the project does not use a dedicated metrics backend (Prometheus/OpenTelemetry/StatsD). Operational counters are emitted as structured fields on `wishlist_store_write` logs.

### Performance Metrics

- N/A (structured count `deleted_share_access_count` emitted in `wishlist_store_write` log)

### Business Metrics

- N/A

### System Health Metrics

- N/A

## Monitoring Integration

Integration with monitoring systems:
- [ ] Prometheus metrics (N/A — not configured in project)
- [ ] Grafana dashboards (N/A)
- [ ] Alerting rules (N/A)
- [x] Log aggregation (structured `extra` fields compatible with JSON/Loki/ELK log collectors)

## Validation Results

Validation results:
- [x] Logs are correctly formatted (`tests/test_wishlist_sections_observability.py`, `tests/test_wishlists_sqlite_repo_observability.py`, `tests/test_favorites_access_control.py` — 30 passed)
- [x] Metrics are collected correctly (`deleted_share_access_count` added to `wishlist_store_write` structured `extra`)
- [x] Logging works in error scenarios (verified `favorite_deleted_wishlist_denied`, `favorite_own_wishlist_denied`, `favorite_access_denied`)
- [x] Large data structures are not logged (only scalar IDs and counts are logged)
- [x] Static analysis (`make analyze`: ruff lint, ruff format, mypy) passes across 321 files

## Notes

- `RepoWishlistOps.add_favorite` (`wishenka/wishlists/repo_ops.py`) already had complete structured `WARNING` logging on all denial branches and delegates `favorite_added` `INFO` logging to `self.repo.upsert_favorite`, so no logging changes were needed in `repo_ops.py`.
- `_delete_revoked_share_access` (`wishenka/wishlists/store.py`) executes chunked `DELETE FROM wl_share_access` statements inside `WishlistStore._write`; emitting `deleted_share_access_count` in the existing `wishlist_store_write` `INFO` event avoids per-chunk log noise while preserving batch revocation visibility.
