# WISHENKA-329: Configurable User Storage Busy Timeout and Unified Error Handling

## Goals

Reduce operational maintenance cost, improve test suite execution speed, and ensure consistent user-facing availability behavior when user storage experiences transient lock contention:

1. **Configurable lock wait tolerance**: Allow callers and test suites to configure how long user storage waits on a locked database before reporting a temporary busy condition, instead of forcing a fixed 5-second wait in every environment.
2. **Consistent, maintainable storage error translation**: Eliminate duplicated error-translation logic inside user storage operations so busy-lock and unexpected-database-error handling behave identically across initialization and write paths.
3. **Uniform HTTP 503 handling in the web layer**: Ensure transient user-storage busy conditions map consistently to an HTTP 503 Service Unavailable response across web endpoints without duplicating per-route boilerplate.

## User Stories

- **As a developer / CI pipeline**, I want to configure a shorter busy timeout when instantiating user storage for tests so that lock-contention test cases run in milliseconds rather than waiting 5 seconds per assertion.
- **As an operator**, I want the default busy timeout to remain 5000 ms in production so that existing concurrency resilience is preserved without configuration changes.
- **As a developer maintaining user storage**, I want storage error classification and logging to live in a single shared path so that future updates to busy-error or failure handling do not drift between initialization and transactional operations.
- **As an API consumer / web user**, I want any web request that encounters a temporarily busy user store to receive a consistent HTTP 503 Service Unavailable response with a clear retryable detail message, regardless of which endpoint handled the request.

## Definition of Done

1. **Configurable busy timeout**:
   - User storage accepts a configurable busy timeout in milliseconds, defaulting to `5000` ms.
   - All internal timeout settings applied by user storage (connection-level timeout, transaction-level busy timeout, and initialization-level pragma) respect the configured value.
   - Invalid (e.g., non-positive or negative) timeout values are rejected or handled predictably according to project conventions.
2. **Unified storage error handling**:
   - Duplicated busy/database error handling between user storage initialization and write transaction execution is consolidated into a single shared helper.
   - Busy errors continue to raise the retryable busy exception (`UserStoreBusyError`) with structured warning logging, and non-busy database errors continue to raise `RuntimeError` with structured error logging.
3. **Centralized web busy-error handling**:
   - Web routes that interact with user storage consistently return HTTP 503 Service Unavailable when `UserStoreBusyError` is raised.
   - Existing per-route structured warning logs and error responses (e.g., authentication and profile routes) remain intact or are cleanly preserved without regression in observability or status codes.
4. **Verification**:
   - Existing user storage, concurrency, auth, and profile tests pass without regression.
   - Automated tests verify custom `busy_timeout_ms` behavior and centralized HTTP 503 handling.

## Task Description

### Problem Statement

Identified in `ai-tasks/WISHENKA-121/60-tech-debt.md`:
1. User storage currently hardcodes a 5000 ms busy timeout in three places (engine creation connection args, immediate transaction configuration, and initialization pragmas). Because it cannot be overridden, concurrency tests that verify busy-lock behavior must sleep ~5 seconds per test case.
2. User storage initialization and immediate write execution duplicate identical `SQLITE_BUSY` vs. general database error classification, structured logging, and exception translation logic.
3. Web routes (`auth` and `profile`) repeat `UserStoreBusyError` -> HTTP 503 try/except blocks, whereas other busy errors (such as inventory busy errors) already use a centralized FastAPI exception handler.

### Functional & Non-Functional Requirements

- **Programming language**: Python.
- **Backward compatibility**: Default behavior when no timeout override is provided must remain identical to the current 5000 ms timeout.
- **Scope boundaries**:
  - In scope: `UserStore` busy timeout configurability, internal storage error-mapping deduplication in `wishenka/users/store.py`, and centralized FastAPI `UserStoreBusyError` -> HTTP 503 handling in `wishenka/web/`.
  - Out of scope: Migrating direct `UserStore.engine` callers to `read_only=True` (tracked in `WISHENKA-328`), expanding unrelated concurrency test coverage (`WISHENKA-330`), and changing busy timeout handling in `wishenka/wishlists/store.py`.
- **Observability**: Structured log events (`user_store_busy`, `user_store_error`, and route-level busy warnings where applicable) must remain accurate and consistent.

## Q&A

- **Q**: Why is a configurable busy timeout needed if 5000 ms works in production?
  **A**: Test suites exercising SQLite lock contention currently pay a ~5-second wall-clock penalty per busy-timeout assertion; making the timeout configurable allows fast, deterministic tests while keeping 5000 ms as the production default.
- **Q**: Should existing per-route `UserStoreBusyError` handlers in `auth` and `profile` be removed or kept?
  **A**: A centralized FastAPI exception handler should guarantee HTTP 503 for any uncaught `UserStoreBusyError` across the web app; whether per-route blocks are simplified or retained for route-specific structured log events will be decided during architecture design (Step 2) while preserving all existing logging/response contracts.
