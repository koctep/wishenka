# WISHENKA-257: Technical Debt Analysis

**Blocker Summary:** **0 BLOCKERS** identified. All changed and added test modules (`tests/test_wishenka_257_repro.py`, `tests/test_wishenka_183_repro.py`) declare `pytestmark = pytest.mark.timeout(30)`, all terminal outbox `UPDATE` transitions stamp `updated_at`, and `EXPLAIN QUERY PLAN` verifies indexed range seeks on both outbox tables.

## Shortcuts Taken

1. **`reminder_outbox.updated_at` remains nullable (`INTEGER`) instead of `NOT NULL`** — **NON-BLOCKER** (Priority: Medium)
   - **Location:** `wishenka/wishlists/alembic/versions/add_outbox_retention_indexes.py` (lines 22–28)
   - **Details:** Rather than rebuilding `reminder_outbox` in SQLite (which carries foreign-key considerations) to enforce `updated_at INTEGER NOT NULL`, the migration backfills existing `NULL` rows via `UPDATE reminder_outbox SET updated_at = COALESCE(claimed_at, next_attempt_at) WHERE updated_at IS NULL` and relies on application writers to always populate `updated_at`.
   - **Risk:** After removing `COALESCE(updated_at, next_attempt_at)` from `NoticeStore._purge_batch` (`wishenka/notices/store.py:431`), any future writer or manual SQL inserting a `reminder_outbox` row with `updated_at IS NULL` will never be purged by retention cleanup.

## Code Quality Issues

1. **Stale test function name in `tests/test_wishenka_183_repro.py`** — **NON-BLOCKER** (Priority: Low)
   - **Location:** `tests/test_wishenka_183_repro.py:180` (`test_reminder_outbox_has_updated_at_column_index_and_coalesce_retention`)
   - **Details:** The test was updated to assert direct `updated_at` filtering without `COALESCE` fallback (`rem:null-old` preserved), but the function name still contains `_coalesce_retention`.

2. **Non-terminal `UPDATE` path in `NoticeStore.claim` omits `updated_at`** — **NON-BLOCKER** (Priority: Low)
   - **Location:** `wishenka/notices/store.py:182-186`
   - **Details:** When `reserve_permit(...)` returns `False`, `UPDATE notification_outbox SET next_attempt_at=:next WHERE id=:id AND status='pending'` reschedules the `pending` row without updating `updated_at`. Because this only touches `pending` rows (not terminal `('sent', 'skipped', 'failed')` rows), it has no impact on retention purging, but updating `updated_at` would make all `notification_outbox` `UPDATE` statements consistent.

3. **Heterogeneous `updated_at` types across outbox tables** — **NON-BLOCKER** (Priority: Low)
   - **Location:** `wishenka/wishlists/store.py:1684,1693`
   - **Details:** `notification_outbox.updated_at` stores ISO-8601 `TEXT` (`_format_dt(now_dt)`) whereas `reminder_outbox.updated_at` stores Unix epoch `INTEGER` (`int(now_dt.timestamp())`). Pre-existing schema choice, surfaced where both tables are updated together on promise completion.

## Missing Tests

- **Timeout markers:** Verified `pytestmark = pytest.mark.timeout(30)` is present in both `tests/test_wishenka_257_repro.py` (line 25) and `tests/test_wishenka_183_repro.py` (line 16).
- **Migration backfill & downgrade unit test for `add_outbox_retention_indexes`** — **NON-BLOCKER** (Priority: Low)
  - **Location:** `wishenka/wishlists/alembic/versions/add_outbox_retention_indexes.py`, `tests/test_wishenka_257_repro.py`
  - **Details:** `tests/test_wishenka_257_repro.py` verifies the final schema and `EXPLAIN QUERY PLAN` after `open_store`, but does not explicitly seed a `reminder_outbox` row with `updated_at IS NULL` prior to `add_outbox_retention_indexes.upgrade()` to assert the `COALESCE(claimed_at, next_attempt_at)` backfill, nor directly test `downgrade()` dropping `idx_notification_outbox_status_updated`.
- **Query plan check on populated tables** — **NON-BLOCKER** (Priority: Low)
  - **Location:** `tests/test_wishenka_257_repro.py:71-130`
  - **Details:** `EXPLAIN QUERY PLAN` assertions run against empty tables; adding a populated-table fixture with retained non-expired terminal rows would confirm plan stability under non-empty SQLite statistics.

## Performance Concerns

1. **Temporary B-tree sort for `ORDER BY id LIMIT :batch_size` across `status IN (...)`** — **NON-BLOCKER** (Priority: Low)
   - **Location:** `wishenka/notices/store.py:414-443`
   - **Details:** Both `_purge_batch` subqueries use `WHERE updated_at <= ... AND status IN ('sent', 'skipped', 'failed') ORDER BY id LIMIT :batch_size`. Because the index is `(status, updated_at)` and `status` uses an `IN (...)` list, SQLite seeks each status range and uses a temporary B-tree to sort matching `id`s before applying `LIMIT :batch_size`. In steady-state periodic cleanup this is fast because expired row counts are small; during a large backlog catch-up, each batch still sorts all currently expired rows before deleting `batch_size` of them.

## Follow-up Tasks

- **[NON-BLOCKER | Priority: Medium]** [WISHENKA-370](https://pypost.atlassian.net/browse/WISHENKA-370) Enforce `NOT NULL` on `reminder_outbox.updated_at` in a future schema-cleanup migration (with table rebuild) once all legacy fixtures/writers are confirmed populated.
- **[NON-BLOCKER | Priority: Low]** Rename `test_reminder_outbox_has_updated_at_column_index_and_coalesce_retention` in `tests/test_wishenka_183_repro.py:180` to reflect direct `updated_at` retention without `COALESCE`.
- **[NON-BLOCKER | Priority: Low]** Add `updated_at` to the `reserve_permit` deferral `UPDATE` in `wishenka/notices/store.py:182-186` for full write-path consistency.
- **[NON-BLOCKER | Priority: Low]** Add a targeted migration test verifying `add_outbox_retention_indexes.upgrade()` backfills `reminder_outbox.updated_at IS NULL` and `downgrade()` drops `idx_notification_outbox_status_updated`.
