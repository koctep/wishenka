# WISHENKA-284: Technical Debt Analysis

## Shortcuts Taken

- **Static default `Limits` copy (`_DEFAULT_LIMITS`)**: `SSRFSafeTransport.__init__` defines `_DEFAULT_LIMITS = httpx.Limits(max_connections=100, max_keepalive_connections=20, keepalive_expiry=5.0)` in `wishenka/items/ssrf.py` instead of inheriting defaults dynamically from `httpx.AsyncHTTPTransport` (which was replaced by `httpx.AsyncBaseTransport`). This is low risk while `httpx` is constrained to `>=0.28.0,<0.29`, but could diverge if `httpx` defaults change in a future major/minor bump.
- **Test-only `inner_backend` parameter on `SSRFSafeTransport`**: `SSRFSafeTransport.__init__` exposes `inner_backend: httpcore.AsyncNetworkBackend | None = None` primarily to allow deterministic offline testing without monkeypatching `httpcore.AnyIOBackend`. Production callers do not pass it.
- **Single-version compatibility test instead of multi-version CI matrix**: `test_supported_httpx_httpcore_compatibility_matrix` in `tests/test_ssrf_supported_integration.py` verifies the currently installed `httpx` and `httpcore` versions and public API signatures, rather than executing a multi-version matrix across `httpx 0.28.0`/`0.28.1` and older `httpcore 1.0.x` releases.

## Code Quality Issues

- **Runtime `assert` for type narrowing in `SSRFSafeTransport.handle_async_request`**: `wishenka/items/ssrf.py` uses `assert isinstance(request.stream, httpx.AsyncByteStream)` and `assert isinstance(core_response.stream, AsyncIterable)` for Mypy narrowing. Under `python -O`, assertions are stripped; explicit `TypeError` checks or `cast` with runtime validation would be more resilient.
- **`_AsyncResponseStream.aclose()` lacks `_map_httpcore_exceptions()`**: In `wishenka/items/ssrf.py`, `_AsyncResponseStream.__aiter__` wraps iteration in `_map_httpcore_exceptions()`, whereas `_AsyncResponseStream.aclose()` awaits `self._httpcore_stream.aclose()` directly without exception mapping. Any `httpcore` error raised during stream close would surface unmapped.

## Missing Tests

- **Streaming exception mapping & `aclose()` error path**: `tests/test_ssrf_supported_integration.py` exercises `httpcore.ConnectTimeout -> httpx.ConnectTimeout` during connection setup and checks `len(_HTTPCORE_EXC_MAP) >= 14`, but does not exercise mid-stream `httpcore.ReadError` / `httpcore.RemoteProtocolError` mapping inside `_AsyncResponseStream.__aiter__` or error handling in `_AsyncResponseStream.aclose()`.
- **`http2=True` path**: `SSRFSafeTransport` exposes `http2: bool = False` and forwards it to `httpcore.AsyncConnectionPool`, but `tests/test_ssrf_supported_integration.py` only exercises the default `http2=False` (`HTTP/1.1`) path.

## Performance Concerns

- **None introduced**: Composing `httpcore.AsyncConnectionPool` directly inside `SSRFSafeTransport` (`httpx.AsyncBaseTransport`) preserves connection pooling, keep-alive reuse, and `Origin(scheme, host, port)` keying identically to `httpx.AsyncHTTPTransport`, with only a thin `_AsyncResponseStream` wrapper and `httpcore.Request` translation per request.

## Follow-up Tasks

- **Optional (Low): Wrap `_AsyncResponseStream.aclose()` in `_map_httpcore_exceptions()` and replace `assert isinstance(...)` in `SSRFSafeTransport.handle_async_request`** (`wishenka/items/ssrf.py`), plus add a mid-stream `ReadError` test in `tests/test_ssrf_supported_integration.py` — Jira: [WISHENKA-379](https://pypost.atlassian.net/browse/WISHENKA-379).
- **`NON-BLOCKER — pre-existing`**: 2 pre-existing `reminder_outbox` test failures observed during `make test` are already tracked in Jira as `WISHENKA-372` (not caused by WISHENKA-284).
