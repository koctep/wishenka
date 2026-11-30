# WISHENKA-347: Technical Debt Analysis

## Shortcuts Taken

- **Direct SQLite insert for legacy unauthorized history row**: In `tests/test_history_access_control.py::test_service_get_history_filters_unauthorized_and_deleted_and_respects_limit`, a raw `sqlite3.connect(db_path)` `INSERT INTO wl_view_history (user_id, wishlist_id, viewed_at)` statement is used to seed a pre-existing unauthorized history row for `stranger`. This is intentional because `WishlistService.record_view` fails closed for unauthorized users, so bypassing the service is necessary to reproduce legacy/unverified rows; however, it couples the test to the `wl_view_history` schema.
- **No production code changes or architectural deviations**: All additions in `tests/test_history_access_control.py` follow `10-requirements.md` and `20-architecture.md`, using `open_service` from `tests/receipt_support.py` and `WishlistService.in_memory()` with module-level `pytestmark = pytest.mark.timeout(30)`.

## Code Quality Issues

- No blocking code quality issues found.
- The four new tests (`test_service_record_view_allows_authorized_users_and_fails_closed`, `test_service_get_history_filters_unauthorized_and_deleted_and_respects_limit`, `test_service_remove_member_revokes_history_unless_share_access_retained`, and `test_service_in_memory_history_and_remove_member_fail_closed`) use inner `async def scenario()` + `asyncio.run(scenario())` blocks, matching the existing convention in `tests/test_history_access_control.py`.
- All tests in `tests/test_history_access_control.py` inherit the module-level `pytestmark = pytest.mark.timeout(30)` marker (compliant with `do-testing`).

## Missing Tests

- All scenarios specified in `10-requirements.md` and `20-architecture.md` for `WishlistService.record_view`, `WishlistService.get_history`, `WishlistService.remove_member`, and `WishlistService.in_memory()` fail-closed guards are covered.
- Minor non-blocking edge cases not directly exercised at the `open_service` boundary:
  - `WishlistService.record_view` when the authenticated user has no row in `users` (`repo.user_exists(...)` returns `False`).
  - `WishlistService.get_history` with boundary `limit` values (e.g., `limit=0`).

## Performance Concerns

- None. Each test uses an isolated `tmp_path` SQLite database (or `WishlistService.in_memory()`), and the full `tests/test_history_access_control.py` suite (18 tests) completes in ~2.34s.

## Follow-up Tasks

- `NON-BLOCKER — pre-existing`: `tests/test_wishenka_60_repro.py::test_purge_finished_cleans_terminal_reminder_outbox_rows` (`reminder_outbox` test failure observed during `make test`) — Jira: [WISHENKA-372](https://pypost.atlassian.net/browse/WISHENKA-372)
- `NON-BLOCKER — pre-existing`: `tests/test_wishenka_181_observability.py::test_retention_purge_and_cleanup_cycle_structured_logging` (`reminder_outbox` test failure observed during `make test`) — Jira: [WISHENKA-372](https://pypost.atlassian.net/browse/WISHENKA-372)
