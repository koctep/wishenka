# WISHENKA-329: Technical Debt Analysis

## Shortcuts Taken

- **`Settings` does not expose `busy_timeout_ms` for `create_app()`**: `UserStore.__init__` (`wishenka/users/store.py`) accepts `busy_timeout_ms: int = 5000`, which satisfies direct caller and test configuration, while `create_app()` in `wishenka/web/app.py` still instantiates `UserStore(settings.database_url)` with the default `5000` ms. Adding an environment-backed `Settings` field was out of scope for `WISHENKA-329`.
- **External `engine` skips `busy_timeout_ms` application**: When `UserStore(..., engine=...)` is constructed with an externally managed `AsyncEngine`, `self._external_engine` is `True` and `UserStore` does not call `create_async_engine`, `configure_immediate_transactions`, or `initialize()` WAL/`PRAGMA busy_timeout` setup. This is intentional because the caller owns external engine configuration.
- **Sibling store unchanged**: `wishenka/wishlists/store.py` still hardcodes `PRAGMA busy_timeout = 5000` (explicitly out of scope per `ai-tasks/WISHENKA-329/10-requirements.md`).

## Code Quality Issues

- **Route-level `except UserStoreBusyError` logging blocks retained**: Per `ai-tasks/WISHENKA-329/20-architecture.md`, `auth_telegram` (`wishenka/web/routes/auth.py`) as well as `update_profile_locale` and `update_profile_birthdate` (`wishenka/web/routes/profile.py`) retain `try ... except UserStoreBusyError:` blocks to emit route-specific structured warning events (`auth_user_store_busy`, `locale_user_store_busy`, `birthdate_user_store_busy`) before re-raising to `install_user_store_busy_handler(app)`. Other routes (e.g., `GET /api/profile/preferences`) rely solely on `UserStore._raise_if_busy` (`user_store_busy`) and `install_user_store_busy_handler`.
- **Static analysis & formatting**: `make analyze` (`ruff check`, `ruff format --check`, `mypy`) passed with 0 errors across all 320 files (`ai-tasks/WISHENKA-329/40-code-cleanup.md`).

## Missing Tests

- **`UserStore.initialize()` non-busy `SQLAlchemyError` path**: `_raise_storage_error` is shared between `_immediate` and `initialize()`. Error translation in `_immediate` is exercised by `tests/test_user_store_concurrency_repro.py`, while a non-busy `SQLAlchemyError` during `initialize()` pragma setup is not directly unit-tested.
- **Timeout markers**: All tests in `tests/test_wishenka_329_user_store_busy_config_repro.py` have explicit timeout markers (`pytestmark = pytest.mark.timeout(30)`), complying with `do-testing`.

## Performance Concerns

- None introduced. Making `busy_timeout_ms` configurable allows lock-contention tests to run with short timeouts (e.g., `50` ms) instead of waiting `5000` ms per assertion (`tests/test_wishenka_329_user_store_busy_config_repro.py` runs 5 tests in `0.60s`), while preserving the `5000` ms default in production.

## Follow-up Tasks

- **Optional**: Expose a `user_store_busy_timeout_ms` setting in `wishenka/config.py` and pass it from `create_app()` (`wishenka/web/app.py`) if runtime tuning via environment variables is desired — Jira: [WISHENKA-376](https://pypost.atlassian.net/browse/WISHENKA-376).
- **Optional**: Add a targeted unit test covering `UserStore.initialize()` raising `RuntimeError` on a non-busy `SQLAlchemyError` via `_raise_storage_error` — Jira: [WISHENKA-377](https://pypost.atlassian.net/browse/WISHENKA-377).
- **Pre-existing unrelated test failures** (observed in `make test` during Step 5):
  - `NON-BLOCKER — pre-existing`: `tests/test_wishenka_60_repro.py::test_purge_finished_cleans_terminal_reminder_outbox_rows` — Jira: [WISHENKA-372](https://pypost.atlassian.net/browse/WISHENKA-372)
  - `NON-BLOCKER — pre-existing`: `tests/test_wishenka_181_observability.py::test_retention_purge_and_cleanup_cycle_structured_logging` — Jira: [WISHENKA-372](https://pypost.atlassian.net/browse/WISHENKA-372)
