# WISHENKA-260: Verify Re-authorization of Overbooking Notifications

## Research

Inspection of the production notification pipeline and existing test suite shows:

1. **Event Enqueuing (`wishenka/wishlists/service.py`, `wishenka/notices/events.py`)**:
   - In `WishlistService.update_wish_item` (`wishenka/wishlists/service.py#L1143-L1167`), when `quantity_delta < 0` and `item.received_quantity + item.reserved_quantity > item.quantity`, a `SharedEvent("item_quantity_overbooked", wl.id, item.id, ...)` is emitted for all `ACTIVE` / `PURCHASED` reservation givers who are not the designated recipient.
   - `EventProducer.record` (`wishenka/notices/events.py#L43-L95`) inserts `pending` rows into `reminder_outbox` with `kind='item_quantity_overbooked'` for each deliverable recipient.

2. **Send-Time Re-authorization & Skip Logging (`wishenka/notices/store.py`, `wishenka/notices/reminders.py`, `wishenka/notices/worker.py`)**:
   - `NoticeWorker.run_once` (`wishenka/notices/worker.py#L232-L256`) claims due service notices via `NoticeStore.claim_reminder(now)` -> `reminders.claim_reminder(...)` and immediately before sending calls `NoticeStore.refresh_reminder(reminder, now)` -> `reminders.refresh_reminder(...)`.
   - Both `claim_reminder` (`wishenka/notices/reminders.py#L292-L301`) and `refresh_reminder` (`wishenka/notices/reminders.py#L399-L400`) invoke `_event_authorized(conn, row)` (`wishenka/notices/reminders.py#L116-L133`).
   - For `kind == "item_quantity_overbooked"`, `_event_authorized` executes a live SQLite check requiring:
     - `l.status IN ('active', 'archived')` (blocks deleted wishlists — FR-4),
     - `r.status IN ('active', 'purchased')` (blocks cancelled promises — FR-1),
     - `(i.recipient_user_id IS NULL OR i.recipient_user_id <> :user)` (blocks givers who became the designated recipient — FR-3),
     - `(l.is_collaborative = 1 OR l.owner_id <> :user)`,
     - `(i.received_quantity + COALESCE((SELECT SUM(r2.quantity) FROM wl_reservations r2 WHERE r2.wish_item_id=i.id AND r2.status IN ('active','purchased')), 0)) > i.quantity` (blocks items whose required quantity was raised so they are no longer overbooked — FR-2).
   - When `_event_authorized` returns `False` during `claim_reminder`, the row is updated to `status='skipped'` and `claim_reminder` logs at `DEBUG` on `wishenka.wishlists.notices` (`wishenka/notices/reminders.py#L367-L377`) with `extra={"event": "service_notice_skipped", "outbox_id": reminder_id, "kind": kind, "reason": "unauthorized"}` — without including any wishlist title, item title, or user ID (FR-5).

3. **Existing Test Coverage Gaps**:
   - `tests/test_wishenka_218_repro.py` verifies quantity reduction and `item_quantity_overbooked` outbox queuing, but does not run `NoticeWorker` / `claim_reminder` to verify send-time re-authorization.
   - `tests/test_wishenka_60_observability.py` verifies `service_notice_skipped` for `item_updated` with `reason="ineligible"`, but does not cover `item_quantity_overbooked` or `reason="unauthorized"`.

4. **Conclusion on Production Code**:
   - Production code (`wishenka/notices/reminders.py`, `wishenka/notices/store.py`, `wishenka/notices/worker.py`) already implements all 4 re-authorization scenarios and the privacy-safe `unauthorized` skip log. No production defect or missing branch was found.

## Implementation Plan

1. **Test Suite Creation (`tests/test_wishenka_260_overbooked_reauth.py`)**:
   - Add a dedicated bounded async pytest module (`pytestmark = pytest.mark.timeout(30)`) using isolated `tmp_path` SQLite databases, `WishlistStore`, `WishlistService`, `NoticeStore`, `NoticeWorker`, and `FakeNoticeSender` (no live Telegram network calls).
   - Seed deliverable users (`owner`, `giver`, and optional second giver) and helper to queue `item_quantity_overbooked` by reducing item quantity below `received_quantity + reserved_quantity`.
   - Implement four scenario tests + observability assertions:
     1. `test_overbooked_suppressed_when_promise_cancelled`: Giver cancels their reservation (`service.cancel_reservation`) before `worker.run_once(now)`. Assert `sender.calls == []`, outbox row `status == 'skipped'`, `service_notice_skipped` log has `kind == "item_quantity_overbooked"` and `reason == "unauthorized"`, and no private titles/IDs appear in the log.
     2. `test_overbooked_suppressed_when_quantity_raised`: Owner raises `item.quantity` (`service.update_wish_item`) back to `>= received + reserved` before `worker.run_once(now)`. Assert `sender.calls == []`, outbox row `status == 'skipped'`, `reason == "unauthorized"`, and no private data leak.
     3. `test_overbooked_suppressed_when_giver_becomes_recipient`: On a collaborative wishlist, `recipient_user_id` is changed to the giver's ID (`service.update_wish_item(..., recipient_user_id=giver_id)`) before `worker.run_once(now)`. Assert `sender.calls == []`, outbox row `status == 'skipped'`, `reason == "unauthorized"`, and no private data leak.
     4. `test_overbooked_suppressed_when_wishlist_deleted`: Owner deletes the wishlist (`service.delete_wishlist`) before `worker.run_once(now)`. Assert `sender.calls == []`, outbox row `status == 'skipped'`, `reason == "unauthorized"`, and no private data leak.
   - Also verify a positive control or multi-giver check if helpful (e.g., if one giver cancels while another remains active and item is still overbooked, only the active giver receives the notice while the cancelled giver is skipped as `unauthorized`).

**Mandatory — Failing Repro (next Step 3):** `N/A — no behavioral change`. Production code in `wishenka/notices/reminders.py` (`_event_authorized` and `claim_reminder`) already enforces all four re-authorization conditions and logs `reason="unauthorized"` without private data leaks. This task closes the automated verification gap identified in `WISHENKA-218`; no production runtime behavior is being altered.

## Architecture

### System Module Diagram

```mermaid
flowchart LR
    WS[WishlistService.update_wish_item] -->|SharedEvent item_quantity_overbooked| EP[EventProducer.record]
    EP -->|INSERT pending| DB[(SQLite reminder_outbox)]
    NW[NoticeWorker.run_once] -->|claim_reminder| NS[NoticeStore]
    NS -->|delegates| REM[reminders.claim_reminder]
    REM -->|live state check| AUTH[_event_authorized]
    AUTH -->|False: cancelled / qty raised / recipient / deleted| SKIP[status=skipped + log reason=unauthorized]
    AUTH -->|True| SEND[refresh_reminder -> FakeNoticeSender / Telegram]
```

### Modules & Responsibilities

| Module | Responsibility | Changes in WISHENKA-260 |
| --- | --- | --- |
| `wishenka/wishlists/service.py` | Domain mutations (`update_wish_item`, `cancel_reservation`, `delete_wishlist`) and `SharedEvent` emission | None (existing) |
| `wishenka/notices/events.py` | `EventProducer.record` writes `pending` intents to `reminder_outbox` | None (existing) |
| `wishenka/notices/store.py` | `NoticeStore` transaction boundary delegating `claim_reminder`, `refresh_reminder`, `settle_reminder` | None (existing) |
| `wishenka/notices/reminders.py` | `_event_authorized`, `claim_reminder`, `refresh_reminder`, `service_notice_skipped` logging | None (existing) |
| `wishenka/notices/worker.py` | `NoticeWorker.run_once` orchestration of claim, refresh, delivery lock, and send | None (existing) |
| `tests/test_wishenka_260_overbooked_reauth.py` | Automated verification of all 4 re-authorization scenarios + `caplog` `unauthorized` & privacy checks | **New test file** |

### Module Interaction Scheme

1. Domain setup commits an `item_quantity_overbooked` row into `reminder_outbox` (`status='pending'`).
2. Before `NoticeWorker.run_once(now)` executes, the test performs a second domain mutation (cancel promise, raise quantity, assign giver as recipient, or delete wishlist).
3. `NoticeWorker.run_once(now)` calls `NoticeStore.claim_reminder(now)` -> `reminders.claim_reminder(...)`, which evaluates `_event_authorized(conn, row)` inside a `BEGIN IMMEDIATE` transaction.
4. `_event_authorized` returns `False`, transitioning the row to `status='skipped'` and emitting `service_notice_skipped` (`reason='unauthorized'`) on logger `wishenka.wishlists.notices` after commit.
5. `NoticeWorker` never invokes `NoticeSender.send`.

### Selected Architectural Patterns

- **Send-time Re-authorization (TOCTOU Guard)**: State is re-validated against live `wl_lists`, `wl_items`, and `wl_reservations` tables at both claim time (`claim_reminder`) and pre-send refresh (`refresh_reminder`) rather than trusting stale outbox intents.
- **Privacy-Safe Structured Logging**: Skip logs emit only `outbox_id`, `kind`, and `reason` (`unauthorized`), omitting wishlist titles, item titles, and user/chat IDs.
- **Bounded Isolated Test Pattern**: Uses `pytestmark = pytest.mark.timeout(30)`, per-test `tmp_path` SQLite DBs, `FakeNoticeSender`, and `caplog.at_level(logging.DEBUG, logger="wishenka.wishlists.notices")`.

### Main Interfaces

- `NoticeStore.claim_reminder(now: int) -> reminders.Reminder | None`
- `NoticeStore.refresh_reminder(claim: reminders.Reminder, now: int) -> reminders.Reminder | None`
- `NoticeWorker.run_once(now: int | None = None) -> int`
- `reminders._event_authorized(conn: AsyncConnection, row: Any) -> bool`

## Q&A

- **Q: Is any production code change needed for `WISHENKA-260`?**
  - **A**: No. Inspection of `wishenka/notices/reminders.py#L116-L133` and `#L292-L301` confirms all four scenarios are already enforced by `_event_authorized` and logged with `reason="unauthorized"`.
- **Q: Why does `NoticeWorker.run_once` use `claim_reminder` rather than `claim_next` for `item_quantity_overbooked`?**
  - **A**: `item_quantity_overbooked` is a `SharedEvent` persisted in `reminder_outbox` via `EventProducer.record`, whereas `claim_next` handles the legacy `notification_outbox` gift-receipt queue. `NoticeWorker.run_once` drains both queues, using `claim_reminder` / `refresh_reminder` for `reminder_outbox`.
