"""WISHENKA-231: staggered connect attempts to pinned addresses under one shared budget.

All timings run on a virtual clock (see ``test_ssrf_connect_budget``): no network, no real
sleeping.
"""

import asyncio
import logging
import socket
from collections.abc import Iterable
from dataclasses import dataclass
from typing import Any

import anyio
import httpcore
import httpx
import pytest

from tests.test_ssrf_connect_budget import _run_on_virtual_clock
from wishenka.items.exceptions import SSRFBlockedError
from wishenka.items.service import ItemPreviewService
from wishenka.items.ssrf import (
    SSRFSafeNetworkBackend,
    SSRFSafeTransport,
    _pinned_ips_var,
    clear_dns_cache,
)

pytestmark = pytest.mark.timeout(30)

HOST, PORT = "multi.example", 443
A, B, C, D, E, F = (f"93.184.216.{index}" for index in range(1, 7))
FAILED = "ssrf_pinned_connect_failed"
ALL_FAILED = "ssrf_all_pinned_connects_failed"
EXHAUSTED = "connect budget exhausted"


class _Stream(httpcore.AsyncNetworkStream):
    def __init__(self, close_delay: float = 0.0, close_error: Exception | None = None) -> None:
        self.close_delay = close_delay
        self.close_error = close_error
        self.closed = False

    async def aclose(self) -> None:
        if self.close_delay:
            await asyncio.sleep(self.close_delay)
        if self.close_error is not None:
            raise self.close_error
        self.closed = True


@dataclass
class _Plan:
    """Behaviour of one address; by default it never answers."""

    delay: float = float("inf")
    error: BaseException | None = None  # raised after ``delay``; otherwise a stream
    gate: asyncio.Event | None = None  # wait for this instead of ``delay``
    cancel_delay: float = 0.0  # time needed to react to cancellation
    ignores_cancel: bool = False  # returns a stream although cancelled
    cancels: asyncio.Task[Any] | None = None  # task cancelled just before finishing
    cancels_itself: bool = False
    close_delay: float = 0.0
    close_error: Exception | None = None


class _Backend(httpcore.AsyncNetworkBackend):
    """Scripted inner backend honoring ``timeout`` like the real one."""

    def __init__(self) -> None:
        self.plans: dict[str, _Plan] = {}
        self.calls: list[dict[str, Any]] = []
        self.starts: list[tuple[str, float]] = []
        self.streams: dict[str, _Stream] = {}
        self.active = 0
        self.max_active = 0

    def _stream(self, ip: str, plan: _Plan) -> _Stream:
        stream = self.streams[ip] = _Stream(plan.close_delay, plan.close_error)
        return stream

    async def connect_tcp(
        self,
        host: str,
        port: int,
        timeout: float | None = None,
        local_address: str | None = None,
        socket_options: Iterable[Any] | None = None,
    ) -> httpcore.AsyncNetworkStream:
        self.calls.append(
            {
                "host": host,
                "port": port,
                "timeout": timeout,
                "local_address": local_address,
                "socket_options": None if socket_options is None else list(socket_options),
            }
        )
        self.starts.append((host, asyncio.get_running_loop().time()))
        self.active += 1
        self.max_active = max(self.max_active, self.active)
        plan = self.plans.get(host, _Plan())
        try:
            if plan.cancels_itself and plan.delay == 0:
                raise asyncio.CancelledError
            if plan.gate is not None:
                await plan.gate.wait()
            elif timeout is not None and plan.delay > timeout:
                await asyncio.sleep(timeout)
                raise httpcore.ConnectTimeout(f"timed out connecting to {host}")
            else:
                await asyncio.sleep(plan.delay)
        except asyncio.CancelledError:
            if plan.ignores_cancel:
                return self._stream(host, plan)
            if plan.cancel_delay:
                await asyncio.sleep(plan.cancel_delay)
            raise
        finally:
            self.active -= 1
        if plan.cancels is not None:
            plan.cancels.cancel()
        if plan.cancels_itself:
            raise asyncio.CancelledError
        if plan.error is not None:
            raise plan.error
        return self._stream(host, plan)


async def _connect(
    inner: _Backend, addresses: list[str], timeout: float | None = 2.0, **kwargs: Any
) -> httpcore.AsyncNetworkStream:
    token = _pinned_ips_var.set({(HOST, PORT): addresses})
    try:
        return await SSRFSafeNetworkBackend(inner).connect_tcp(
            HOST, PORT, timeout=timeout, **kwargs
        )
    finally:
        _pinned_ips_var.reset(token)


@dataclass
class _Result:
    stream: httpcore.AsyncNetworkStream | None
    error: BaseException | None
    elapsed: float


def _assert_no_leftover_tasks() -> None:
    assert asyncio.all_tasks() == {asyncio.current_task()}


def _run(
    plans: dict[str, _Plan], addresses: list[str], timeout: float | None = 2.0
) -> tuple[_Backend, _Result]:
    inner = _Backend()
    inner.plans = plans

    async def scenario() -> _Result:
        loop = asyncio.get_running_loop()
        stream, error = None, None
        try:
            stream = await _connect(inner, addresses, timeout)
        except Exception as exc:
            error = exc
        _assert_no_leftover_tasks()
        assert inner.active == 0
        return _Result(stream, error, loop.time())

    result = _run_on_virtual_clock(scenario())
    # Every stream except the returned one is closed.
    assert all(s.closed != (s is result.stream) for s in inner.streams.values())
    return inner, result


def _events(caplog: pytest.LogCaptureFixture, event: str) -> list[dict[str, Any]]:
    return [r.__dict__ for r in caplog.records if getattr(r, "event", None) == event]


@pytest.fixture(autouse=True)
def _debug_log(caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level(logging.DEBUG, logger="wishenka.items")


# --- Budget, order and limits (DoD 1-4, 10, 11) ---


@pytest.mark.parametrize(("count", "attempted"), [(1, 1), (4, 4), (6, 4)])
def test_unresponsive_addresses_exhaust_one_budget(
    count: int, attempted: int, caplog: pytest.LogCaptureFixture
) -> None:
    inner, result = _run({}, [A, B, C, D, E, F][:count])

    assert isinstance(result.error, httpcore.ConnectTimeout)
    assert 1.95 <= result.elapsed <= 2.05
    assert len(inner.starts) == attempted
    (summary,) = _events(caplog, ALL_FAILED)
    assert summary["attempted_count"] == attempted


def test_single_address_keeps_the_whole_budget() -> None:
    inner, result = _run({A: _Plan(delay=1.9)}, [A])

    assert result.stream is inner.streams[A]


@pytest.mark.parametrize("dead", [1, 2, 3])
def test_working_address_behind_unresponsive_ones(dead: int) -> None:
    addresses = [A, B, C, D][: dead + 1]
    inner, result = _run({addresses[-1]: _Plan(delay=0.4)}, addresses)

    assert result.stream is inner.streams[addresses[-1]]
    assert result.elapsed <= 2.0


def test_slow_and_fast_failures_before_working_address() -> None:
    refused = httpcore.ConnectError("refused")
    slow = _Plan(delay=0.6, error=refused)
    _, result = _run({A: slow, B: slow, C: slow, D: _Plan(delay=0.4)}, [A, B, C, D])
    assert result.stream is not None
    assert result.elapsed <= 2.0

    fast = _Plan(delay=0, error=refused)
    _, result = _run({B: fast, D: fast, F: _Plan(delay=0.4)}, [A, B, C, D, E, F])
    assert result.stream is not None
    assert result.elapsed <= 2.0


def test_fast_failures_move_on_at_once_in_resolution_order() -> None:
    fast = _Plan(delay=0, error=httpcore.ConnectError("refused"))
    inner, result = _run({A: fast, B: fast, C: fast}, [A, B, A, C])

    assert [ip for ip, _ in inner.starts] == [A, B, C]
    assert isinstance(result.error, httpcore.ConnectError)
    assert result.elapsed <= 0.05


def test_next_attempt_follows_a_failure_without_delay() -> None:
    plans = {
        A: _Plan(delay=0.1, error=httpcore.ConnectError("refused")),
        B: _Plan(delay=0.01),
    }
    inner, _ = _run(plans, [A, B])

    assert inner.starts[1][1] - 0.1 <= 0.05


def test_prompt_first_address_is_the_only_attempt() -> None:
    inner, result = _run({A: _Plan(delay=0.05)}, [A, B, C])

    assert result.stream is inner.streams[A]
    assert [ip for ip, _ in inner.starts] == [A]


def test_parallel_attempts_are_limited_and_staggered() -> None:
    inner, _ = _run({}, [A, B, C, D, E, F])

    times = [at for _, at in inner.starts]
    assert inner.max_active == 4
    assert all(later - earlier >= 0.1 for earlier, later in zip(times, times[1:], strict=False))


def test_simultaneous_failures_give_one_immediate_start() -> None:
    refused = httpcore.ConnectError("refused")
    inner = _Backend()

    async def scenario() -> None:
        gate = asyncio.Event()
        failing = _Plan(gate=gate, error=refused)
        inner.plans = {A: failing, B: failing}
        asyncio.get_running_loop().call_later(0.4, gate.set)
        with pytest.raises(httpcore.ConnectTimeout):
            await _connect(inner, [A, B, C, D])

    _run_on_virtual_clock(scenario())

    third, fourth = (at for _, at in inner.starts[2:])
    assert third == pytest.approx(0.4)
    assert fourth - third >= 0.1


@pytest.mark.parametrize(
    ("addresses", "plans", "timeout"),
    [
        ([A], {A: _Plan(delay=1.5)}, 2.0),
        ([A], {A: _Plan(delay=1.5)}, None),
        ([A, B, C, D, E, F], {}, 2.0),
        ([A, B, C, D, E, F], {D: _Plan(delay=5.0)}, None),
    ],
)
def test_waiting_without_a_possible_start_does_not_spin(
    addresses: list[str],
    plans: dict[str, _Plan],
    timeout: float | None,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    original_wait = asyncio.wait
    calls = 0

    async def counting_wait(*args: Any, **kwargs: Any) -> Any:
        nonlocal calls
        calls += 1
        assert calls <= 20, "scheduler is spinning"
        return await original_wait(*args, **kwargs)

    monkeypatch.setattr(asyncio, "wait", counting_wait)

    _run(plans, addresses, timeout)


# --- Exceptions and degradation (DoD 5, 6) ---


def test_all_failures_keep_current_exception_types() -> None:
    timeout_error = httpcore.ConnectTimeout("slow")
    _, result = _run({A: _Plan(delay=0, error=timeout_error)}, [A])
    assert result.error is timeout_error

    os_error = OSError("unreachable")
    _, result = _run({A: _Plan(delay=0, error=os_error)}, [A])
    assert isinstance(result.error, httpcore.ConnectError)
    assert result.error.__cause__ is os_error


def test_exhaustion_after_a_failure_is_a_timeout_with_cause(
    caplog: pytest.LogCaptureFixture,
) -> None:
    refused = httpcore.ConnectError("refused")
    _, result = _run({A: _Plan(delay=0, error=refused)}, [A, B])

    assert isinstance(result.error, httpcore.ConnectTimeout)
    assert result.error.__cause__ is refused
    assert [(e["ip"], e["error"]) for e in _events(caplog, FAILED)] == [
        (A, "refused"),
        (B, EXHAUSTED),
    ]
    (summary,) = _events(caplog, ALL_FAILED)
    assert (summary["attempted_count"], summary["error"]) == (2, EXHAUSTED)
    assert summary["budget_exhausted"] is True


def test_no_timeout_means_no_budget() -> None:
    inner, result = _run({A: _Plan(delay=100.0)}, [A], timeout=None)

    assert result.stream is inner.streams[A]
    assert inner.calls[0]["timeout"] is None


def test_preview_degrades_with_timeout_reason(monkeypatch: pytest.MonkeyPatch) -> None:
    clear_dns_cache()
    inner = _Backend()

    async def fake_connect_tcp(_: httpcore.AnyIOBackend, *args: Any, **kwargs: Any) -> Any:
        return await inner.connect_tcp(*args, **kwargs)

    async def fake_getaddrinfo(host: str, port: int, **_: Any) -> list[tuple[Any, ...]]:
        return [
            (socket.AF_INET, socket.SOCK_STREAM, socket.IPPROTO_TCP, "", (ip, port))
            for ip in (A, B, C, D)
        ]

    async def scenario() -> tuple[str | None, float]:
        loop = asyncio.get_running_loop()
        monkeypatch.setattr(loop, "getaddrinfo", fake_getaddrinfo)
        preview = await ItemPreviewService().fetch_preview("https://shop.example/item")
        return preview.fallback_reason, loop.time()

    monkeypatch.setattr(httpcore.AnyIOBackend, "connect_tcp", fake_connect_tcp)
    reason, elapsed = _run_on_virtual_clock(scenario())
    clear_dns_cache()

    assert reason == "timeout"
    assert 1.95 <= elapsed <= 2.05
    assert [call["host"] for call in inner.calls] == [A, B, C, D]


# --- Cleanup (DoD 7) ---


def test_simultaneous_successes_keep_the_earlier_attempt() -> None:
    inner = _Backend()

    async def scenario() -> httpcore.AsyncNetworkStream:
        gate = asyncio.Event()
        inner.plans = {A: _Plan(gate=gate), B: _Plan(gate=gate)}
        asyncio.get_running_loop().call_later(0.4, gate.set)
        stream = await _connect(inner, [A, B])
        _assert_no_leftover_tasks()
        return stream

    stream = _run_on_virtual_clock(scenario())

    assert stream is inner.streams[A]
    assert not inner.streams[A].closed
    assert inner.streams[B].closed


def test_stream_returned_despite_cancellation_is_closed(
    caplog: pytest.LogCaptureFixture,
) -> None:
    inner, result = _run({A: _Plan(ignores_cancel=True), B: _Plan(delay=0.1)}, [A, B])

    assert result.stream is inner.streams[B]
    assert inner.streams[A].closed
    assert not _events(caplog, FAILED)
    assert not _events(caplog, ALL_FAILED)


def test_surplus_close_error_does_not_change_the_result(
    caplog: pytest.LogCaptureFixture,
) -> None:
    inner = _Backend()
    inner.plans = {
        A: _Plan(ignores_cancel=True, close_error=OSError("close failed")),
        B: _Plan(delay=0.1),
    }

    stream = _run_on_virtual_clock(_connect(inner, [A, B]))

    assert stream is inner.streams[B]
    assert len(_events(caplog, "ssrf_surplus_connection_close_failed")) == 1


@pytest.mark.parametrize("cancel_times", [(0.6,), (0.6, 0.65)])
def test_caller_cancellation_leaves_nothing_behind(
    cancel_times: tuple[float, ...], caplog: pytest.LogCaptureFixture
) -> None:
    inner = _Backend()
    inner.plans = {A: _Plan(cancel_delay=0.2), B: _Plan(cancel_delay=0.2)}

    async def scenario() -> None:
        loop = asyncio.get_running_loop()
        caller = asyncio.create_task(_connect(inner, [A, B]))
        for at in cancel_times:
            loop.call_at(at, caller.cancel)
        with pytest.raises(asyncio.CancelledError):
            await caller
        assert inner.active == 0
        _assert_no_leftover_tasks()

    _run_on_virtual_clock(scenario())

    assert not _events(caplog, FAILED)
    assert not _events(caplog, ALL_FAILED)


@pytest.mark.parametrize("cancel_times", [(0.4,), (0.4, 0.55)])
def test_cancellation_during_cleanup_closes_the_winner(
    cancel_times: tuple[float, ...], caplog: pytest.LogCaptureFixture
) -> None:
    # B wins at 0.35 s; A needs until 0.45 s to stop; closing B takes until 0.65 s.
    inner = _Backend()
    inner.plans = {A: _Plan(cancel_delay=0.1), B: _Plan(delay=0.1, close_delay=0.2)}

    async def scenario() -> None:
        loop = asyncio.get_running_loop()
        caller = asyncio.create_task(_connect(inner, [A, B]))
        for at in cancel_times:
            loop.call_at(at, caller.cancel)
        with pytest.raises(asyncio.CancelledError):
            await caller
        assert inner.streams[B].closed
        _assert_no_leftover_tasks()

    _run_on_virtual_clock(scenario())

    assert not _events(caplog, ALL_FAILED)


def test_unhandled_success_and_failure_on_cancellation(
    caplog: pytest.LogCaptureFixture,
) -> None:
    inner = _Backend()

    async def scenario() -> None:
        gate = asyncio.Event()
        asyncio.get_running_loop().call_later(0.4, gate.set)
        caller = asyncio.create_task(_connect(inner, [A, B]))
        inner.plans = {
            A: _Plan(gate=gate, error=httpcore.ConnectError("refused")),
            B: _Plan(gate=gate, cancels=caller),
        }
        with pytest.raises(asyncio.CancelledError):
            await caller
        _assert_no_leftover_tasks()

    _run_on_virtual_clock(scenario())

    assert inner.streams[B].closed
    assert [(e["ip"], e["error"]) for e in _events(caplog, FAILED)] == [(A, "refused")]
    assert not _events(caplog, ALL_FAILED)


def test_cancel_scope_of_the_caller_reports_timeout() -> None:
    inner = _Backend()

    async def scenario() -> None:
        with pytest.raises(TimeoutError):
            with anyio.fail_after(0.6):
                await _connect(inner, [A, B])
        _assert_no_leftover_tasks()
        assert inner.active == 0

    _run_on_virtual_clock(scenario())


def test_unexpected_exception_is_raised_unchanged(caplog: pytest.LogCaptureFixture) -> None:
    boom = ValueError("boom")
    inner = _Backend()

    async def scenario() -> None:
        gate = asyncio.Event()
        inner.plans = {
            B: _Plan(gate=gate, error=httpcore.ConnectError("refused")),
            C: _Plan(gate=gate, error=boom),
            D: _Plan(gate=gate),
        }
        asyncio.get_running_loop().call_later(0.8, gate.set)
        with pytest.raises(ValueError) as raised:
            await _connect(inner, [A, B, C, D, E])
        assert raised.value is boom
        _assert_no_leftover_tasks()

    _run_on_virtual_clock(scenario())

    assert inner.streams[D].closed
    assert E not in [call["host"] for call in inner.calls]
    assert [(e["ip"], e["error"]) for e in _events(caplog, FAILED)] == [
        (B, "refused"),
        (C, "boom"),
    ]
    (summary,) = _events(caplog, ALL_FAILED)
    assert (summary["attempted_count"], summary["error"]) == (4, "boom")
    assert "budget_exhausted" not in summary


# --- An attempt that cancels itself ---


@pytest.mark.parametrize("delay", [0.0, 0.1])
def test_self_cancelled_attempt_is_fatal_not_a_caller_cancellation(
    delay: float, caplog: pytest.LogCaptureFixture
) -> None:
    inner = _Backend()
    inner.plans = {A: _Plan(delay=delay, cancels_itself=True), B: _Plan(delay=0)}

    async def scenario() -> None:
        # CancelledError is not a RuntimeError: it would fail this block.
        with pytest.raises(RuntimeError, match="cancelled itself"):
            await _connect(inner, [A, B])
        caller = asyncio.current_task()
        assert caller is not None
        assert caller.cancelling() == 0
        _assert_no_leftover_tasks()

    _run_on_virtual_clock(scenario())

    assert [call["host"] for call in inner.calls] == [A]
    assert [e["ip"] for e in _events(caplog, FAILED)] == [A]
    (summary,) = _events(caplog, ALL_FAILED)
    assert summary["attempted_count"] == 1
    assert "budget_exhausted" not in summary


def test_self_cancelled_attempt_unhandled_on_caller_cancellation_is_logged(
    caplog: pytest.LogCaptureFixture,
) -> None:
    inner = _Backend()

    async def scenario() -> None:
        gate = asyncio.Event()
        asyncio.get_running_loop().call_later(0.4, gate.set)
        caller = asyncio.create_task(_connect(inner, [A, B]))
        inner.plans = {
            A: _Plan(gate=gate, cancels_itself=True),
            B: _Plan(gate=gate, cancels=caller),
        }
        with pytest.raises(asyncio.CancelledError):
            await caller
        _assert_no_leftover_tasks()

    _run_on_virtual_clock(scenario())

    assert [e["ip"] for e in _events(caplog, FAILED)] == [A]
    assert not _events(caplog, ALL_FAILED)


# --- Parameters and logging (DoD 8, 10, 12) ---


def test_every_attempt_gets_the_same_connection_parameters() -> None:
    inner = _Backend()
    option = (socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)

    async def scenario() -> None:
        with pytest.raises(httpcore.ConnectTimeout):
            await _connect(inner, [A, B, C], local_address="0.0.0.0", socket_options=iter([option]))

    _run_on_virtual_clock(scenario())

    assert [call.pop("host") for call in inner.calls] == [A, B, C]
    expected = {
        "port": PORT,
        "timeout": 2.0,
        "local_address": "0.0.0.0",
        "socket_options": [option],
    }
    assert inner.calls == [expected] * 3


def test_fast_failures_have_no_exhaustion_mark(caplog: pytest.LogCaptureFixture) -> None:
    fast = _Plan(delay=0, error=httpcore.ConnectError("refused"))
    _run({A: fast, B: fast}, [A, B])

    assert [(e["host"], e["ip"], e["port"]) for e in _events(caplog, FAILED)] == [
        (HOST, A, PORT),
        (HOST, B, PORT),
    ]
    (summary,) = _events(caplog, ALL_FAILED)
    assert (summary["host"], summary["port"], summary["attempted_count"]) == (HOST, PORT, 2)
    assert summary["error"] == "refused"
    assert "budget_exhausted" not in summary


def test_url_credentials_never_reach_connect_or_log(caplog: pytest.LogCaptureFixture) -> None:
    inner = _Backend()
    secret = "s3cret-token"

    async def scenario() -> None:
        async with httpx.AsyncClient(transport=SSRFSafeTransport(inner_backend=inner)) as client:
            with pytest.raises(SSRFBlockedError):
                await client.get(f"https://user:{secret}@93.184.216.34/item")

    _run_on_virtual_clock(scenario())

    assert not inner.calls
    assert all(secret not in str(record.__dict__) for record in caplog.records)
