# WISHENKA-352: Resolve pre-existing failure of concurrent preview cookie-isolation check

## Research

Inspected the production fetcher, the cookie-isolation test, and git history on `HEAD` (`376b70b`):

- **Production cookie isolation (`wishenka/items/fetcher.py`)**:
  - `RejectCookies(DefaultCookiePolicy)` (lines 53–60) overrides both `set_ok(self, cookie, request)` and `return_ok(self, cookie, request)` to unconditionally return `False`.
  - `UrlMetadataService._fetch_html` (called by `UrlMetadataService.fetch_and_extract`, lines 368–378) constructs a fresh `httpx.AsyncClient` per fetch invocation with `cookies=CookieJar(policy=RejectCookies())`, `trust_env=False`, `_BorrowedTransport` wrappers over `PreviewTransportConfig`, and `event_hooks={"request": [_validate_request]}`.
  - Per-task response metadata is stored in `fetch_provenance: ContextVar[...]` (lines 64–66), preventing cross-task leakage.
- **Test & git history (`tests/test_preview_resource_reuse.py`, commit `5df3877` vs `b004048`)**:
  - At baseline commit `b004048` (recorded in `ai-tasks/WISHENKA-323/60-tech-debt.md`), `test_concurrent_responses_do_not_share_cookies` wrapped `httpx.AsyncHTTPTransport.handle_async_request` in a `concurrent()` coroutine that created `both_arrived = asyncio.Event()` in the synchronous test thread and awaited `asyncio.wait_for(both_arrived.wait(), timeout=5)` before calling `respond(transport, request)`. When `ThreadPoolExecutor(max_workers=2)` dispatched two `TestClient.post(...)` calls, the barrier failed/timed out before reaching `respond`, causing `recording_origin` to record only one origin request instead of two (while the preview endpoint still returned HTTP 200 via fallback handling).
  - Commit `5df3877` (`fix(auth): break the wishlist store import cycle`) updated `tests/test_preview_resource_reuse.py` (lines 383–406) to remove the `asyncio.Event()` barrier and delegate directly via `send()` to `await respond(transport, request)`.
  - On `HEAD`, `tests/test_preview_resource_reuse.py` passes in full (47/47) and `test_concurrent_responses_do_not_share_cookies` passes 5/5 consecutive runs.

## Implementation Plan

No production or test code changes are required. The pre-existing `b004048` failure in `tests/test_preview_resource_reuse.py::test_concurrent_responses_do_not_share_cookies` was already resolved in commit `5df3877`, and `wishenka/items/fetcher.py` already enforces strict per-request cookie isolation via `RejectCookies` and ephemeral `httpx.AsyncClient` instances.

**Mandatory — Failing Repro (next Step 3):** `N/A — no behavioral change`. This task is verification-only: the `b004048` test barrier failure is already fixed on `HEAD` (`5df3877`), and no production or test runtime behavior is being modified. Steps 3 (Failing Repro Test) and 4 (Development) are N/A.

## Architecture

### System Module Diagram

```mermaid
flowchart LR
    Test["tests/test_preview_resource_reuse.py<br/>test_concurrent_responses_do_not_share_cookies"] -->|"ThreadPoolExecutor(2)<br/>POST /web/wishlists/{id}/items/preview"| Endpoint["Preview Route Handler"]
    Endpoint -->|"fetch_and_extract(url)"| Fetcher["wishenka.items.fetcher<br/>UrlMetadataService._fetch_html"]
    Fetcher -->|"per-call AsyncClient +<br/>CookieJar(RejectCookies())"| Client["httpx.AsyncClient"]
    Client -->|"_BorrowedTransport"| Transport["httpx.AsyncHTTPTransport<br/>(recording_origin in tests)"]
```

### Modules and Responsibilities

| Module / Symbol | Responsibility |
| --- | --- |
| `wishenka.items.fetcher.RejectCookies` | Subclasses `http.cookiejar.DefaultCookiePolicy`; `set_ok()` and `return_ok()` always return `False` so origin `Set-Cookie` headers are never stored or forwarded (including across redirects). |
| `wishenka.items.fetcher.UrlMetadataService._fetch_html` | Called by `UrlMetadataService.fetch_and_extract`; validates URL/DNS via `resolve_and_validate_host`, creates a per-request `httpx.AsyncClient` with `CookieJar(policy=RejectCookies())` and `trust_env=False`, and streams the response via `_stream_and_read`. |
| `wishenka.items.fetcher.fetch_provenance` | `ContextVar` holding per-task response provenance so concurrent requests never share response state. |
| `tests/test_preview_resource_reuse.py::test_concurrent_responses_do_not_share_cookies` | Submits concurrent preview requests (`/private` returning `Set-Cookie: sid=secret; Path=/`, and `/other`) via `ThreadPoolExecutor(max_workers=2)` and asserts both return `200`, `len(recording_origin) == 2`, and `"cookie" not in request.headers` for every origin request. |

### Architectural Patterns & Interfaces

- **Defense-in-depth cookie isolation**: Combining a per-fetch ephemeral `httpx.AsyncClient` instance with `CookieJar(policy=RejectCookies())` guarantees that neither concurrent nor sequential requests to the same host can ever share cookies, even across HTTP redirects within a single fetch.
- **No-op change boundary**: Because `5df3877` already removed the faulty `asyncio.Event()` barrier from `test_concurrent_responses_do_not_share_cookies` and production isolation in `wishenka/items/fetcher.py` is intact, keeping `WISHENKA-352` verification-only avoids unnecessary churn.

## Q&A

- **Q**: Why are Steps 3 and 4 marked N/A?
  - **A**: `WISHENKA-352` is a verification-only task for a pre-existing `b004048` test failure that was already fixed in commit `5df3877`. No production or test code changes are needed.
- **Q**: Does removing the `asyncio.Event()` barrier in `5df3877` weaken cookie-isolation verification?
  - **A**: No. `ThreadPoolExecutor(max_workers=2)` still submits `/private` (which sets `Set-Cookie: sid=secret; Path=/`) and `/other` concurrently to the same host (`shop.example.com`), and the test verifies both reach the origin (`len(recording_origin) == 2`) with no `cookie` header on either request. Production isolation is enforced structurally by `RejectCookies` and per-call `httpx.AsyncClient` instantiation in `wishenka/items/fetcher.py`.
