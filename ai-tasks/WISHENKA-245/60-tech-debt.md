# WISHENKA-245: Technical Debt Analysis

No production or test code was modified in `WISHENKA-245` (verification-only task; the `_Broken.purge_finished` signature fix was already present on `HEAD` from commit `5df3877`). All `tests/test_receipt_notices_extra.py` tests have an explicit module-level `pytestmark = pytest.mark.timeout(60)` marker (no `do-testing` timeout blocker).

## Shortcuts Taken

- **Test double signature & `Any` cast in `tests/test_receipt_notices_extra.py` (`_Broken.purge_finished`)**:
  - `test_cleanup_cycle_survives_a_failing_notice_purge` (`tests/test_receipt_notices_extra.py:93-101`) defines `_Broken.purge_finished(self, threshold: datetime, **_extra: object)` and passes `broken: Any = _Broken()` into `run_cleanup_cycle(..., notice_store=broken)`.
  - Using `**_extra: object` and `Any` suppresses static type checking against `NoticeStore.purge_finished(threshold, *, now=..., reminder_threshold=..., batch_size=...)` and omits `purge_retention_records(...)`, relying on `purge_finished` raising before `purge_retention_records` is called in `wishenka/wishlists/cleanup.py:42-51`.

## Code Quality Issues

- **Concrete `NoticeStore` type on `run_cleanup_cycle` / `_purge_notices` (`wishenka/wishlists/cleanup.py:35-37, 66-71`)**:
  - `run_cleanup_cycle` and `_purge_notices` type-hint `notice_store: NoticeStore | None` instead of a narrow `Protocol` (e.g., `_NoticePurger` with `purge_finished` and `purge_retention_records`), which forces test doubles to cast to `Any`.
- **Shared `try/except` for `purge_finished` and `purge_retention_records` (`wishenka/wishlists/cleanup.py:41-63`)**:
  - `_purge_notices` wraps both `notice_store.purge_finished(...)` and `notice_store.purge_retention_records(...)` in a single `try/except Exception`. If `purge_finished` succeeds and `purge_retention_records` raises, the `receipt_notice_rows_purged` info log for the already-committed outbox purge is skipped and the warning still logs `event="receipt_notice_purge_failed"`.

## Missing Tests

- **`purge_retention_records` failure isolation in `tests/test_receipt_notices_extra.py`**:
  - `test_cleanup_cycle_survives_a_failing_notice_purge` only exercises a failure in `purge_finished`; there is no test verifying cleanup-cycle survival and logging when `purge_finished` succeeds and `purge_retention_records` raises.

## Performance Concerns

- **Unbounded single-transaction deletes in `NoticeStore.purge_retention_records` (`wishenka/notices/store.py:448-503`)**:
  - Unlike `NoticeStore.purge_finished` (`wishenka/notices/store.py:338-394`), which deletes terminal outbox rows in bounded `DEFAULT_PURGE_BATCH_SIZE = 500` batches, `purge_retention_records` deletes all expired rows from `birthday_entries`, `bot_destinations`, and `notice_receipt_keys` in a single `BEGIN IMMEDIATE` transaction without a `LIMIT`, which could hold the SQLite write lock longer if a large backlog accumulates.

## Follow-up Tasks

- `NON-BLOCKER`: Extract a `Protocol` for the notice purge dependency in `wishenka/wishlists/cleanup.py` so `_Broken` in `tests/test_receipt_notices_extra.py` can be statically typed without `Any` or `**_extra: object`, and add a test case for `purge_retention_records` failure isolation.
- `NON-BLOCKER`: Consider batching deletes in `NoticeStore.purge_retention_records` (`wishenka/notices/store.py`) similarly to `NoticeStore.purge_finished` if retention tables grow large.
