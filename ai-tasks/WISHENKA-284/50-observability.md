# WISHENKA-284: Observability Implementation

## Logging Implementation

### Added Logs

Structured logging added on the `wishenka.items` logger in `wishenka/items/ssrf.py`:

- **WARNING**: `SSRFSafeTransport.__init__` (`wishenka/items/ssrf.py`) - emits `event="ssrf_transport_rejected"` with `reason="proxy"` or `reason="uds"` when fail-closed transport validation rejects unsupported `proxy` or `uds` arguments, without logging raw proxy URLs/credentials or socket paths.
- **DEBUG**: `_map_httpcore_exceptions` (`wishenka/items/ssrf.py`) - emits `event="ssrf_httpcore_exception_mapped"` with `source_exception` and `mapped_exception` when translating public `httpcore` transport/protocol exceptions into `httpx.HTTPError` subclasses (callers such as `wishenka/items/fetcher.py` handle and log the resulting `httpx` exception at request level).
- **DEBUG**: `SSRFSafeTransport.aclose` (`wishenka/items/ssrf.py`) - emits `event="ssrf_transport_closed"` after closing the underlying `httpcore.AsyncConnectionPool`.

Existing SSRF observability in `wishenka/items/ssrf.py` remains intact and covers:
- **WARNING**: `ssrf_blocked` (credentials, invalid scheme, missing host, forbidden IP, UDS), `ssrf_no_validated_ips`, `ssrf_all_pinned_connects_failed`
- **INFO**: `dns_resolution_failed`
- **DEBUG**: `ssrf_policy_loaded`, `ssrf_policy_configured`, `ssrf_request_dispatch`, `ssrf_pinned_cache_miss`, `ssrf_pinned_connect_failed`, and DNS cache/resolution lifecycle events (`dns_resolution_start`, `dns_resolution_success`, `dns_cache_hit`, `dns_cache_miss`, `dns_cache_expired`, `dns_cache_evicted`, `dns_single_flight_coalesced`)

### Log Structure

Log format used:
- Structured logs: yes (standard `logging.Logger` with `extra={"event": ..., ...}`)
- Includes context: yes (`reason`, `source_exception`, `mapped_exception`, `host`, `scheme`, etc., with credentials redacted or omitted)
- Log levels: `WARNING`, `INFO`, `DEBUG`

## Metrics Implementation (if applicable)

### Performance Metrics

Not applicable: this task refactors `SSRFSafeTransport` onto supported public `httpx`/`httpcore` APIs; no new performance metrics infrastructure was introduced.

### Business Metrics

Not applicable.

### System Health Metrics

Not applicable.

## Monitoring Integration

Integration with monitoring systems:
- [ ] Prometheus metrics (N/A for this task)
- [ ] Grafana dashboards (N/A for this task)
- [ ] Alerting rules (N/A for this task)
- [x] Log aggregation (structured `extra` fields on `wishenka.items` logger)

## Validation Results

Validation results:
- [x] Logs are correctly formatted (verified via `caplog` assertions in `tests/test_ssrf_supported_integration.py`)
- [x] Metrics are collected correctly (N/A)
- [x] Logging works in error scenarios (`test_transport_rejection_logs_structured_warning_without_leaking_proxy_secret`, `test_transport_exception_mapping_and_aclose_emit_debug_events`)
- [x] Large data structures are not logged (verified no CIDR dumps or raw proxy secrets in `caplog.text` / `record.__dict__`)
- [x] `make analyze` (Ruff lint, Ruff format check, Mypy across 323 files) and targeted pytest suite (`166 passed in 7.09s`) passed after final edits

## Notes

- Added `caplog` observability tests in `tests/test_ssrf_supported_integration.py` with module-level `pytestmark = pytest.mark.timeout(30)` per `do-testing`.
