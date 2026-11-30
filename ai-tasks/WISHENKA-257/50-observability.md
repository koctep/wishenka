# WISHENKA-257: Observability Implementation

## Logging Implementation

Observability for outbox retention indexing, batched purging, `updated_at` stamping on skipped rows, and background cleanup cycles is already covered by existing structured logging in `wishenka/notices/store.py`, `wishenka/wishlists/cleanup.py`, and `wishenka/wishlists/store.py`. No additional logging code changes were required.

### Existing / Verified Logs

- **ERR**: `wishenka/wishlists/cleanup.py` (`run_cleanup_cycle`) — logs `background_cleanup_failed` with `exc_info=True`, `error`, and `duration_ms` on unhandled cycle exceptions.
- **WARNING**: `wishenka/wishlists/cleanup.py` (`_purge_notices`) — logs `receipt_notice_purge_failed` with `error_class` when `purge_finished` or `purge_retention_records` raises, without failing the overall cleanup cycle.
- **INFO**:
  - `wishenka/notices/store.py` (`NoticeStore.purge_finished`) — logs `notice_outbox_purged` (when `total > 0`) with `receipt_purged`, `reminder_purged`, `total_purged`, `batches`, and `batch_size` aggregated from `_purge_batch`.
  - `wishenka/notices/store.py` (`NoticeStore.purge_retention_records`) — logs `notice_retention_records_purged` (when any count > 0) with `birthdays_purged`, `destinations_purged`, and `receipt_keys_purged`.
  - `wishenka/wishlists/cleanup.py` (`_purge_notices`) — logs `receipt_notice_rows_purged` (when `rows > 0`) with `rows`.
  - `wishenka/wishlists/cleanup.py` (`run_cleanup_cycle`) — logs `background_cleanup_completed` with `expired_tokens_cleaned`, `wishlists_purged`, `idempotency_records_cleaned`, `session_revocations_cleaned`, `birthdays_purged`, `bot_destinations_purged`, `receipt_keys_purged`, and `duration_ms`.
  - `wishenka/wishlists/cleanup.py` (`background_cleanup_worker`) — logs `background_worker_started` (`interval_seconds`) and `background_worker_stopped`.
  - `wishenka/wishlists/store.py` (`WishlistStore`) — logs `receipt_notices_suppressed` with `item_id`, `user_id`, `gift_skipped`, and `reminder_skipped` when pending/sending outbox rows are marked `status='skipped'` with `updated_at`.
- **N/A (Migration)**: `wishenka/wishlists/alembic/versions/add_outbox_retention_indexes.py` — reversible Alembic migration (`idx_notification_outbox_status_updated` + `reminder_outbox.updated_at` backfill); covered by Alembic's standard migration runner logging.

### Log Structure

- Structured logs: yes (via `extra={...}` with explicit `event` keys)
- Includes context: yes (row counts, batch counts, `batch_size`, `duration_ms`, `error_class`)
- Log levels: `INFO`, `WARNING`, `ERROR`

## Metrics Implementation (if applicable)

### Performance Metrics

- **Response time / Cycle duration**: `duration_ms` captured via `time.perf_counter()` in `CleanupStats` and logged in `background_cleanup_completed` / `background_cleanup_failed` (`wishenka/wishlists/cleanup.py`).
- **Throughput / Batching**: `receipt_purged`, `reminder_purged`, `total_purged`, `batches`, and `batch_size` logged in `notice_outbox_purged` (`wishenka/notices/store.py`).
- **Error rate**: `receipt_notice_purge_failed` (`WARNING`) and `background_cleanup_failed` (`ERROR`) events.

### Business Metrics

- Retention purge counts (`birthdays_purged`, `bot_destinations_purged`, `receipt_keys_purged`) returned in `CleanupStats` and logged in `notice_retention_records_purged` and `background_cleanup_completed`.

### System Health Metrics

- **Component status**: `background_worker_started` and `background_worker_stopped` lifecycle events in `wishenka/wishlists/cleanup.py`.

## Monitoring Integration

Integration with monitoring systems:
- [ ] Prometheus metrics (not used in this repository; structured logs + `CleanupStats` are used)
- [ ] Grafana dashboards
- [ ] Alerting rules
- [x] Log aggregation (structured `extra` fields with `event` names compatible with JSON log shippers)

## Validation Results

- [x] Logs are correctly formatted (verified `extra` dicts and format strings in `wishenka/notices/store.py`, `wishenka/wishlists/cleanup.py`, `wishenka/wishlists/store.py`)
- [x] Metrics/stats are collected correctly (`CleanupStats` and batch counters)
- [x] Logging works in error scenarios (`receipt_notice_purge_failed`, `background_cleanup_failed`)
- [x] Large data structures are not logged (only scalar counts, IDs, `duration_ms`, and `error_class`)

## Notes

- No production code edits were needed for Step 6 because all retention purge paths, cleanup cycles, and skip-suppression updates already emit structured logs with scalar operational context.
