"""Failing repro tests for WISHENKA-284: supported IP-pinned transport integration.

Verifies that SSRFSafeTransport uses supported public HTTPX/httpcore APIs
(httpx.AsyncBaseTransport + httpcore.AsyncConnectionPool(network_backend=...))
instead of subclassing httpx.AsyncHTTPTransport and mutating private _pool /
_network_backend attributes.
"""

import asyncio
import importlib.metadata
import inspect
import logging
import socket
import ssl
from collections.abc import Iterable
from typing import Any

import httpcore
import httpx
import pytest
from packaging.version import Version

from wishenka.items.fetcher import safe_direct_route
from wishenka.items.ssrf import (
    _HTTPCORE_EXC_MAP,
    SSRFSafeNetworkBackend,
    SSRFSafeTransport,
    clear_dns_cache,
)

pytestmark = pytest.mark.timeout(30)


class _RecordingStream(httpcore.AsyncNetworkStream):
    """Minimal in-memory httpcore stream recording TLS SNI and written bytes."""

    def __init__(self, response_bytes: bytes) -> None:
        self._buffer = bytearray(response_bytes)
        self.sni_hostnames: list[str | None] = []
        self.written_chunks: list[bytes] = []
        self.closed = False

    async def read(self, max_bytes: int, timeout: float | None = None) -> bytes:
        if not self._buffer:
            return b""
        chunk = bytes(self._buffer[:max_bytes])
        del self._buffer[:max_bytes]
        return chunk

    async def write(self, buffer: bytes, timeout: float | None = None) -> None:
        self.written_chunks.append(bytes(buffer))

    async def aclose(self) -> None:
        self.closed = True

    async def start_tls(
        self,
        ssl_context: ssl.SSLContext,
        server_hostname: str | None = None,
        timeout: float | None = None,
    ) -> httpcore.AsyncNetworkStream:
        self.sni_hostnames.append(server_hostname)
        return self

    def get_extra_info(self, info: str) -> Any:
        return None


class _RecordingBackend(httpcore.AsyncNetworkBackend):
    """In-memory AsyncNetworkBackend recording connect_tcp targets without network I/O."""

    def __init__(self, response_bytes: bytes) -> None:
        self._response_bytes = response_bytes
        self.connect_calls: list[tuple[str, int]] = []
        self.streams: list[_RecordingStream] = []

    async def connect_tcp(
        self,
        host: str,
        port: int,
        timeout: float | None = None,
        local_address: str | None = None,
        socket_options: Iterable[Any] | None = None,
    ) -> httpcore.AsyncNetworkStream:
        self.connect_calls.append((host, port))
        stream = _RecordingStream(self._response_bytes)
        self.streams.append(stream)
        return stream

    async def connect_unix_socket(
        self,
        path: str,
        timeout: float | None = None,
        socket_options: Iterable[Any] | None = None,
    ) -> httpcore.AsyncNetworkStream:
        raise AssertionError("connect_unix_socket must never be called")

    async def sleep(self, seconds: float) -> None:
        await asyncio.sleep(0)


def _http_200(body: bytes = b"ok") -> bytes:
    return (
        b"HTTP/1.1 200 OK\r\n"
        + f"Content-Length: {len(body)}\r\n".encode("ascii")
        + b"Connection: close\r\n\r\n"
        + body
    )


def test_transport_subclasses_async_base_transport_not_async_http_transport() -> None:
    """SSRFSafeTransport must use public AsyncBaseTransport, not private AsyncHTTPTransport."""
    assert issubclass(SSRFSafeTransport, httpx.AsyncBaseTransport)
    assert not issubclass(SSRFSafeTransport, httpx.AsyncHTTPTransport)

    transport = SSRFSafeTransport()
    assert isinstance(transport, httpx.AsyncBaseTransport)
    assert not isinstance(transport, httpx.AsyncHTTPTransport)


def test_transport_passes_safe_network_backend_to_pool_init(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """SSRFSafeTransport must pass SSRFSafeNetworkBackend via public network_backend= kwarg."""
    recorded_backends: list[Any] = []
    original_init = httpcore.AsyncConnectionPool.__init__

    def spy_pool_init(self: httpcore.AsyncConnectionPool, *args: Any, **kwargs: Any) -> None:
        recorded_backends.append(kwargs.get("network_backend"))
        original_init(self, *args, **kwargs)

    monkeypatch.setattr(httpcore.AsyncConnectionPool, "__init__", spy_pool_init)

    transport = SSRFSafeTransport()

    assert len(recorded_backends) == 1
    assert isinstance(recorded_backends[0], SSRFSafeNetworkBackend)
    assert isinstance(transport.network_backend, SSRFSafeNetworkBackend)


@pytest.mark.asyncio
async def test_transport_inner_backend_pins_ip_sni_direct_route_and_aclose(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Public inner_backend injection supports pinned TCP, TLS SNI, direct route, and aclose."""
    clear_dns_cache()
    backend = _RecordingBackend(_http_200(b"hello"))
    loop = asyncio.get_running_loop()

    async def fake_getaddrinfo(
        host: str, port: Any, *args: Any, **kwargs: Any
    ) -> list[tuple[Any, ...]]:
        return [
            (
                socket.AF_INET,
                socket.SOCK_STREAM,
                socket.IPPROTO_TCP,
                "",
                ("93.184.216.34", int(port)),
            )
        ]

    monkeypatch.setattr(loop, "getaddrinfo", fake_getaddrinfo)

    transport = SSRFSafeTransport(inner_backend=backend)

    async with httpx.AsyncClient(transport=transport) as client:
        response = await client.get("https://shop.example/item")

    assert response.status_code == 200
    assert response.text == "hello"
    assert str(response.url) == "https://shop.example/item"
    assert backend.connect_calls == [("93.184.216.34", 443)]
    assert len(backend.streams) == 1
    assert backend.streams[0].sni_hostnames == ["shop.example"]
    assert backend.streams[0].closed is True

    route = safe_direct_route()
    try:
        assert isinstance(route.transport, SSRFSafeTransport)
        assert isinstance(route.transport, httpx.AsyncBaseTransport)
        assert not isinstance(route.transport, httpx.AsyncHTTPTransport)
    finally:
        await route.transport.aclose()


def test_supported_httpx_httpcore_compatibility_matrix() -> None:
    """Installed httpx/httpcore versions and public APIs match the supported matrix."""
    httpx_ver = Version(importlib.metadata.version("httpx"))
    httpcore_ver = Version(importlib.metadata.version("httpcore"))
    assert Version("0.28.0") <= httpx_ver < Version("0.29.0")
    assert Version("1.0.0") <= httpcore_ver < Version("2.0.0")

    pool_params = inspect.signature(httpcore.AsyncConnectionPool.__init__).parameters
    for required_param in (
        "ssl_context",
        "max_connections",
        "max_keepalive_connections",
        "keepalive_expiry",
        "http1",
        "http2",
        "local_address",
        "retries",
        "socket_options",
        "network_backend",
    ):
        assert required_param in pool_params

    ssl_params = inspect.signature(httpx.create_ssl_context).parameters
    for required_param in ("verify", "cert", "trust_env"):
        assert required_param in ssl_params

    assert issubclass(httpcore.AnyIOBackend, httpcore.AsyncNetworkBackend)
    assert hasattr(httpx.AsyncBaseTransport, "handle_async_request")
    assert hasattr(httpx.AsyncBaseTransport, "aclose")
    assert len(_HTTPCORE_EXC_MAP) >= 14


def test_transport_rejection_logs_structured_warning_without_leaking_proxy_secret(
    caplog: pytest.LogCaptureFixture,
) -> None:
    """Fail-closed proxy/uds rejection emits structured WARNING logs without credentials."""
    proxy_secret = "super-secret-proxy-pass"
    with caplog.at_level(logging.WARNING, logger="wishenka.items"):
        with pytest.raises(RuntimeError, match="proxy is not supported"):
            SSRFSafeTransport(proxy=f"http://user:{proxy_secret}@8.8.8.8:8080")
        with pytest.raises(RuntimeError, match="uds is not supported"):
            SSRFSafeTransport(uds="/var/run/docker.sock")

    rejected = [r for r in caplog.records if getattr(r, "event", None) == "ssrf_transport_rejected"]
    assert [r.__dict__["reason"] for r in rejected] == ["proxy", "uds"]
    assert proxy_secret not in caplog.text
    assert all(proxy_secret not in str(r.__dict__) for r in caplog.records)


class _TimeoutBackend(httpcore.AsyncNetworkBackend):
    """AsyncNetworkBackend that raises httpcore.ConnectTimeout on connect_tcp."""

    async def connect_tcp(
        self,
        host: str,
        port: int,
        timeout: float | None = None,
        local_address: str | None = None,
        socket_options: Iterable[Any] | None = None,
    ) -> httpcore.AsyncNetworkStream:
        raise httpcore.ConnectTimeout("simulated connect timeout")

    async def connect_unix_socket(
        self,
        path: str,
        timeout: float | None = None,
        socket_options: Iterable[Any] | None = None,
    ) -> httpcore.AsyncNetworkStream:
        raise AssertionError("connect_unix_socket must never be called")

    async def sleep(self, seconds: float) -> None:
        await asyncio.sleep(0)


@pytest.mark.asyncio
async def test_transport_exception_mapping_and_aclose_emit_debug_events(
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """Exception mapping and transport aclose emit structured DEBUG observability events."""
    clear_dns_cache()
    loop = asyncio.get_running_loop()

    async def fake_getaddrinfo(
        host: str, port: Any, *args: Any, **kwargs: Any
    ) -> list[tuple[Any, ...]]:
        return [
            (
                socket.AF_INET,
                socket.SOCK_STREAM,
                socket.IPPROTO_TCP,
                "",
                ("93.184.216.34", int(port)),
            )
        ]

    monkeypatch.setattr(loop, "getaddrinfo", fake_getaddrinfo)

    transport = SSRFSafeTransport(inner_backend=_TimeoutBackend())
    with caplog.at_level(logging.DEBUG, logger="wishenka.items"):
        async with httpx.AsyncClient(transport=transport) as client:
            with pytest.raises(httpx.ConnectTimeout):
                await client.get("https://shop.example/timeout")

    mapped = [
        r for r in caplog.records if getattr(r, "event", None) == "ssrf_httpcore_exception_mapped"
    ]
    assert len(mapped) == 1
    assert mapped[0].__dict__["source_exception"] == "ConnectTimeout"
    assert mapped[0].__dict__["mapped_exception"] == "ConnectTimeout"

    closed = [r for r in caplog.records if getattr(r, "event", None) == "ssrf_transport_closed"]
    assert len(closed) == 1
