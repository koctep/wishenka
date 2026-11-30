# WISHENKA-260: Observability Implementation

## Logging Implementation

No new production logging was added in `WISHENKA-260`. The send-time re-authorization path in `wishenka/notices/reminders.py` already emits structured privacy-safe logging for suppressed notices.

### Existing Logs Verified

- **DEBUG**: `wishenka/notices/reminders.py` (`claim_reminder`, lines 366–377) on logger `wishenka.wishlists.notices` — logs `"Service notice skipped: kind=%s reason=%s"` with structured `extra` fields when `_event_authorized(conn, row)` returns `False` (lines 292–301, appending `reason="unauthorized"`):
  - `event`: `"service_notice_skipped"`
  - `outbox_id`: `int(row["id"])`
  - `kind`: `str(row["kind"])` (e.g. `"item_quantity_overbooked"`)
  - `reason`: `"unauthorized"` (or `"ineligible"` for delivery/setting skips)

### Log Structure

- Structured logs: yes (`extra` dict on `logging.Logger.debug`)
- Includes context: yes (`event`, `outbox_id`, `kind`, `reason`) without any private identifiers or titles (`user_id`, `chat_id`, `wishlist_id`, `item_id`, `receipt_id`, `giver_user_id`, `event_type`, list/item titles are excluded)
- Log levels: `DEBUG`

## Metrics Implementation (if applicable)

N/A — no new metrics were added for this verification/test task.

## Monitoring Integration

N/A — existing structured log aggregation covers `wishenka.wishlists.notices` (`service_notice_skipped`).

## Validation Results

- [x] Logs are correctly formatted — verified via `caplog` in `tests/test_wishenka_260_overbooked_reauth.py` (`_assert_suppressed_unauthorized` checks `event="service_notice_skipped"`, `kind="item_quantity_overbooked"`, `reason="unauthorized"` across all 4 suppression scenarios)
- [x] Large data structures are not logged — `_assert_no_private_leak` in `tests/test_wishenka_260_overbooked_reauth.py` asserts absence of `_FORBIDDEN_LOG_KEYS` (`receipt_id`, `item_id`, `wishlist_id`, `event_type`, `giver_user_id`, `user_id`, `chat_id`), user IDs, and secret list/item titles
- [x] Test execution: `.venv/bin/pytest tests/test_wishenka_260_overbooked_reauth.py -q` — `5 passed`

## Notes

- In `refresh_reminder` (`wishenka/notices/reminders.py:399-400`), failing `_event_authorized(conn, row)` returns `None` silently before send without an additional log record; `claim_reminder` covers the outbox transition to `status='skipped'` with `service_notice_skipped`.
