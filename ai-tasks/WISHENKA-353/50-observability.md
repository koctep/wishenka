# WISHENKA-353: Observability Implementation

Both `WishlistRepository.list_share_access_tokens_by_wishlist_ids` and `RepoWishlistOps.get_history` already satisfy the project's observability standards. No code changes or new log/metric emitters were required.

## Logging Implementation

### Added Logs

None added in Step 6 (existing structured logs already cover the batch share-access read and history listing).

- **EMERG**: none (level not used in this service).
- **ALERT**: none (level not used in this service).
- **CRIT**: none (level not used in this service).
- **ERR**: none added. A `SQLAlchemyError` inside `list_share_access_tokens_by_wishlist_ids` raises out of the chunk loop before any success log is emitted and is handled by the existing storage error boundary (`wishlist_store_error` in `wishenka/web/routes/wishlists.py` / `wishenka/wishlists/store.py`).
- **WARNING**: none added. SQLite lock contention on the store path continues to log `wishlist_inventory_busy`.
- **NOTICE**: none (level not used in this service).
- **INFO**: existing `view_history_listed` in `RepoWishlistOps.get_history` (`wishenka/wishlists/repo_ops.py`, logger `wishenka.wishlists`).
- **DEBUG**: existing `wishlist_repo_batch_read` in `WishlistRepository.list_share_access_tokens_by_wishlist_ids` (`wishenka/wishlists/repository.py`, logger `wishenka.wishlists.repository`).

### Existing Structured Logs Covering This Change

1. **Share-access batch read (`DEBUG`)** — `wishenka/wishlists/repository.py` (`WishlistRepository.list_share_access_tokens_by_wishlist_ids`, logger `wishenka.wishlists.repository`):
   - Message: `"Wishlist repository batch read: %d/%d share access tokens (%d chunks)"`
   - `extra`: `{"event": "wishlist_repo_batch_read", "entity": "share_access", "requested_count": len(wishlist_ids), "chunks_count": len(chunks), "found_count": len(tokens)}`
   - Behavior: Skips querying and logging when `wishlist_ids` is empty (`return {}`). Logs after all chunks complete. Does not log `public_token`, `user_id`, wishlist titles, or full token maps.
2. **History listing (`INFO`)** — `wishenka/wishlists/repo_ops.py` (`RepoWishlistOps.get_history`, logger `wishenka.wishlists`):
   - Message: `"Viewing history listed for user %s (count=%s)"`
   - `extra`: `{"event": "view_history_listed", "user_id": user.telegram_id, "count": len(results)}`
   - Behavior: Written after filtering out deleted wishlists and evaluating `WishlistAccessPolicy.can_view_history` (including `has_share_access` from the batch token lookup). Only `user_id` and filtered `count` are logged; no wishlist titles, descriptions, or share tokens are logged.

### Log Structure

- Structured logs: yes (`extra` dict fields attached to `logging` records)
- Includes context: yes (`event`, `entity`, `requested_count`, `chunks_count`, `found_count` on batch read; `event`, `user_id`, `count` on history listing)
- Log levels: `DEBUG`, `INFO` (with existing `WARNING`/`ERROR` on downstream storage failure paths)

## Metrics Implementation (if applicable)

No metrics system (e.g., Prometheus, StatsD, OpenTelemetry) is present in this repository; none was added.

### Performance Metrics

- **Response time**: none added (HTTP route `GET /api/history` continues to be covered by `RequestLoggingMiddleware` `duration_ms` on `HTTP request completed`).
- **Throughput**: none.
- **Error rate**: none (storage failures continue to emit `wishlist_store_error`).

### Business Metrics

- None added (`view_history_listed` already records `count`).

### System Health Metrics

- **Resource usage**: none.
- **Component status**: none.

## Monitoring Integration

- [ ] Prometheus metrics (not applicable — no metrics system in repo)
- [ ] Grafana dashboards (not applicable)
- [ ] Alerting rules (not applicable)
- [ ] Log aggregation (ELK, Loki, etc.) (existing JSON/structured logs already emit `extra` fields)

## Validation Results

Verified by inspecting `wishenka/wishlists/repository.py` (`list_share_access_tokens_by_wishlist_ids`) and `wishenka/wishlists/repo_ops.py` (`get_history`). No Python source files were modified.

- [x] Logs are correctly formatted (`extra` carries `event`, `entity`, counts, and `user_id`)
- [ ] Metrics are collected correctly (not applicable — no metrics system in repo)
- [x] Logging works in error scenarios (`SQLAlchemyError` raises before `wishlist_repo_batch_read` and `view_history_listed`, delegating to existing `wishlist_store_error` / `wishlist_inventory_busy` handlers)
- [x] Large data structures are not logged (only counts and `user_id` are logged; `public_token` values, token dicts, and wishlist rows are excluded)
- [ ] Metrics are available for monitoring (not applicable)

## Notes

- `found_count < requested_count` on `wishlist_repo_batch_read` with `entity="share_access"` is normal and expected whenever a user viewed a non-owner, non-member wishlist without a `wl_share_access` grant (e.g., public or revoked-share wishlists); it is not an error.
- `RepoWishlistOps.get_history` only invokes `list_share_access_tokens_by_wishlist_ids` when `share_candidate_ids` is non-empty, avoiding unnecessary DB queries and debug log noise when all history entries are owned or member wishlists.
