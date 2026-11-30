# WISHENKA-329: Configurable User Storage Busy Timeout and Unified Error Handling

## Research

Inspected the existing codebase and architectural documentation:

- [`wishenka/users/store.py`](../../wishenka/users/store.py):
  - `UserStore.__init__` currently hardcodes `connect_args={"timeout": 5}` and calls `configure_immediate_transactions(self.engine.sync_engine)` without passing `busy_timeout_ms`.
  - `UserStore.initialize` hardcodes `PRAGMA busy_timeout=5000` when configuring WAL mode on self-managed engines.
  - `_immediate` and `initialize` duplicate identical `except SQLAlchemyError as exc:` blocks that call `is_sqlite_busy(exc)`, log `user_store_busy` (warning) or `user_store_error` (error), and raise `UserStoreBusyError` or `RuntimeError`. `_read` also repeats the `is_sqlite_busy(exc)` warning + `UserStoreBusyError` branch while re-raising non-busy `SQLAlchemyError`.
- [`wishenka/sqlite.py`](../../wishenka/sqlite.py):
  - `configure_immediate_transactions(sync_engine: Engine, *, busy_timeout_ms: int = 5000) -> None` already accepts `busy_timeout_ms` and applies `PRAGMA busy_timeout={int(busy_timeout_ms)}` on both `connect` and `begin` events.
- [`wishenka/web/app.py`](../../wishenka/web/app.py):
  - `install_inventory_busy_handler(app: FastAPI)` registers `@app.exception_handler(InventoryBusyError)` returning `JSONResponse(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, content={"detail": str(exc)})` and is called from `create_app()`.
- [`wishenka/web/routes/auth.py`](../../wishenka/web/routes/auth.py) and [`wishenka/web/routes/profile.py`](../../wishenka/web/routes/profile.py):
  - `auth_telegram`, `update_locale`, and `update_profile_birthdate` catch `UserStoreBusyError`, emit route-specific structured warning logs (`auth_user_store_busy`, `locale_user_store_busy`, `birthdate_user_store_busy`), and construct `HTTPException(status_code=503, detail=str(err))`.
  - Other routes using `UserStore` (e.g., `get_profile_preferences`, `update_global_notifications`) lack per-route `UserStoreBusyError` handlers and would currently surface HTTP 500 if `UserStoreBusyError` were raised.
- [`tests/test_user_store_concurrency_repro.py`](../../tests/test_user_store_concurrency_repro.py):
  - Explicitly verifies `user_store_busy` / `user_store_error` in `wishenka.users` and `auth_user_store_busy` (`wishenka.auth`), `locale_user_store_busy` (`wishenka.web.profile`), and `birthdate_user_store_busy` (`wishenka.web.profile`) with `status_code=503`.

## Implementation Plan

1. **Configurable `busy_timeout_ms` in `UserStore`**:
   - Add keyword-only parameter `busy_timeout_ms: int = 5000` to `UserStore.__init__`.
   - Validate `busy_timeout_ms` (reject `bool`, non-`int`, or `<= 0` with `ValueError`).
   - Propagate `self._busy_timeout_ms` to:
     - `create_async_engine(..., connect_args={"timeout": self._busy_timeout_ms / 1000})`
     - `configure_immediate_transactions(self.engine.sync_engine, busy_timeout_ms=self._busy_timeout_ms)`
     - `initialize()` `PRAGMA busy_timeout={self._busy_timeout_ms}`
2. **Unified error-translation helpers in `wishenka/users/store.py`**:
   - Extract `_raise_if_busy(exc: SQLAlchemyError, *, operation: str) -> None` to log `user_store_busy` and raise `UserStoreBusyError`.
   - Extract `_raise_storage_error(exc: SQLAlchemyError, *, operation: str) -> NoReturn` calling `_raise_if_busy` and otherwise logging `user_store_error` and raising `RuntimeError("User storage operation failed")`.
   - Use `_raise_storage_error` in `_immediate` and `initialize`, and `_raise_if_busy` in `_read`.
3. **Centralized `UserStoreBusyError` HTTP 503 handler in `wishenka/web/app.py`**:
   - Add `install_user_store_busy_handler(app: FastAPI) -> None` (sharing a common busy-exception registration helper with `install_inventory_busy_handler` to avoid duplicate handler boilerplate) and install it in `create_app()`.
   - Simplify `except UserStoreBusyError:` blocks in `wishenka/web/routes/auth.py` and `wishenka/web/routes/profile.py` to log their route-specific structured warning event and re-raise `UserStoreBusyError` so the centralized handler produces the HTTP 503 `JSONResponse`.

**Mandatory — Failing Repro (next Step 3):**
Write an automated red test module `tests/test_wishenka_329_user_store_busy_config_repro.py` (with `@pytest.mark.timeout(...)` per `do-testing`) before any production edits:
- **Test 1 (`busy_timeout_ms` configurability & fast lock timeout)**: Instantiate `UserStore(url, busy_timeout_ms=50)`, initialize it, hold an external `sqlite3` `BEGIN IMMEDIATE` lock on the database file, and invoke `user_store.upsert_user(...)`. Assert `UserStoreBusyError` is raised in well under 1 second (e.g., `< 1.0s`, proving the 5000 ms hardcoded wait is not used). Currently fails with `TypeError: UserStore.__init__() got an unexpected keyword argument 'busy_timeout_ms'`.
- **Test 2 (`busy_timeout_ms` validation)**: Assert `UserStore(url, busy_timeout_ms=0)`, `busy_timeout_ms=-10`, and `busy_timeout_ms=True` raise `ValueError`. Currently fails with `TypeError` for unexpected keyword argument.
- **Test 3 (centralized HTTP 503 for uncaught `UserStoreBusyError` on web routes)**: Monkeypatch `UserStore.get_by_telegram_id` to raise `UserStoreBusyError` and call `GET /api/profile/preferences` via `TestClient`. Assert HTTP `503` with `{"detail": "User service is temporarily busy; please retry"}`. Currently fails because no centralized `UserStoreBusyError` exception handler is registered (returns 500 / raises unhandled exception).
- **Sequencing**: Inspect tests/fixtures → write red test file and run `pytest` to confirm failure → implement Step 4 changes → re-run red tests and existing `tests/test_user_store_concurrency_repro.py`, auth, and profile suites until green.

## Architecture

### System Module Diagram

```mermaid
flowchart LR
    Routes["Web Routes (auth, profile, ...)"] -->|"calls"| UserStore["UserStore (wishenka/users/store.py)"]
    UserStore -->|"configures timeout"| SQLiteHelper["configure_immediate_transactions (wishenka/sqlite.py)"]
    UserStore -->|"translates SQLAlchemyError"| ErrorHelpers["_raise_if_busy / _raise_storage_error"]
    ErrorHelpers -->|"raises UserStoreBusyError"| Routes
    Routes -->|"re-raises or uncaught UserStoreBusyError"| BusyHandler["install_user_store_busy_handler (wishenka/web/app.py)"]
    BusyHandler -->|"HTTP 503 JSONResponse"| Client["HTTP Client"]
```

### Modules and Responsibilities

1. **Storage Layer (`wishenka/users/store.py`)**:
   - Owns `UserStore` lifecycle, SQLite engine/pragma configuration (`busy_timeout_ms`), transactional execution (`_immediate`, `_read`), and storage error translation (`_raise_if_busy`, `_raise_storage_error`).
2. **SQLite Transaction Helper (`wishenka/sqlite.py`)**:
   - Already owns `configure_immediate_transactions(sync_engine, *, busy_timeout_ms=5000)` and `is_sqlite_busy(exc)`. Reused without modification.
3. **Web Application Factory (`wishenka/web/app.py`)**:
   - Registers centralized FastAPI exception handlers (`install_inventory_busy_handler`, `install_user_store_busy_handler`) via a shared internal helper so all busy exceptions map uniformly to HTTP 503 `JSONResponse`.
4. **Web Route Modules (`wishenka/web/routes/auth.py`, `wishenka/web/routes/profile.py`)**:
   - Retain route-specific structured warning logs (`auth_user_store_busy`, `locale_user_store_busy`, `birthdate_user_store_busy`) and re-raise `UserStoreBusyError` instead of duplicating `HTTPException(503)` construction.

### Module Interaction Scheme

1. Caller instantiates `UserStore(database_url, busy_timeout_ms=...)` (default `5000`).
2. `UserStore.__init__` validates `busy_timeout_ms > 0`, passes `timeout=busy_timeout_ms / 1000` to `create_async_engine`, and passes `busy_timeout_ms` to `configure_immediate_transactions`.
3. `UserStore.initialize()` applies `PRAGMA busy_timeout={self._busy_timeout_ms}` and delegates `SQLAlchemyError` to `_raise_storage_error`.
4. `_immediate()` and `_read()` delegate `SQLAlchemyError` to `_raise_storage_error` / `_raise_if_busy`, raising `UserStoreBusyError` on `SQLITE_BUSY`.
5. In web requests, routes with route-level observability log their `*_user_store_busy` warning and re-raise `UserStoreBusyError`; routes without per-route handlers let `UserStoreBusyError` propagate directly.
6. FastAPI's `install_user_store_busy_handler` intercepts `UserStoreBusyError` and returns `JSONResponse(status_code=503, content={"detail": str(exc)})`.

### Architectural Patterns and Justification

- **Dependency / Configuration Injection**: Passing `busy_timeout_ms` as an explicit constructor parameter with a safe production default (`5000`) allows fast deterministic testing without global state or monkeypatching internals.
- **Single-Responsibility Error Translation Helpers**: Extracting `_raise_if_busy` and `_raise_storage_error` eliminates three-way duplication across `_immediate`, `_read`, and `initialize` while preserving `_read`'s distinct non-busy exception behavior.
- **Centralized FastAPI Exception Handler**: Mirrors the existing `install_inventory_busy_handler` pattern in `wishenka/web/app.py`, guaranteeing HTTP 503 across all endpoints while keeping route-level structured logging intact.

### Main Interfaces

- `UserStore.__init__(self, database_url: str, *, engine: AsyncEngine | None = None, busy_timeout_ms: int = 5000) -> None`
- `UserStore._raise_if_busy(exc: SQLAlchemyError, *, operation: str) -> None` (static/module helper)
- `UserStore._raise_storage_error(exc: SQLAlchemyError, *, operation: str) -> NoReturn` (static/module helper)
- `install_user_store_busy_handler(app: FastAPI) -> None` in `wishenka/web/app.py`

## Q&A

- **Q**: Should `except UserStoreBusyError` blocks in `auth.py` and `profile.py` be completely deleted?
  **A**: No — existing observability tests (`tests/test_user_store_concurrency_repro.py`) assert route-specific warning events (`auth_user_store_busy`, `locale_user_store_busy`, `birthdate_user_store_busy`). Those `except` blocks should log the warning and `raise` (re-raise `UserStoreBusyError`), delegating HTTP 503 response creation to `install_user_store_busy_handler(app)`.
- **Q**: Does `wishenka/sqlite.py` need changes?
  **A**: No. `configure_immediate_transactions` already accepts `busy_timeout_ms: int = 5000`.
