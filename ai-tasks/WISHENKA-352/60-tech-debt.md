# WISHENKA-352: Technical Debt Analysis

## Shortcuts Taken

- **Verification-only task scope**: No production or test code was modified in `WISHENKA-352`; the task verified that `tests/test_preview_resource_reuse.py::test_concurrent_responses_do_not_share_cookies` passes on `HEAD` (`376b70b`) following the fix in `5df3877`.

## Code Quality Issues

- **Redundant pass-through wrapper in `tests/test_preview_resource_reuse.py`**: In `test_concurrent_responses_do_not_share_cookies` (lines 390–395), `send` wraps `httpx.AsyncHTTPTransport.handle_async_request` (already patched by `recording_origin`) and forwards directly to it without additional behavior after `5df3877` removed the `Barrier(2)`. `monkeypatch: pytest.MonkeyPatch` and the `send` wrapper are dead scaffolding that can be removed.
- **`wishenka/items/fetcher.py`**: No code quality issues or missing timeout/isolation guards found in `RejectCookies`, `_validate_request`, or `UrlMetadataService._fetch_html`.
- **Timeout markers (`do-testing`)**: `tests/test_preview_resource_reuse.py` sets `pytestmark = pytest.mark.timeout(30)` at module scope (line 25), so `test_concurrent_responses_do_not_share_cookies` has an explicit timeout marker (no blocker).

## Missing Tests

- **Deterministic ordering in `test_concurrent_responses_do_not_share_cookies`**: With `ThreadPoolExecutor(max_workers=2)` and no synchronization barrier, `/other` can execute before `/private`, in which case `Set-Cookie: sid=secret; Path=/` from `/private` is not exercised before `/other` is sent. A deterministic sequential check (or true async `asyncio.gather` over an ASGI transport) would guarantee `/private` sets the cookie before `/other` is requested.

## Performance Concerns

- **Per-request `httpx.AsyncClient` instantiation in `UrlMetadataService._fetch_html`**: Creating a fresh `httpx.AsyncClient` (and `CookieJar(policy=RejectCookies())`) on each `_fetch_html` call avoids cross-request state sharing by design; when `routes` is supplied, the underlying transport is borrowed via `_BorrowedTransport`, keeping transport overhead bounded. No action required unless profiling shows client instantiation overhead.

## Follow-up Tasks

- **NON-BLOCKER — test cleanup**: Remove the no-op `send` wrapper and unused `monkeypatch` parameter from `tests/test_preview_resource_reuse.py::test_concurrent_responses_do_not_share_cookies`, and ensure `/private` is deterministically exercised before `/other` (e.g., via `asyncio.gather` against `AsyncClient` or an explicit sequential assertion).
