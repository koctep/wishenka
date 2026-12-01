"""Regression for WISHENKA-231: one connect budget for all pinned addresses of a host.

``SSRFSafeNetworkBackend.connect_tcp`` must not give each pinned address the full connect
timeout in turn: the total wait would grow with the number of dead addresses.

All timings run on a virtual clock: no network, no real sleeping, no dependence on machine load.
"""

import asyncio
import selectors
from collections.abc import Coroutine, Iterable
from typing import Any
from unittest.mock import AsyncMock

import httpcore
import pytest

from wishenka.items.ssrf import SSRFSafeNetworkBackend, _pinned_ips_var

pytestmark = pytest.mark.timeout(30)

HOST, PORT = "multi.example", 443
BUDGET = 2.0
TOLERANCE = 0.05
WORKING_CONNECT_SECONDS = 0.4
# Virtual seconds: bounds a scenario that never finishes by itself.
SCENARIO_LIMIT = 120.0


class _VirtualClockSelector(selectors.DefaultSelector):
    """Selector that advances a virtual clock instead of sleeping until the next timer."""

    def __init__(self) -> None:
        super().__init__()
        self.now = 0.0

    def select(self, timeout: float | None = None) -> list[tuple[selectors.SelectorKey, int]]:
        if timeout is None:
            # No timer to jump to; the pytest timeout bounds this wait.
            return super().select(timeout)
        events = super().select(0)
        if not events and timeout > 0:
            self.now += timeout
        return events


class VirtualClockLoop(asyncio.SelectorEventLoop):
    """Event loop whose timers run on virtual time (no real I/O or threads expected)."""

    def __init__(self) -> None:
        self._clock = _VirtualClockSelector()
        super().__init__(self._clock)

    def time(self) -> float:
        return self._clock.now


class _FakeBackend(httpcore.AsyncNetworkBackend):
    """Inner backend honoring ``timeout`` like the real one.

    Addresses listed in ``working`` connect after the given delay; all others never answer.
    """

    def __init__(self, working: dict[str, tuple[float, httpcore.AsyncNetworkStream]]) -> None:
        self._working = working

    async def connect_tcp(
        self,
        host: str,
        port: int,
        timeout: float | None = None,
        local_address: str | None = None,
        socket_options: Iterable[Any] | None = None,
    ) -> httpcore.AsyncNetworkStream:
        delay, stream = self._working.get(host, (float("inf"), None))
        if timeout is not None and delay > timeout:
            await asyncio.sleep(timeout)
            raise httpcore.ConnectTimeout(f"timed out connecting to {host}")
        await asyncio.sleep(delay)
        assert stream is not None
        return stream


def _run_on_virtual_clock[T](scenario: Coroutine[Any, Any, T]) -> T:
    async def bounded() -> T:
        return await asyncio.wait_for(scenario, SCENARIO_LIMIT)

    return asyncio.run(bounded(), loop_factory=VirtualClockLoop)


def _dead_addresses(count: int) -> list[str]:
    return [f"93.184.216.{index}" for index in range(1, count + 1)]


@pytest.mark.parametrize("address_count", [4, 10])
def test_unresponsive_addresses_share_one_connect_budget(address_count: int) -> None:
    """DoD 1: the failure arrives after one budget, whatever the number of addresses."""

    async def scenario() -> float:
        loop = asyncio.get_running_loop()
        token = _pinned_ips_var.set({(HOST, PORT): _dead_addresses(address_count)})
        try:
            started = loop.time()
            with pytest.raises(httpcore.ConnectTimeout):
                await SSRFSafeNetworkBackend(_FakeBackend({})).connect_tcp(
                    HOST, PORT, timeout=BUDGET
                )
            return loop.time() - started
        finally:
            _pinned_ips_var.reset(token)

    elapsed = _run_on_virtual_clock(scenario())

    assert BUDGET - TOLERANCE <= elapsed <= BUDGET + TOLERANCE, (
        f"{address_count} unresponsive addresses took {elapsed:.2f} s, budget is {BUDGET} s"
    )


def test_working_address_behind_unresponsive_one_connects_within_budget() -> None:
    """DoD 2: a dead first address must not push the working one beyond the budget."""
    (dead,) = _dead_addresses(1)
    working = "151.101.1.69"
    stream = AsyncMock(spec=httpcore.AsyncNetworkStream)
    inner = _FakeBackend({working: (WORKING_CONNECT_SECONDS, stream)})

    async def scenario() -> tuple[httpcore.AsyncNetworkStream, float]:
        loop = asyncio.get_running_loop()
        token = _pinned_ips_var.set({(HOST, PORT): [dead, working]})
        try:
            started = loop.time()
            connected = await SSRFSafeNetworkBackend(inner).connect_tcp(HOST, PORT, timeout=BUDGET)
            return connected, loop.time() - started
        finally:
            _pinned_ips_var.reset(token)

    connected, elapsed = _run_on_virtual_clock(scenario())

    assert connected is stream
    # DoD 2 is a hard upper bound: no extra tolerance on top of it.
    assert elapsed <= BUDGET, f"connected after {elapsed:.2f} s, budget is {BUDGET} s"
