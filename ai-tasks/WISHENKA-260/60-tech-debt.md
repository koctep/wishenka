# WISHENKA-260: Technical Debt Analysis

## Shortcuts Taken

1. **Direct `reminder_outbox` row deletion in test setup/teardown (`NON-BLOCKER`, Priority: Low)**
   - In `tests/test_wishenka_260_overbooked_reauth.py` (`_seed_overbooked_notice` at L122 and each test at L164, L182, L202, L216), unrelated outbox rows (e.g., `item_updated`, `reservation_confirmation`) are removed via `sql_exec(db, "DELETE FROM reminder_outbox WHERE kind != 'item_quantity_overbooked'")`.
   - This isolates `item_quantity_overbooked` assertions in `FakeNoticeSender.calls` and `caplog`, but couples the tests to the `reminder_outbox` schema and avoids testing mixed-queue draining.

2. **Cross-module import of private test helpers (`NON-BLOCKER`, Priority: Low)**
   - `tests/test_wishenka_260_overbooked_reauth.py` (L32-L33) imports `_verify_start` from `tests.test_notice_delivery_repro` and `_Env` from `tests.test_receipt_notices` instead of using shared helpers in `tests/notice_support.py` or `tests/receipt_support.py`.

## Code Quality Issues

1. **Duplicated authorization and recipient-privacy predicates in `wishenka/notices/reminders.py` (`NON-BLOCKER`, Priority: Medium — tracked in `WISHENKA-262`)**
   - `_event_authorized` (`wishenka/notices/reminders.py#L96-L165`) repeats `r.status IN ('active','purchased')`, `(i.recipient_user_id IS NULL OR i.recipient_user_id<>:user)`, and `(l.is_collaborative=1 OR l.owner_id<>:user)` across `reservation_confirmation` (L104-L113), `item_quantity_overbooked` (L117-L131), and `receipt_reverted`/`receipt_increased` (L134-L147).
   - `_resolve_live_reminder_content` (`wishenka/notices/reminders.py#L222-L229`) repeats a similar reservation/recipient/collaborative check.
   - Refactoring and deduplicating overbooking and authorization logic is already scoped out to `WISHENKA-262`.

2. **Duplicated list-level notification override lookup and misleading parameter name (`NON-BLOCKER`, Priority: Low)**
   - Both `claim_reminder` (`wishenka/notices/reminders.py#L312-L321`) and `refresh_reminder` (`wishenka/notices/reminders.py#L403-L412`) duplicate the `wl_list_notification_settings` query.
   - In `refresh_reminder` (L407-L409), the SQL parameter is named `:kind` (`AND event_type=:kind`) even though it is bound to `category`, unlike `claim_reminder` (L316) which uses `:category`.

3. **Asymmetric skip handling between `claim_reminder` and `refresh_reminder` (`NON-BLOCKER`, Priority: Low)**
   - `claim_reminder` (`wishenka/notices/reminders.py#L292-L301`, L366-L377) marks unauthorized rows `status='skipped'` and emits `service_notice_skipped` (`reason='unauthorized'`).
   - `refresh_reminder` (`wishenka/notices/reminders.py#L399-L421`) returns `None` when `_event_authorized` returns `False` (or when settings/content fail), leaving status settlement and any skip logging to the caller (`NoticeWorker`).

## Missing Tests

> Note: `tests/test_wishenka_260_overbooked_reauth.py#L38` sets `pytestmark = pytest.mark.timeout(30)`, satisfying the `do-testing` timeout marker requirement (no `BLOCKER`).

1. **`refresh_reminder` TOCTOU window for `item_quantity_overbooked` (`NON-BLOCKER`, Priority: Medium)**
   - `tests/test_wishenka_260_overbooked_reauth.py` exercises suppression during `claim_reminder` via `worker.run_once`, but does not test a state change occurring *after* `claim_reminder` transitions a row to `'sending'` and *before* `refresh_reminder` (`wishenka/notices/reminders.py#L399-L400`) re-checks `_event_authorized`.

2. **Multi-giver partial suppression and isolation (`NON-BLOCKER`, Priority: Medium — related to `WISHENKA-261`)**
   - All tests in `tests/test_wishenka_260_overbooked_reauth.py` seed a single giver (`GIFTER_ID`). There is no test verifying that when one giver's reservation is cancelled (or that giver becomes recipient) while a second giver remains active on an still-overbooked item, only the unauthorized giver is skipped (`unauthorized`) while the active giver still receives the notice.

3. **Purchased reservations, `received_quantity > 0`, and archived wishlists (`NON-BLOCKER`, Priority: Low)**
   - `_event_authorized` (`wishenka/notices/reminders.py#L121-L128`) allows `l.status IN ('active', 'archived')`, `r.status IN ('active', 'purchased')`, and includes `i.received_quantity` in the overbooking sum. `tests/test_wishenka_260_overbooked_reauth.py` only tests `active` wishlists and `active` reservations with `received_quantity == 0`.

## Performance Concerns

1. **Per-row sequential queries inside `claim_reminder` write transaction (`NON-BLOCKER`, Priority: Low)**
   - `claim_reminder` (`wishenka/notices/reminders.py#L276-L363`) selects up to 100 pending rows and runs up to 5 sequential queries per row (`_event_authorized`, `_fetch_first_with_locale_fallback`, `_read_user_setting`, `_resolve_live_reminder_content`, and `wl_list_notification_settings`) inside a single `store.transaction(...)` until one row is claimed or the batch is exhausted.
   - For `item_quantity_overbooked`, `_event_authorized` also executes a correlated `SUM(r2.quantity)` subquery on `wl_reservations` (L125-L128). At current single-instance SQLite scale this is acceptable, but high outbox backlog with many rate-limited or skipped rows could increase write-lock hold time.

## Follow-up Tasks

- `NON-BLOCKER` | **Priority: Medium** — Deduplicate `_event_authorized` / `_resolve_live_reminder_content` reservation-and-recipient SQL predicates and list-override lookup in `wishenka/notices/reminders.py` (already tracked in **WISHENKA-262**).
- `NON-BLOCKER` | **Priority: Medium** — Add multi-giver privacy and partial-suppression coverage for `item_quantity_overbooked` (partially overlaps **WISHENKA-261**).
- `NON-BLOCKER` | **Priority: Medium** — [WISHENKA-371](https://pypost.atlassian.net/browse/WISHENKA-371) Add a test for `refresh_reminder` TOCTOU suppression when `item_quantity_overbooked` becomes unauthorized after `claim_reminder` and before send.
- `NON-BLOCKER` | **Priority: Low** — Move `_verify_start` and `_Env` (or equivalent setup helpers) into `tests/notice_support.py` so `tests/test_wishenka_260_overbooked_reauth.py` does not import private symbols from other test modules, and fix `:kind` -> `:category` parameter naming in `wishenka/notices/reminders.py#L407-L409`.
