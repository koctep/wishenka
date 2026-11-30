# WISHENKA-329: Observability Implementation

## Logging Implementation

### Added Logs

Reviewed and verified structured logging across the `WISHENKA-329` scope (`wishenka/users/store.py`, `wishenka/web/app.py`, `wishenka/web/routes/auth.py`, `wishenka/web/routes/profile.py`):

- **ERR**:
  - `wishenka/users/store.py` (`UserStore._raise_storage_error`, called from `_immediate` and `initialize`): logs `"User store operation failed due to database error"` on logger `wishenka.users` with `extra={"event": "user_store_error", "operation": operation}` before raising `RuntimeError("User storage operation failed")`.
- **WARNING**:
  - `wishenka/users/store.py` (`UserStore._raise_if_busy`, called from `_raise_storage_error` and `_read`): logs `"User store operation rolled back because the database was busy"` on logger `wishenka.users` with `extra={"event": "user_store_busy", "operation": operation}` before raising `UserStoreBusyError`.
  - `wishenka/users/store.py` (`UserStore._read` cleanup): logs `"Failed to reset query_only after user read; invalidating connection"` on logger `wishenka.users` with `extra={"event": "user_store_query_only_reset_failed", "error_type": type(exc).__name__}`.
  - `wishenka/web/routes/auth.py` (`auth_telegram`): catches `UserStoreBusyError`, logs `"Telegram auth busy while persisting user"` on logger `wishenka.auth` with `extra={"event": "auth_user_store_busy", "status_code": 503}`, and re-raises for the centralized 503 handler.
  - `wishenka/web/routes/profile.py` (`update_profile_locale`): catches `UserStoreBusyError`, logs `"Locale update busy while persisting user"` on logger `wishenka.web.profile` with `extra={"event": "locale_user_store_busy", "user_id": current_user.user_id, "status_code": 503}`, and re-raises for the centralized 503 handler.
  - `wishenka/web/routes/profile.py` (`update_profile_birthdate`): catches `UserStoreBusyError`, logs `"Birthdate update busy while persisting user"` on logger `wishenka.web.profile` with `extra={"event": "birthdate_user_store_busy", "user_id": current_user.user_id, "status_code": 503}`, and re-raises for the centralized 503 handler.
- **INFO**:
  - `wishenka/web/app.py` (`RequestLoggingMiddleware.dispatch`): logs `"HTTP request completed: <method> <path> status=<status_code> duration=<duration_ms>ms"` on logger `wishenka.web` with `extra={"method", "path", "status_code", "duration_ms"}`, capturing HTTP `503` responses produced by `install_user_store_busy_handler(app)` (via `_install_busy_handler`).
- **EMERG / ALERT / CRIT / NOTICE / DEBUG**:
  - No new `EMERG`, `ALERT`, `CRIT`, `NOTICE`, or `DEBUG` log statements were needed for this change; existing `DEBUG` request-start and `INFO` user-lifecycle logs remain intact.

### Log Structure

Log format used:
- Structured logs: **yes** (`wishenka.logging.JsonFormatter` when `log_json=True`, `wishenka.logging.TextFormatter` appending `key=value` extras when `log_json=False`)
- Includes context: **yes** (`event`, `operation`, `user_id`, `status_code`, `method`, `path`, `duration_ms`; no PII or large payloads)
- Log levels: `ERROR`, `WARNING`, `INFO`, `DEBUG`

## Metrics Implementation (if applicable)

Not applicable — the project (`pyproject.toml`) does not include a Prometheus/OpenTelemetry metrics backend. Request latency (`duration_ms`) and status codes (`status_code`) are emitted as structured log fields by `RequestLoggingMiddleware` in `wishenka/web/app.py`.

### Performance Metrics

- **Response time**: `duration_ms` field in `RequestLoggingMiddleware.dispatch` (`wishenka/web/app.py`)
- **Throughput**: N/A (derivable from `RequestLoggingMiddleware` completion logs)
- **Error rate**: `status_code=503` and `event=user_store_busy` / `event=user_store_error` structured log events

### Business Metrics

- N/A for this technical-debt task.

### System Health Metrics

- **Resource usage**: N/A
- **Component status**: `/healthz` endpoint in `wishenka/web/app.py`

## Monitoring Integration

Integration with monitoring systems:
- [ ] Prometheus metrics (N/A — not used in project)
- [ ] Grafana dashboards (N/A)
- [ ] Alerting rules (N/A)
- [x] Log aggregation (structured JSON/text logs via `wishenka.logging` ready for stdout log aggregation)

## Validation Results

Validation results:
- [x] Logs are correctly formatted (verified via `tests/test_user_store_concurrency_repro.py` and `wishenka/logging.py`)
- [x] Metrics are collected correctly (N/A — structured `duration_ms` and `status_code` logged by `RequestLoggingMiddleware`)
- [x] Logging works in error scenarios:
  - `.venv/bin/pytest tests/test_wishenka_329_user_store_busy_config_repro.py tests/test_user_store_concurrency_repro.py -v` — **15 passed** in 28.58s, including `test_user_store_observability_logs_busy_and_error_without_pii` and `test_http_503_routes_log_structured_busy_events_without_pii`.
- [x] Large data structures are not logged (verified: only `event`, `operation`, `user_id`, `status_code`, `error_type` are logged; no PII, tokens, or full payloads).
- [x] Metrics are available for monitoring (N/A)

## Notes

- `install_user_store_busy_handler(app)` in `wishenka/web/app.py` delegates to `_install_busy_handler(app, UserStoreBusyError)` without emitting a separate handler-level warning log, matching `install_inventory_busy_handler(app)`. This avoids duplicate warning logs on routes that already emit route-level `*_user_store_busy` warnings (`auth_telegram`, `update_profile_locale`, `update_profile_birthdate`), while `UserStore._raise_if_busy` logs `user_store_busy` at the storage layer and `RequestLoggingMiddleware` logs the `status_code=503` HTTP response for all routes (including routes without per-route `except UserStoreBusyError` blocks such as `GET /api/profile/preferences`).
