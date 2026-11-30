# WISHENKA-284: Supported IP-pinned outbound connection integration

## Research

### Codebase Investigation

1. **Current private hook in `wishenka/items/ssrf.py`:**
   - `SSRFSafeTransport` currently subclasses `httpx.AsyncHTTPTransport`.
   - In `SSRFSafeTransport.__init__`, it calls `super().__init__(*args, **kwargs)`, which internally creates `self._pool = httpcore.AsyncConnectionPool(...)` (or `AsyncHTTPProxy` / `AsyncSOCKSProxy` when `proxy` is given).
   - It then reads `self._pool` (private attribute on `httpx.AsyncHTTPTransport`) and `pool._network_backend` (private attribute on `httpcore.AsyncConnectionPool`), wraps it in `SSRFSafeNetworkBackend(backend, policy=self._policy)`, and mutates `pool._network_backend = safe_backend`.
   - In `SSRFSafeTransport.handle_async_request`, it checks `self._pool is not self._safe_pool or self._pool._network_backend is not self._safe_backend`, resolves and validates DNS, stores pinned IPs in `_pinned_ips_var`, and calls `super().handle_async_request(request)`.

2. **Installed & declared dependency versions:**
   - `pyproject.toml`: `httpx>=0.28.0,<0.29` (no explicit `httpcore` constraint; `httpx 0.28.1` declares `httpcore==1.*`).
   - Environment (`.venv`): `httpx==0.28.1`, `httpcore==1.0.9`.

3. **Existing callers and test coupling:**
   - Production callers (`wishenka/items/fetcher.py`, `wishenka/items/cassettes.py`, `wishenka/items/__init__.py`) only rely on `SSRFSafeTransport` being an `httpx.AsyncBaseTransport` (passing it to `httpx.AsyncClient(transport=...)`, `PreviewRoute`, `aclose()`, and `handle_async_request()`).
   - `tests/test_preview_supported_routes.py` asserts `SSRFSafeTransport(proxy="http://8.8.8.8:8080")` raises `RuntimeError` matching `"SSRF-safe"`.
   - Several tests in `tests/test_preview_resource_reuse.py` and `tests/test_ssrf_configurable_settings.py` monkeypatch `httpx.AsyncHTTPTransport.handle_async_request` to intercept network dispatch below `SSRFSafeTransport.handle_async_request`.
   - `tests/test_ssrf_dns_rebinding.py` and `tests/test_ssrf_configurable_settings.py` inspect `transport._pool._network_backend` directly and monkeypatch `httpx.AsyncHTTPTransport.__init__` to simulate an unknown pool.

### External & Library API Research

1. **Public HTTPX and `httpcore` APIs (verified in `httpx 0.28.1` and `httpcore 1.0.9`):**
   - `httpx.__all__` exports `AsyncBaseTransport`, `AsyncByteStream`, `create_ssl_context`, `Limits`, `Request`, `Response`, `URL`, and all `httpx` exception classes (`TimeoutException`, `ConnectTimeout`, `ReadTimeout`, `WriteTimeout`, `PoolTimeout`, `NetworkError`, `ConnectError`, `ReadError`, `WriteError`, `ProxyError`, `UnsupportedProtocol`, `ProtocolError`, `LocalProtocolError`, `RemoteProtocolError`).
   - `httpcore.__all__` exports `AsyncConnectionPool`, `AsyncNetworkBackend`, `AsyncNetworkStream`, `AnyIOBackend`, `Request`, `Response`, `URL`, `Origin`, and all `httpcore` exception classes.
   - `httpcore.AsyncConnectionPool.__init__` accepts `network_backend: AsyncNetworkBackend | None = None` as a **documented public keyword parameter**.

2. **Comparison of Supported Integration Approaches:**
   - **Option A — `httpx.AsyncBaseTransport` + `httpcore.AsyncConnectionPool(network_backend=SSRFSafeNetworkBackend(...))` (Recommended):**
     - `SSRFSafeTransport` subclasses `httpx.AsyncBaseTransport` (the documented HTTPX custom transport base class) and composes `httpcore.AsyncConnectionPool(..., network_backend=safe_backend)` using only public constructor parameters and public methods (`handle_async_request`, `aclose`).
     - Preserves original `Origin(scheme, host, port)` inside `httpcore` so connection pooling keys, `Host` headers, HTTP/2 `:authority`, relative redirect resolution, `response.url`, TLS SNI, and certificate hostname verification work natively.
     - Preserves multi-IP fallback at the TCP connect layer (`SSRFSafeNetworkBackend.connect_tcp` iterates over deduplicated pinned IPs) and blocks `connect_unix_socket` at the network backend layer.
     - Eliminates 100% of private attribute reads/writes (`_pool`, `_network_backend`).
   - **Option B — URL host rewriting to IP + `extensions={"sni_hostname": host}` (Rejected):**
     - Rewriting `request.url` to an IP address breaks multi-IP TCP fallback at the connection layer, risks connection-pool coalescing across distinct virtual hosts sharing a CDN IP (since `Origin` would be keyed by IP rather than hostname), and complicates redirect URL resolution and `response.request.url` provenance.

## Implementation Plan

1. **Refactor `SSRFSafeTransport` (`wishenka/items/ssrf.py`):**
   - Change base class from `httpx.AsyncHTTPTransport` to `httpx.AsyncBaseTransport`.
   - Accept explicit, documented transport parameters (`verify`, `cert`, `trust_env`, `http1`, `http2`, `limits`, `local_address`, `retries`, `socket_options`, `policy`, `settings`, plus optional `inner_backend: httpcore.AsyncNetworkBackend | None = None` for dependency injection / testing).
   - Fail closed (raise `RuntimeError("Cannot install SSRF-safe network backend: ...")`) if `proxy` or `uds` is passed (non-`None`).
   - Construct `ssl_context = httpx.create_ssl_context(verify=verify, cert=cert, trust_env=trust_env)` and `inner = inner_backend if inner_backend is not None else httpcore.AnyIOBackend()`.
   - Wrap `inner` in `SSRFSafeNetworkBackend(inner, policy=self._policy)` and pass it via the public `network_backend=` parameter to `httpcore.AsyncConnectionPool(...)`.
   - Expose read-only public property `network_backend -> SSRFSafeNetworkBackend` (or keep internal reference without touching `pool._network_backend`).
   - In `handle_async_request`, after scheme/credential/host validation and DNS resolution/pinning in `_pinned_ips_var`, translate `httpx.Request` -> `httpcore.Request`, call `await self._pool.handle_async_request(core_req)` inside `_map_httpcore_exceptions()`, and wrap the response stream in `_AsyncResponseStream(httpx.AsyncByteStream)`.
   - Implement `async def aclose(self) -> None` delegating to `await self._pool.aclose()`.

2. **Dependency Pinning & Compatibility Matrix (`pyproject.toml`):**
   - Add explicit `httpcore>=1.0.0,<2.0.0` alongside `httpx>=0.28.0,<0.29` in `pyproject.toml`.
   - Add an automated compatibility-matrix test module verifying:
     - Installed `httpx` and `httpcore` versions are within the supported bounds.
     - Required public APIs (`httpx.AsyncBaseTransport`, `httpx.create_ssl_context`, `httpcore.AsyncConnectionPool(..., network_backend=...)`, `httpcore.AnyIOBackend`, `httpcore.AsyncNetworkBackend`) are present with compatible signatures.
     - A documented pre-deployment matrix verification command/workflow for testing `httpx` (`0.28.0`, `0.28.1`) x `httpcore` (`1.0.x`).

3. **Test Suite Updates & New Security/Lifecycle Tests (`tests/`):**
   - Update tests in `tests/test_preview_resource_reuse.py` and `tests/test_ssrf_configurable_settings.py` that previously monkeypatched `httpx.AsyncHTTPTransport.handle_async_request` to instead intercept `httpcore.AsyncConnectionPool.handle_async_request` (or `SSRFSafeTransport._pool.handle_async_request` / public `inner_backend`).
   - Update `tests/test_ssrf_dns_rebinding.py` and `tests/test_ssrf_configurable_settings.py` where they inspected private `transport._pool._network_backend` to use the public `inner_backend` injection or `transport.network_backend`.
   - Ensure comprehensive offline tests cover: DNS rebinding prevention, TLS SNI & certificate hostname verification on pinned-IP HTTPS connections, direct route (`safe_direct_route`) dispatch & policy enforcement, and `aclose()` / connection reuse lifecycle.

4. **Documentation (`doc/dev/items.md`, `doc/dev/architecture.md`):**
   - Update architecture and developer docs in Step 8 with the supported `AsyncBaseTransport` + `AsyncConnectionPool(network_backend=...)` design, supported `httpx`/`httpcore` version ranges, and pre-deployment dependency-change verification gate.

**Mandatory — Failing Repro (next Step 3):**
- **Location:** `tests/test_ssrf_supported_integration.py`
- **What it asserts:**
  1. `SSRFSafeTransport` is an instance of `httpx.AsyncBaseTransport` and **not** `httpx.AsyncHTTPTransport` (eliminating inheritance-based coupling to `_pool`).
  2. Constructing `SSRFSafeTransport()` passes `network_backend` (an `SSRFSafeNetworkBackend` instance) directly as a public keyword argument to `httpcore.AsyncConnectionPool.__init__`, rather than mutating `pool._network_backend` after pool construction.
  3. `SSRFSafeTransport(inner_backend=...)` works end-to-end with `httpx.AsyncClient` for pinned-IP TCP connections, TLS SNI (`server_hostname` matches original host while TCP connects to pinned IP), `safe_direct_route` dispatch, and `aclose()` lifecycle.
- **How to force the failure without live external deps:**
  - Spy on `httpcore.AsyncConnectionPool.__init__` via `monkeypatch` and record the `network_backend` kwarg passed at construction time. Against the current implementation, `SSRFSafeTransport()` calls `httpx.AsyncHTTPTransport.__init__`, which passes `network_backend=None` and mutates `pool._network_backend` afterward — causing the red test to fail deterministically without any network calls.
- **Sequencing:** Step 2 (architecture) → Step 3 (red test in `tests/test_ssrf_supported_integration.py`) → Step 4 (refactor `SSRFSafeTransport`, update dependent test hooks, verify all tests pass).

## Architecture

### System Module Diagram

```mermaid
flowchart TD
    Caller["ItemPreviewService / UrlMetadataService"] -->|"uses PreviewRoute"| Fetcher["wishenka.items.fetcher"]
    Fetcher -->|"safe_direct_route()"| Transport["SSRFSafeTransport (httpx.AsyncBaseTransport)"]
    Transport -->|"validates scheme, creds, DNS"| Resolver["resolve_and_validate_host + DNSCache"]
    Transport -->|"sets _pinned_ips_var & _active_policy_var"| Pool["httpcore.AsyncConnectionPool"]
    Pool -->|"public network_backend= kwarg"| Backend["SSRFSafeNetworkBackend (httpcore.AsyncNetworkBackend)"]
    Backend -->|"connect_tcp(host=pinned_ip)"| Inner["httpcore.AnyIOBackend (or injected inner_backend)"]
    Transport -->|"translates exceptions & streams"| ExcMap["_map_httpcore_exceptions + _AsyncResponseStream"]
```

### Module Responsibilities

- **`SSRFSafeTransport` (`wishenka/items/ssrf.py`):**
  - Subclass of `httpx.AsyncBaseTransport`.
  - Owns a `httpcore.AsyncConnectionPool` configured via public parameters (`ssl_context` from `httpx.create_ssl_context`, `limits`, `http1`, `http2`, `local_address`, `retries`, `socket_options`, and `network_backend=SSRFSafeNetworkBackend(...)`).
  - Rejects `proxy` and `uds` arguments at construction time (fail closed).
  - Validates URL credentials, `Authorization` header, URL scheme against `SSRFPolicy`, and non-empty host on every request and redirect hop.
  - Resolves and validates destination IPs via `resolve_and_validate_host`, pins them in `_pinned_ips_var`, dispatches `httpcore.Request` to `self._pool.handle_async_request`, maps `httpcore` exceptions to `httpx` exceptions, and wraps the response stream in `_AsyncResponseStream`.
  - Releases pool resources on `aclose()`.

- **`SSRFSafeNetworkBackend` (`wishenka/items/ssrf.py`):**
  - Subclass of `httpcore.AsyncNetworkBackend` wrapping an inner `httpcore.AsyncNetworkBackend` (default `httpcore.AnyIOBackend()`).
  - `connect_tcp`: reads pinned IPs from `_pinned_ips_var` (falling back to `resolve_and_validate_host` under `self._policy` / ambient policy on cache miss), deduplicates them, and calls `self._inner.connect_tcp(host=ip, ...)` without ever passing a hostname to the socket layer.
  - `connect_unix_socket`: unconditionally raises `SSRFBlockedError(..., reason="uds")`.
  - `sleep`: delegates to `self._inner.sleep(seconds)`.

- **`_AsyncResponseStream` & `_map_httpcore_exceptions` (`wishenka/items/ssrf.py`):**
  - `_AsyncResponseStream(httpx.AsyncByteStream)` iterates the `httpcore` response stream inside `_map_httpcore_exceptions()` and delegates `aclose()`.
  - `_map_httpcore_exceptions()` maps public `httpcore.*` transport/protocol/timeout exceptions to their corresponding public `httpx.*` exceptions (most-specific subclass match).

- **Route & Service Layer (`wishenka/items/fetcher.py`, `wishenka/items/cassettes.py`):**
  - `safe_direct_route(...)` constructs `PreviewRoute(SSRFSafeTransport(...), _ROUTE_TOKEN)` and `PreviewTransportConfig._validate_route` validates `type(route.transport) in (SSRFSafeTransport, _ReplayTransport, _DenyTransport)`.
  - `CassetteTransport` uses `SSRFSafeTransport()` as its default `inner_transport` in `RECORD` mode.
  - No interface changes required in `fetcher.py` or `cassettes.py`.

### Module Interaction Scheme (Request & Redirect Flow)

1. `httpx.AsyncClient` sends `httpx.Request` (initial request or redirect hop) to `SSRFSafeTransport.handle_async_request(request)`.
2. `SSRFSafeTransport` validates no URL userinfo / `Authorization` header, checks `scheme in active_policy.allowed_schemes`, and resolves `resolved_ips = await resolve_and_validate_host(host, port)`.
3. `SSRFSafeTransport` stores `{(clean_host, port): resolved_ips}` in `_pinned_ips_var` and calls `await self._pool.handle_async_request(httpcore_request)` inside `_map_httpcore_exceptions()`.
4. `httpcore.AsyncConnectionPool` keys the connection by `Origin(scheme, original_host, port)` and invokes `SSRFSafeNetworkBackend.connect_tcp(host=original_host, port=port, ...)`.
5. `SSRFSafeNetworkBackend` reads `resolved_ips` from `_pinned_ips_var` and connects via `self._inner.connect_tcp(host=pinned_ip, port=port, ...)`.
6. For HTTPS, `httpcore` invokes `stream.start_tls(ssl_context=..., server_hostname=original_host, ...)` on the connected stream, preserving TLS SNI and certificate hostname verification against `original_host`.
7. On shutdown, `SSRFSafeTransport.aclose()` calls `await self._pool.aclose()`, cleanly closing idle and active connections.

### Architectural Patterns & Justification

- **Composition over Inheritance:** Composing `httpcore.AsyncConnectionPool` inside `httpx.AsyncBaseTransport` replaces fragile inheritance of `httpx.AsyncHTTPTransport` and mutation of `_pool._network_backend` with a clean public boundary.
- **Decorator / Proxy (`SSRFSafeNetworkBackend`):** Wraps any `httpcore.AsyncNetworkBackend` (`AnyIOBackend` in production, fake/mock backend in tests) to enforce IP pinning and UDS blocking uniformly.
- **Fail-Closed Validation:** Unsupported arguments (`proxy`, `uds`), missing hosts, forbidden schemes/IPs, or empty resolved IP lists raise explicit errors rather than falling back to unpinned connections.

### Main Interfaces

```python
class SSRFSafeTransport(httpx.AsyncBaseTransport):
    def __init__(
        self,
        *,
        verify: ssl.SSLContext | str | bool = True,
        cert: str | tuple[str, str] | tuple[str, str, str] | None = None,
        trust_env: bool = True,
        http1: bool = True,
        http2: bool = False,
        limits: httpx.Limits = ...,
        proxy: Any = None,          # Rejected (fail closed)
        uds: str | None = None,     # Rejected (fail closed)
        local_address: str | None = None,
        retries: int = 0,
        socket_options: Iterable[Any] | None = None,
        policy: SSRFPolicy | None = None,
        settings: Settings | None = None,
        inner_backend: httpcore.AsyncNetworkBackend | None = None,
    ) -> None: ...

    @property
    def network_backend(self) -> SSRFSafeNetworkBackend: ...
    async def handle_async_request(self, request: httpx.Request) -> httpx.Response: ...
    async def aclose(self) -> None: ...
```

### Supported Dependency Matrix & Pre-Deployment Gate

- **Supported ranges (`pyproject.toml`):** `httpx>=0.28.0,<0.29`, `httpcore>=1.0.0,<2.0.0`.
- **Pre-deployment gate:** Any change to `httpx` or `httpcore` versions in lockfiles/deployments must pass the compatibility-matrix tests (verifying public API contracts, DNS rebinding prevention, TLS SNI/hostname verification, direct routes, and pool lifecycle) before deployment.

## Q&A

- **Why not use `httpx.AsyncHTTPTransport` + `extensions={"sni_hostname": ...}` with URL rewriting?**
  URL rewriting to an IP address breaks multi-IP connection fallback in `connect_tcp`, alters `Origin` pooling keys (risking connection reuse across different virtual hosts on shared CDN IPs), and complicates redirect/provenance URL handling. Passing `network_backend=SSRFSafeNetworkBackend(...)` to `httpcore.AsyncConnectionPool` inside `httpx.AsyncBaseTransport` is 100% public API and preserves all HTTPX/httpcore pooling, redirect, and TLS semantics.
- **Are any existing tests coupled to `SSRFSafeTransport` inheriting `httpx.AsyncHTTPTransport`?**
  Yes. `tests/test_preview_resource_reuse.py` and `tests/test_ssrf_configurable_settings.py` monkeypatch `httpx.AsyncHTTPTransport.handle_async_request` to stub network I/O, and `tests/test_ssrf_dns_rebinding.py` inspects `transport._pool._network_backend`. These will be updated in Step 4 to use the public `httpcore.AsyncConnectionPool.handle_async_request` / `inner_backend` / `transport.network_backend` interfaces.
