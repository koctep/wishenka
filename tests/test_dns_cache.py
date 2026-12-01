"""Automated failing repro tests for WISHENKA-94 (TTL/LRU DNS caching & single-flight).

Verifies that ``resolve_and_validate_host``:
1. Reuses validated DNS results within TTL (including case/trailing-dot normalization).
2. Expires cached entries after TTL and re-runs full SSRF validation.
3. Never caches SSRF-blocked resolutions or transient DNS errors.
4. Enforces bounded LRU capacity by evicting the least recently used domain.
5. Coalesces concurrent cold-cache misses for the same domain (single-flight).
6. Keeps a shared check alive while anyone still waits for it, stops it after the last
   waiter is cancelled and hands every waiter its outcome (WISHENKA-279).
7. Stores nothing when the cache is disabled by zero capacity or TTL.
8. Shares one check of a hostname between all ports without weakening SSRF protection
   (WISHENKA-280).
"""

import asyncio
import gc
import ipaddress
import logging
import socket
import ssl
from collections.abc import AsyncIterator, Callable, Iterable
from typing import Any
from unittest.mock import AsyncMock, patch

import httpcore
import httpx
import pytest

from wishenka.bot import capture
from wishenka.items import ssrf
from wishenka.items.exceptions import InvalidUrlSchemeError, SSRFBlockedError
from wishenka.items.fetcher import UrlMetadataService, validate_url
from wishenka.items.ssrf import resolve_and_validate_host

pytestmark = pytest.mark.timeout(30)


def _make_addrinfo(ip: str, port: int) -> list[tuple[Any, ...]]:
    family = socket.AF_INET6 if ":" in ip else socket.AF_INET
    sockaddr = (ip, port, 0, 0) if family == socket.AF_INET6 else (ip, port)
    return [(family, socket.SOCK_STREAM, socket.IPPROTO_TCP, "", sockaddr)]


class TestDNSCacheBehavior:
    """Behavioral failing repros for verified DNS caching in resolve_and_validate_host."""

    async def test_dns_cache_reuses_verified_ips_within_ttl(
        self,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        """Repeated lookups within TTL must hit cache and normalize host case/trailing dot."""
        mock_getaddrinfo = AsyncMock(return_value=_make_addrinfo("93.184.216.34", 443))
        monkeypatch.setattr(asyncio.get_running_loop(), "getaddrinfo", mock_getaddrinfo)

        first = await resolve_and_validate_host("shop.example.com", 443)
        first.append("1.2.3.4")  # Mutating caller's list must not corrupt cached entry.
        second = await resolve_and_validate_host("SHOP.Example.COM.", 443)

        assert second == ["93.184.216.34"]
        assert mock_getaddrinfo.await_count == 1

    async def test_dns_cache_expires_after_ttl_and_revalidates_ssrf(
        self,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        """Entries must expire after TTL and re-run DNS resolution + SSRF validation."""
        clock = {"now": 1000.0}
        responses = [
            _make_addrinfo("93.184.216.34", 80),
            _make_addrinfo("127.0.0.1", 80),
        ]
        mock_getaddrinfo = AsyncMock(side_effect=responses)
        monkeypatch.setattr(asyncio.get_running_loop(), "getaddrinfo", mock_getaddrinfo)

        with patch("time.monotonic", side_effect=lambda: clock["now"]):
            assert await resolve_and_validate_host("ttl.example.com", 80) == ["93.184.216.34"]
            assert mock_getaddrinfo.await_count == 1

            # Within 60s TTL: must use cached value without calling getaddrinfo.
            clock["now"] += 30.0
            assert await resolve_and_validate_host("ttl.example.com", 80) == ["93.184.216.34"]
            assert mock_getaddrinfo.await_count == 1

            # Past 60s TTL: must re-resolve and block the newly returned private IP.
            clock["now"] += 31.0
            with pytest.raises(SSRFBlockedError):
                await resolve_and_validate_host("ttl.example.com", 80)
            assert mock_getaddrinfo.await_count == 2

    async def test_dns_cache_does_not_cache_ssrf_blocked_or_dns_errors(
        self,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        """SSRF-blocked domains and transient DNS errors must never be cached."""
        ssrf_mock = AsyncMock(
            side_effect=[
                _make_addrinfo("127.0.0.1", 443),
                _make_addrinfo("93.184.216.34", 443),
            ]
        )
        monkeypatch.setattr(asyncio.get_running_loop(), "getaddrinfo", ssrf_mock)

        with pytest.raises(SSRFBlockedError):
            await resolve_and_validate_host("blocked-then-safe.example.com", 443)
        assert await resolve_and_validate_host("blocked-then-safe.example.com", 443) == [
            "93.184.216.34"
        ]
        assert ssrf_mock.await_count == 2

        dns_err_mock = AsyncMock(
            side_effect=[
                socket.gaierror("temporary failure in name resolution"),
                _make_addrinfo("93.184.216.34", 443),
            ]
        )
        monkeypatch.setattr(asyncio.get_running_loop(), "getaddrinfo", dns_err_mock)

        assert await resolve_and_validate_host("flaky-dns.example.com", 443) == []
        assert await resolve_and_validate_host("flaky-dns.example.com", 443) == ["93.184.216.34"]
        assert dns_err_mock.await_count == 2

    async def test_dns_cache_evicts_lru_when_capacity_exceeded(
        self,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        """Exceeding default cache capacity (512) must evict the least recently used host."""
        mock_getaddrinfo = AsyncMock(
            side_effect=lambda host, port, *args, **kwargs: _make_addrinfo(
                "93.184.216.34", int(port)
            )
        )
        monkeypatch.setattr(asyncio.get_running_loop(), "getaddrinfo", mock_getaddrinfo)

        for idx in range(512):
            await resolve_and_validate_host(f"lru-{idx}.example.com", 80)
        assert mock_getaddrinfo.await_count == 512

        # Touch lru-0 so it becomes MRU and lru-1 becomes LRU.
        await resolve_and_validate_host("lru-0.example.com", 80)
        assert mock_getaddrinfo.await_count == 512

        # Insert 513th distinct host, which must evict lru-1.
        await resolve_and_validate_host("lru-512.example.com", 80)
        assert mock_getaddrinfo.await_count == 513

        # lru-0 must still be cached; lru-1 must have been evicted.
        await resolve_and_validate_host("lru-0.example.com", 80)
        assert mock_getaddrinfo.await_count == 513

        await resolve_and_validate_host("lru-1.example.com", 80)
        assert mock_getaddrinfo.await_count == 514

    async def test_dns_cache_coalesces_concurrent_misses_single_flight(
        self,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        """Concurrent cold-cache misses for the same host must share one getaddrinfo call."""

        async def slow_getaddrinfo(
            host: str, port: Any, *args: Any, **kwargs: Any
        ) -> list[tuple[Any, ...]]:
            await asyncio.sleep(0.02)
            return _make_addrinfo("93.184.216.34", int(port))

        mock_getaddrinfo = AsyncMock(side_effect=slow_getaddrinfo)
        monkeypatch.setattr(asyncio.get_running_loop(), "getaddrinfo", mock_getaddrinfo)

        results = await asyncio.gather(
            *(resolve_and_validate_host("burst.example.com", 443) for _ in range(10))
        )

        assert all(res == ["93.184.216.34"] for res in results)
        assert mock_getaddrinfo.await_count == 1

    async def test_dns_cache_structured_logging_events(
        self,
        monkeypatch: pytest.MonkeyPatch,
        caplog: pytest.LogCaptureFixture,
    ) -> None:
        """Structured debug logs must cover cache miss, hit, coalescing, expiry, and eviction."""
        clock = {"now": 2000.0}

        async def delayed_getaddrinfo(
            host: str, port: Any, *args: Any, **kwargs: Any
        ) -> list[tuple[Any, ...]]:
            await asyncio.sleep(0)
            return _make_addrinfo("93.184.216.34", int(port))

        mock_getaddrinfo = AsyncMock(side_effect=delayed_getaddrinfo)
        monkeypatch.setattr(asyncio.get_running_loop(), "getaddrinfo", mock_getaddrinfo)

        with (
            patch("time.monotonic", side_effect=lambda: clock["now"]),
            caplog.at_level(logging.DEBUG, logger="wishenka.items"),
        ):
            # 1. Concurrent cold-cache lookups -> 1 miss + 1 coalesced
            await asyncio.gather(
                resolve_and_validate_host("log-test.example.com", 443),
                resolve_and_validate_host("log-test.example.com", 443),
            )
            # 2. Warm lookup -> cache hit
            await resolve_and_validate_host("log-test.example.com", 443)
            # 3. Expire TTL -> expired + miss
            clock["now"] += 61.0
            await resolve_and_validate_host("log-test.example.com", 443)
            # 4. Fill beyond capacity (512) to trigger LRU eviction
            for idx in range(512):
                await resolve_and_validate_host(f"evict-{idx}.example.com", 80)

        events = [getattr(record, "event", None) for record in caplog.records]
        assert "dns_cache_miss" in events
        assert "dns_single_flight_coalesced" in events
        assert "dns_cache_hit" in events
        assert "dns_cache_expired" in events
        assert "dns_cache_evicted" in events


_SHARED_HOST = "shared.example.com"
_SAFE_IP = "93.184.216.34"
_WAIT_SECONDS = 5.0
# Loop iterations (not wall-clock time) that let a cancellation reach every dependent task.
_SETTLE_ITERATIONS = 10
# A cancelled lookup needs several loop iterations to stop, so a caller that does not wait
# for the shared task to finish is detected.
_CLEANUP_ITERATIONS = 5


class _GatedDNS:
    """Controllable ``getaddrinfo``: blocks until ``answer`` and counts calls and cancels."""

    def __init__(self) -> None:
        self.calls = 0
        self.cancellations = 0
        self.stopped = 0
        self._gate = asyncio.Event()
        self._outcome: str | BaseException = _SAFE_IP

    def answer(self, outcome: str | BaseException = _SAFE_IP) -> None:
        """Release pending and future lookups with an IP address or an error to raise."""
        self._outcome = outcome
        self._gate.set()

    async def getaddrinfo(
        self, host: str, port: Any, *args: Any, **kwargs: Any
    ) -> list[tuple[Any, ...]]:
        self.calls += 1
        try:
            await self._gate.wait()
        except asyncio.CancelledError:
            self.cancellations += 1
            for _ in range(_CLEANUP_ITERATIONS):
                await asyncio.sleep(0)
            self.stopped += 1
            raise
        if isinstance(self._outcome, BaseException):
            raise self._outcome
        return _make_addrinfo(self._outcome, int(port))


async def _wait_until(predicate: Callable[[], bool]) -> None:
    async def poll() -> None:
        while not predicate():
            await asyncio.sleep(0)

    await asyncio.wait_for(poll(), _WAIT_SECONDS)


async def _finish(*tasks: asyncio.Task[list[str]]) -> None:
    """Wait (bounded) for tasks to finish without raising their outcome into the test."""
    _, pending = await asyncio.wait(tasks, timeout=_WAIT_SECONDS)
    assert not pending, f"{len(pending)} call(s) did not finish in time"


def _state(task: asyncio.Task[list[str]]) -> str:
    if not task.done():
        return "pending"
    if task.cancelled():
        return "cancelled"
    error = task.exception()
    return f"{type(error).__name__}: {error}" if error else f"ok: {task.result()}"


class _SharedCheck:
    """Concurrent checks of one cold domain that join a single DNS lookup."""

    def __init__(self, dns: _GatedDNS, caplog: pytest.LogCaptureFixture) -> None:
        self.dns = dns
        self.tasks: list[asyncio.Task[list[str]]] = []
        self.loop_errors: list[str] = []
        self._caplog = caplog
        self._tasks_before: set[asyncio.Task[Any]] = set()

    def _coalesced(self) -> int:
        return sum(
            getattr(record, "event", None) == "dns_single_flight_coalesced"
            for record in self._caplog.records
        )

    def spawn(
        self,
        *,
        private: bool = False,
        port: int = 443,
        forbidden_networks: tuple[ssrf.IPNetwork, ...] | None = None,
    ) -> asyncio.Task[list[str]]:
        async def check() -> list[str]:
            if private:
                # Task-local: marks only this caller as a private link preview.
                capture._preview_active.set(True)
            return await resolve_and_validate_host(
                _SHARED_HOST, port, forbidden_networks=forbidden_networks
            )

        task = asyncio.create_task(check())
        self.tasks.append(task)
        return task

    def snapshot(self) -> None:
        """Remember the tasks that existed before the scenario."""
        self._tasks_before = asyncio.all_tasks()

    async def start(
        self, follower_count: int = 3
    ) -> tuple[asyncio.Task[list[str]], list[asyncio.Task[list[str]]]]:
        """Start a leader and followers, all waiting for the unanswered lookup."""
        self.snapshot()
        leader = self.spawn()
        await _wait_until(lambda: self.dns.calls == 1)
        followers = [self.spawn() for _ in range(follower_count)]
        await _wait_until(lambda: self._coalesced() == follower_count)
        return leader, followers

    async def join(self, *, port: int = 443) -> asyncio.Task[list[str]]:
        """Start one more check and wait until it joins (or wrongly starts a lookup)."""
        coalesced, calls = self._coalesced(), self.dns.calls
        task = self.spawn(port=port)
        await _wait_until(lambda: self._coalesced() > coalesced or self.dns.calls > calls)
        return task

    async def cancel(
        self,
        cancelled: list[asyncio.Task[list[str]]],
        survivors: list[asyncio.Task[list[str]]],
    ) -> None:
        """Cancel some callers before DNS answers; the others must keep waiting."""
        for task in cancelled:
            task.cancel()
        await _finish(*cancelled)
        assert [_state(task) for task in cancelled] == ["cancelled"] * len(cancelled)
        if survivors:
            for _ in range(_SETTLE_ITERATIONS):
                await asyncio.sleep(0)
            assert [_state(task) for task in survivors] == ["pending"] * len(survivors), (
                "calls that nobody cancelled must keep waiting for the shared check"
            )
            assert self.dns.cancellations == 0, "shared check was stopped with waiters left"

    def assert_nothing_left(self) -> None:
        """No unfinished check, extra task or unretrieved asyncio exception remains."""
        assert not ssrf._in_flight_resolutions.get(asyncio.get_running_loop())
        extra_tasks = asyncio.all_tasks() - self._tasks_before - set(self.tasks)
        assert not extra_tasks
        self.assert_no_loop_errors()

    def assert_no_loop_errors(self) -> None:
        gc.collect()
        assert self.loop_errors == []

    async def close(self) -> None:
        """Release the lookup and reap tasks so a failed assertion cannot leave work behind."""
        self.dns.answer()
        for task in self.tasks:
            task.cancel()
        if self.tasks:
            await asyncio.wait(self.tasks, timeout=_WAIT_SECONDS)
        for task in self.tasks:
            if task.done() and not task.cancelled():
                task.exception()


@pytest.fixture
async def shared_check(
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> AsyncIterator[_SharedCheck]:
    caplog.set_level(logging.DEBUG, logger="wishenka.items")
    loop = asyncio.get_running_loop()
    dns = _GatedDNS()
    monkeypatch.setattr(loop, "getaddrinfo", dns.getaddrinfo)
    check = _SharedCheck(dns, caplog)
    previous_handler = loop.get_exception_handler()
    loop.set_exception_handler(lambda _, context: check.loop_errors.append(context["message"]))
    try:
        yield check
    finally:
        await check.close()
        loop.set_exception_handler(previous_handler)


class TestSharedCheckLeaderCancellation:
    """Cancelling the caller that started a shared check must affect only that caller."""

    async def test_followers_get_result_when_leader_cancelled(
        self, shared_check: _SharedCheck
    ) -> None:
        """AC-8: followers get the address from one lookup and the result is cached."""
        leader, followers = await shared_check.start()
        await shared_check.cancel([leader], followers)

        shared_check.dns.answer()
        await _finish(*followers)

        assert [_state(task) for task in followers] == [f"ok: {[_SAFE_IP]}"] * 3
        assert await asyncio.wait_for(
            resolve_and_validate_host(_SHARED_HOST, 443), _WAIT_SECONDS
        ) == [_SAFE_IP]
        assert shared_check.dns.calls == 1
        shared_check.assert_nothing_left()

    @pytest.mark.parametrize("error_type", [RuntimeError, UnicodeError])
    async def test_followers_get_unexpected_error_when_leader_cancelled(
        self, shared_check: _SharedCheck, error_type: type[Exception]
    ) -> None:
        """AC-5: followers get the lookup's error; nothing is cached and a retry works."""
        leader, followers = await shared_check.start()
        await shared_check.cancel([leader], followers)

        shared_check.dns.answer(error_type("resolver exploded"))
        await _finish(*followers)

        expected = f"{error_type.__name__}: resolver exploded"
        assert [_state(task) for task in followers] == [expected] * 3
        assert shared_check.dns.calls == 1
        assert ssrf._dns_cache.get(_SHARED_HOST) is None
        shared_check.assert_nothing_left()

        shared_check.dns.answer()
        assert await asyncio.wait_for(
            resolve_and_validate_host(_SHARED_HOST, 443), _WAIT_SECONDS
        ) == [_SAFE_IP]
        assert shared_check.dns.calls == 2

    async def test_followers_get_ssrf_block_when_leader_cancelled(
        self, shared_check: _SharedCheck
    ) -> None:
        """AC-9: a forbidden address blocks every follower and is not cached."""
        leader, followers = await shared_check.start()
        await shared_check.cancel([leader], followers)

        shared_check.dns.answer("127.0.0.1")
        await _finish(*followers)

        for task in followers:
            with pytest.raises(SSRFBlockedError):
                task.result()
        assert shared_check.dns.calls == 1
        assert ssrf._dns_cache.get(_SHARED_HOST) is None
        shared_check.assert_nothing_left()

    async def test_followers_get_empty_list_on_dns_error_when_leader_cancelled(
        self, shared_check: _SharedCheck
    ) -> None:
        """AC-9: ``socket.gaierror`` gives every follower ``[]`` and is not cached."""
        leader, followers = await shared_check.start()
        await shared_check.cancel([leader], followers)

        shared_check.dns.answer(socket.gaierror("temporary failure in name resolution"))
        await _finish(*followers)

        assert [_state(task) for task in followers] == ["ok: []"] * 3
        assert shared_check.dns.calls == 1
        assert ssrf._dns_cache.get(_SHARED_HOST) is None
        shared_check.assert_nothing_left()

    async def test_new_call_after_leader_cancelled_joins_same_check(
        self, shared_check: _SharedCheck
    ) -> None:
        """AC-10: a late caller shares the followers' lookup and result."""
        leader, followers = await shared_check.start()
        await shared_check.cancel([leader], followers)
        late = await shared_check.join()
        assert shared_check.dns.calls == 1

        shared_check.dns.answer()
        await _finish(*followers, late)

        assert [_state(task) for task in [*followers, late]] == [f"ok: {[_SAFE_IP]}"] * 4
        assert shared_check.dns.calls == 1
        shared_check.assert_nothing_left()

    async def test_last_follower_gets_result_when_leader_and_others_cancelled(
        self, shared_check: _SharedCheck
    ) -> None:
        """AC-11: one remaining waiter is enough to keep the shared check running."""
        leader, followers = await shared_check.start()
        await shared_check.cancel([leader, *followers[:2]], followers[2:])

        shared_check.dns.answer()
        await _finish(followers[2])

        assert _state(followers[2]) == f"ok: {[_SAFE_IP]}"
        assert shared_check.dns.calls == 1
        assert ssrf._dns_cache.get(_SHARED_HOST) == [_SAFE_IP]
        shared_check.assert_nothing_left()

    @pytest.mark.parametrize("leader_first", [True, False], ids=["leader-first", "leader-last"])
    async def test_check_runs_until_last_waiter_cancelled(
        self, shared_check: _SharedCheck, leader_first: bool
    ) -> None:
        """AC-12, AC-14: cancelled one by one, only the last cancellation stops the check."""
        leader, followers = await shared_check.start()
        callers = [leader, *followers] if leader_first else [*followers, leader]
        for index, caller in enumerate(callers):
            await shared_check.cancel([caller], callers[index + 1 :])

        # Checked with no extra waiting once the last cancelled call has finished.
        assert shared_check.dns.cancellations == 1
        assert shared_check.dns.stopped == 1
        assert shared_check.dns.calls == 1
        assert ssrf._dns_cache.get(_SHARED_HOST) is None
        shared_check.assert_nothing_left()

        shared_check.dns.answer()
        assert await asyncio.wait_for(
            resolve_and_validate_host(_SHARED_HOST, 443), _WAIT_SECONDS
        ) == [_SAFE_IP]
        assert shared_check.dns.calls == 2

    async def test_late_follower_keeps_check_alive_after_originals_cancelled(
        self, shared_check: _SharedCheck
    ) -> None:
        """AC-13: a caller that joined after the leader left still gets the result."""
        leader, followers = await shared_check.start()
        await shared_check.cancel([leader], followers)
        late = await shared_check.join()
        await shared_check.cancel(followers, [late])

        shared_check.dns.answer()
        await _finish(late)

        assert _state(late) == f"ok: {[_SAFE_IP]}"
        assert shared_check.dns.calls == 1
        assert ssrf._dns_cache.get(_SHARED_HOST) == [_SAFE_IP]
        shared_check.assert_nothing_left()


class TestSharedCheckOutcomes:
    """Every waiter gets the outcome of the shared check; failures are not remembered."""

    async def _assert_retry_succeeds(self, shared_check: _SharedCheck) -> None:
        shared_check.dns.answer()
        assert await asyncio.wait_for(
            resolve_and_validate_host(_SHARED_HOST, 443), _WAIT_SECONDS
        ) == [_SAFE_IP]
        assert shared_check.dns.calls == 2

    async def test_all_callers_get_ssrf_block(self, shared_check: _SharedCheck) -> None:
        """AC-1, AC-2: a forbidden address blocks all four; the next check resolves again."""
        leader, followers = await shared_check.start()

        shared_check.dns.answer("127.0.0.1")
        await _finish(leader, *followers)

        for task in [leader, *followers]:
            with pytest.raises(SSRFBlockedError):
                task.result()
        assert shared_check.dns.calls == 1
        assert ssrf._dns_cache.get(_SHARED_HOST) is None
        shared_check.assert_nothing_left()
        await self._assert_retry_succeeds(shared_check)

    async def test_all_callers_get_empty_list_on_dns_error(
        self, shared_check: _SharedCheck
    ) -> None:
        """AC-3, AC-4: ``socket.gaierror`` gives all four ``[]`` and is not cached."""
        leader, followers = await shared_check.start()

        shared_check.dns.answer(socket.gaierror("temporary failure in name resolution"))
        await _finish(leader, *followers)

        assert [_state(task) for task in [leader, *followers]] == ["ok: []"] * 4
        assert shared_check.dns.calls == 1
        assert ssrf._dns_cache.get(_SHARED_HOST) is None
        shared_check.assert_nothing_left()
        await self._assert_retry_succeeds(shared_check)

    @pytest.mark.parametrize("error_type", [RuntimeError, UnicodeError])
    async def test_all_callers_get_unexpected_error(
        self, shared_check: _SharedCheck, error_type: type[Exception]
    ) -> None:
        """AC-5: all four get the lookup's error; nothing is cached and a retry works."""
        leader, followers = await shared_check.start()

        shared_check.dns.answer(error_type("resolver exploded"))
        await _finish(leader, *followers)

        expected = f"{error_type.__name__}: resolver exploded"
        assert [_state(task) for task in [leader, *followers]] == [expected] * 4
        assert shared_check.dns.calls == 1
        assert ssrf._dns_cache.get(_SHARED_HOST) is None
        shared_check.assert_nothing_left()
        await self._assert_retry_succeeds(shared_check)

    async def test_cancelled_follower_does_not_affect_others(
        self, shared_check: _SharedCheck
    ) -> None:
        """AC-6: only the cancelled follower is affected and the result is cached."""
        leader, followers = await shared_check.start()
        survivors = [leader, *followers[1:]]
        await shared_check.cancel(followers[:1], survivors)

        shared_check.dns.answer()
        await _finish(*survivors)

        assert [_state(task) for task in survivors] == [f"ok: {[_SAFE_IP]}"] * 3
        assert shared_check.dns.calls == 1
        assert ssrf._dns_cache.get(_SHARED_HOST) == [_SAFE_IP]
        shared_check.assert_nothing_left()

    async def test_cancelled_shared_check_cancels_all_callers(
        self, shared_check: _SharedCheck
    ) -> None:
        """AC-7: cancellation of the lookup itself reaches every caller."""
        leader, followers = await shared_check.start()

        shared_check.dns.answer(asyncio.CancelledError())
        await _finish(leader, *followers)

        assert [_state(task) for task in [leader, *followers]] == ["cancelled"] * 4
        assert shared_check.dns.calls == 1
        assert ssrf._dns_cache.get(_SHARED_HOST) is None
        shared_check.assert_nothing_left()
        await self._assert_retry_succeeds(shared_check)


class TestSharedCheckWithoutWaiters:
    """A shared check that nobody waits for is stopped and leaves nothing behind."""

    @pytest.mark.parametrize("follower_count", [0, 3], ids=["leader-only", "all-at-once"])
    async def test_check_stopped_when_all_callers_cancelled(
        self, shared_check: _SharedCheck, follower_count: int
    ) -> None:
        """AC-14: the check has finished as soon as the cancelled calls have."""
        leader, followers = await shared_check.start(follower_count)
        await shared_check.cancel([leader, *followers], [])

        # No extra waiting between the cancelled calls finishing and these checks.
        assert shared_check.dns.cancellations == 1
        assert shared_check.dns.stopped == 1
        assert ssrf._dns_cache.get(_SHARED_HOST) is None
        shared_check.assert_nothing_left()

        shared_check.dns.answer()
        assert await asyncio.wait_for(
            resolve_and_validate_host(_SHARED_HOST, 443), _WAIT_SECONDS
        ) == [_SAFE_IP]
        assert shared_check.dns.calls == 2

    async def test_repeated_cancel_does_not_cut_cleanup_short(
        self, shared_check: _SharedCheck
    ) -> None:
        """AC-14: a second cancel still leaves the caller waiting for the check to stop."""
        leader, _ = await shared_check.start(0)
        leader.cancel()
        await _wait_until(lambda: shared_check.dns.cancellations == 1)
        assert not leader.done()
        leader.cancel()
        await _finish(leader)

        assert _state(leader) == "cancelled"
        assert shared_check.dns.stopped == 1
        shared_check.assert_nothing_left()

    async def test_new_call_after_last_cancel_starts_new_check(
        self, shared_check: _SharedCheck
    ) -> None:
        """AC-15: a new call never joins a stopping check and is not affected by its end."""
        leader, followers = await shared_check.start()
        old_callers = [leader, *followers]
        for task in old_callers:
            task.cancel()
        # Spawned before the cancelled calls or the old check had a chance to finish.
        new = shared_check.spawn()
        await _wait_until(lambda: shared_check.dns.calls == 2 or new.done())
        await _finish(*old_callers)

        assert [_state(task) for task in old_callers] == ["cancelled"] * 4
        assert shared_check.dns.stopped == 1
        assert _state(new) == "pending"

        joined = await shared_check.join()
        assert shared_check.dns.calls == 2

        shared_check.dns.answer()
        await _finish(new, joined)

        assert [_state(task) for task in [new, joined]] == [f"ok: {[_SAFE_IP]}"] * 2
        assert shared_check.dns.calls == 2
        assert shared_check.dns.cancellations == 1
        shared_check.assert_nothing_left()

    async def test_failure_is_retrieved_when_all_callers_cancelled_before_waking(
        self, shared_check: _SharedCheck
    ) -> None:
        """A check that fails with nobody left to read it must not trigger asyncio warnings."""
        leader, followers = await shared_check.start()
        callers = [leader, *followers]

        # The lookup is released first, so the check fails before any caller handles cancel.
        shared_check.dns.answer(RuntimeError("resolver exploded"))
        for task in callers:
            task.cancel()
        await _finish(*callers)

        assert [_state(task) for task in callers] == ["cancelled"] * 4
        assert shared_check.dns.cancellations == 0
        shared_check.assert_nothing_left()

        # Cancelled calls keep their tracebacks, and through them the shared task, alive.
        shared_check.tasks.clear()
        callers.clear()
        del leader, followers, task
        shared_check.assert_no_loop_errors()


class TestSharedCheckLogPrivacy:
    """The shared task logs under the context of the caller that created it."""

    async def test_private_leader_keeps_check_out_of_log_after_cancel(
        self, shared_check: _SharedCheck, caplog: pytest.LogCaptureFixture
    ) -> None:
        """A public follower gets the block, but a private leader's check stays unlogged."""
        shared_check.snapshot()
        leader = shared_check.spawn(private=True)
        await _wait_until(lambda: shared_check.dns.calls == 1)
        follower = await shared_check.join()
        await shared_check.cancel([leader], [follower])

        shared_check.dns.answer("127.0.0.1")
        await _finish(follower)

        with pytest.raises(SSRFBlockedError):
            follower.result()
        events = {getattr(record, "event", None) for record in caplog.records}
        assert "dns_single_flight_coalesced" in events
        assert events.isdisjoint({"dns_cache_miss", "dns_resolution_start", "ssrf_blocked"})
        shared_check.assert_nothing_left()

    async def test_public_leader_logs_ssrf_block_once_for_all_waiters(
        self, shared_check: _SharedCheck, caplog: pytest.LogCaptureFixture
    ) -> None:
        """A forbidden address is logged as one WARNING, however many callers wait."""
        leader, followers = await shared_check.start()

        shared_check.dns.answer("127.0.0.1")
        await _finish(leader, *followers)

        for task in [leader, *followers]:
            with pytest.raises(SSRFBlockedError):
                task.result()
        blocked = [r for r in caplog.records if getattr(r, "event", None) == "ssrf_blocked"]
        assert [(r.name, r.levelno) for r in blocked] == [("wishenka.items", logging.WARNING)]
        assert blocked[0].__dict__["host"] == _SHARED_HOST
        assert blocked[0].__dict__["ip"] == "127.0.0.1"
        assert blocked[0].__dict__["reason"] == "forbidden_ip"
        shared_check.assert_nothing_left()


class TestDisabledDNSCache:
    """Zero capacity or TTL disables storage altogether."""

    def test_zero_capacity_never_stores_entries(self, caplog: pytest.LogCaptureFixture) -> None:
        """AC-16: nothing is added, not even temporarily (no eviction event)."""
        caplog.set_level(logging.DEBUG, logger="wishenka.items")
        cache = ssrf.DNSCache(capacity=0)

        cache.put(_SHARED_HOST, [_SAFE_IP])

        assert len(cache) == 0
        assert cache.get(_SHARED_HOST) is None
        assert "dns_cache_evicted" not in [getattr(r, "event", None) for r in caplog.records]

    def test_zero_ttl_never_stores_entries(self) -> None:
        """AC-17: the size is checked before ``get``, which would drop an expired entry."""
        cache = ssrf.DNSCache(ttl=0.0)

        cache.put(_SHARED_HOST, [_SAFE_IP])

        assert len(cache) == 0
        assert cache.get(_SHARED_HOST) is None


_SHOP_HOST = "shop.example.com"
# Forbids the address every fake DNS answer of these tests returns.
_STRICT_NETWORKS = (ipaddress.ip_network("93.184.216.0/24"),)


def _mock_dns(monkeypatch: pytest.MonkeyPatch, *answers: Any) -> AsyncMock:
    """Replace ``getaddrinfo``: always ``_SAFE_IP``, or ``answers`` one by one."""
    mock = AsyncMock(return_value=_make_addrinfo(_SAFE_IP, 443))
    if answers:
        mock.side_effect = list(answers)
    monkeypatch.setattr(asyncio.get_running_loop(), "getaddrinfo", mock)
    return mock


def _records(caplog: pytest.LogCaptureFixture, event: str) -> list[logging.LogRecord]:
    return [r for r in caplog.records if getattr(r, "event", None) == event]


def _ports(caplog: pytest.LogCaptureFixture, event: str) -> list[Any]:
    return [r.__dict__.get("port") for r in _records(caplog, event)]


async def _resolve(host: str, port: int, **kwargs: Any) -> list[str]:
    return await asyncio.wait_for(resolve_and_validate_host(host, port, **kwargs), _WAIT_SECONDS)


class _MemoryStream(httpcore.AsyncNetworkStream):
    """In-memory stream serving one prepared HTTP response."""

    def __init__(self, response: bytes) -> None:
        self._unread = response

    async def read(self, max_bytes: int, timeout: float | None = None) -> bytes:
        chunk, self._unread = self._unread[:max_bytes], self._unread[max_bytes:]
        return chunk

    async def write(self, buffer: bytes, timeout: float | None = None) -> None:
        return None

    async def aclose(self) -> None:
        return None

    async def start_tls(
        self,
        ssl_context: ssl.SSLContext,
        server_hostname: str | None = None,
        timeout: float | None = None,
    ) -> httpcore.AsyncNetworkStream:
        return self

    def get_extra_info(self, info: str) -> Any:
        return None


class _RedirectBackend(httpcore.AsyncNetworkBackend):
    """Record connect targets: the first connection redirects to ``location``, then 200."""

    def __init__(self, location: str = "") -> None:
        self._location = location
        self.connect_calls: list[tuple[str, int]] = []

    async def connect_tcp(
        self,
        host: str,
        port: int,
        timeout: float | None = None,
        local_address: str | None = None,
        socket_options: Iterable[Any] | None = None,
    ) -> httpcore.AsyncNetworkStream:
        self.connect_calls.append((host, port))
        if len(self.connect_calls) == 1:
            head = f"HTTP/1.1 301 Moved Permanently\r\nLocation: {self._location}\r\n"
            body = b""
        else:
            head = "HTTP/1.1 200 OK\r\nContent-Type: text/html\r\n"
            body = b"<html>ok</html>"
        head += f"Content-Length: {len(body)}\r\nConnection: close\r\n\r\n"
        return _MemoryStream(head.encode("ascii") + body)

    async def connect_unix_socket(
        self,
        path: str,
        timeout: float | None = None,
        socket_options: Iterable[Any] | None = None,
    ) -> httpcore.AsyncNetworkStream:
        raise AssertionError("connect_unix_socket must never be called")

    async def sleep(self, seconds: float) -> None:
        await asyncio.sleep(0)


def _install_backend(monkeypatch: pytest.MonkeyPatch, location: str = "") -> _RedirectBackend:
    backend = _RedirectBackend(location)
    monkeypatch.setattr(httpcore, "AnyIOBackend", lambda: backend)
    return backend


class TestDNSCacheSharedAcrossPorts:
    """WISHENKA-280: a validated result of a hostname serves every port."""

    async def test_second_port_reuses_result(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """AC-1, AC-6: ports 80 then 443 give one lookup, one entry and independent lists."""
        dns = _mock_dns(monkeypatch)

        first = await _resolve(_SHOP_HOST, 80)
        assert first == [_SAFE_IP]
        first.append("1.2.3.4")
        second = await _resolve(_SHOP_HOST, 443)
        assert second == [_SAFE_IP]
        second.append("5.6.7.8")

        assert await _resolve(_SHOP_HOST, 80) == [_SAFE_IP]
        assert dns.await_count == 1
        assert len(ssrf._dns_cache) == 1

    async def test_one_entry_for_any_number_of_ports(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """AC-6: four ports of one hostname take one entry."""
        dns = _mock_dns(monkeypatch)

        for port in (80, 443, 8080, 8443):
            assert await _resolve(_SHOP_HOST, port) == [_SAFE_IP]

        assert dns.await_count == 1
        assert len(ssrf._dns_cache) == 1

    async def test_use_from_any_port_refreshes_lru_order(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """AC-6: a hit from another port keeps the oldest name in the 512-name cache."""
        dns = _mock_dns(monkeypatch)
        for idx in range(512):
            await _resolve(f"lru-{idx}.example.com", 80)
        assert dns.await_count == 512

        await _resolve("lru-0.example.com", 443)
        assert dns.await_count == 512
        await _resolve("lru-512.example.com", 80)
        assert dns.await_count == 513
        assert len(ssrf._dns_cache) == 512
        await _resolve("lru-0.example.com", 8080)
        assert dns.await_count == 513
        await _resolve("lru-1.example.com", 80)
        assert dns.await_count == 514

    async def test_non_default_ports_and_spellings_share_result(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """AC-3: case, trailing dots and brackets are one name on ports 8080 and 8443."""
        dns = _mock_dns(monkeypatch)

        assert await _resolve(_SHOP_HOST, 8080) == [_SAFE_IP]
        for spelling in ("SHOP.Example.COM", "shop.example.com..", "[shop.example.com]"):
            assert await _resolve(spelling, 8443) == [_SAFE_IP]

        assert dns.await_count == 1
        assert len(ssrf._dns_cache) == 1

    @pytest.mark.parametrize(
        ("url", "location", "ports", "names"),
        [
            (f"http://{_SHOP_HOST}/", f"https://{_SHOP_HOST}/", (80, 443), [_SHOP_HOST]),
            (
                "http://пример.рф/",
                "https://xn--e1afmkfd.xn--p1ai/",
                (80, 443),
                ["пример.рф", "xn--e1afmkfd.xn--p1ai"],
            ),
            (
                "http://xn--e1afmkfd.xn--p1ai/",
                "https://xn--e1afmkfd.xn--p1ai/",
                (80, 443),
                ["пример.рф", "xn--e1afmkfd.xn--p1ai"],
            ),
            (
                f"http://{_SHOP_HOST}:8080/",
                f"https://{_SHOP_HOST}:8443/",
                (8080, 8443),
                [_SHOP_HOST],
            ),
        ],
        ids=["ascii", "idn-unicode", "idn-punycode", "non-default-ports"],
    )
    async def test_redirect_path_resolves_once_per_spelling(
        self,
        monkeypatch: pytest.MonkeyPatch,
        url: str,
        location: str,
        ports: tuple[int, int],
        names: list[str],
    ) -> None:
        """AC-2, AC-3, AC-10: precheck, redirect check and connect reuse the lookup."""
        dns = _mock_dns(monkeypatch)
        backend = _install_backend(monkeypatch, location)

        html, _ = await asyncio.wait_for(UrlMetadataService()._fetch_html(url), _WAIT_SECONDS)

        assert html == "<html>ok</html>"
        assert backend.connect_calls == [(_SAFE_IP, port) for port in ports]
        assert [call.args[0] for call in dns.await_args_list] == names
        assert [call.args[1] for call in dns.await_args_list] == [ports[0]] * len(names)

    async def test_ttl_counts_from_result_not_from_use_on_other_port(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """AC-5: a hit from port 443 does not extend the entry stored for port 80."""
        dns = _mock_dns(monkeypatch)
        clock = {"now": 1000.0}

        with patch("time.monotonic", side_effect=lambda: clock["now"]):
            await resolve_and_validate_host(_SHOP_HOST, 80)
            clock["now"] += 30.0
            await resolve_and_validate_host(_SHOP_HOST, 443)
            assert dns.await_count == 1
            clock["now"] += 31.0
            await resolve_and_validate_host(_SHOP_HOST, 443)
            await resolve_and_validate_host(_SHOP_HOST, 80)
            assert dns.await_count == 2

    async def test_cached_result_is_revalidated_for_stricter_caller_on_other_port(
        self, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
    ) -> None:
        """AC-7: the block comes from the cache, without a lookup, and keeps the entry."""
        caplog.set_level(logging.DEBUG, logger="wishenka.items")
        dns = _mock_dns(monkeypatch)
        await _resolve(_SHOP_HOST, 80)

        with pytest.raises(SSRFBlockedError):
            await _resolve(_SHOP_HOST, 443, forbidden_networks=_STRICT_NETWORKS)

        blocked = _records(caplog, "ssrf_blocked")
        assert [r.__dict__.get("cache_revalidation") for r in blocked] == [True]
        assert dns.await_count == 1
        assert len(ssrf._dns_cache) == 1
        assert await _resolve(_SHOP_HOST, 443) == [_SAFE_IP]
        assert dns.await_count == 1


class TestSharedCheckAcrossPorts:
    """WISHENKA-280: callers on ports 80 and 443 share one running check."""

    async def _start(
        self, shared_check: _SharedCheck
    ) -> tuple[asyncio.Task[list[str]], asyncio.Task[list[str]]]:
        """Start the initiator on port 80 and a follower on port 443 before DNS answers."""
        shared_check.snapshot()
        leader = shared_check.spawn(port=80)
        await _wait_until(lambda: shared_check.dns.calls == 1)
        follower = await shared_check.join(port=443)
        assert shared_check.dns.calls == 1, "port 443 must join the check started for port 80"
        return leader, follower

    async def test_concurrent_ports_share_one_lookup(self, shared_check: _SharedCheck) -> None:
        """AC-4: one lookup, one entry and a separate list for each caller."""
        leader, follower = await self._start(shared_check)

        shared_check.dns.answer()
        await _finish(leader, follower)

        assert leader.result() == follower.result() == [_SAFE_IP]
        assert leader.result() is not follower.result()
        assert shared_check.dns.calls == 1
        assert len(ssrf._dns_cache) == 1
        shared_check.assert_nothing_left()

    @pytest.mark.parametrize(
        ("answer", "outcome"),
        [
            ("127.0.0.1", "SSRFBlockedError"),
            (socket.gaierror("temporary failure in name resolution"), "ok: []"),
            (RuntimeError("resolver exploded"), "RuntimeError: resolver exploded"),
        ],
        ids=["ssrf-block", "dns-error", "unexpected-error"],
    )
    async def test_both_ports_get_failure_of_shared_check(
        self, shared_check: _SharedCheck, answer: str | BaseException, outcome: str
    ) -> None:
        """AC-12, AC-13: one outcome for both, nothing cached, another port resolves again."""
        leader, follower = await self._start(shared_check)

        shared_check.dns.answer(answer)
        await _finish(leader, follower)

        assert _state(leader).startswith(outcome)
        assert _state(follower) == _state(leader)
        assert shared_check.dns.calls == 1
        assert len(ssrf._dns_cache) == 0
        shared_check.assert_nothing_left()
        shared_check.dns.answer()
        assert await _resolve(_SHARED_HOST, 8443) == [_SAFE_IP]
        assert shared_check.dns.calls == 2

    @pytest.mark.parametrize("cancel_leader", [True, False], ids=["initiator", "follower"])
    async def test_cancelling_one_port_does_not_affect_the_other(
        self, shared_check: _SharedCheck, cancel_leader: bool
    ) -> None:
        """AC-14, AC-15: the remaining caller gets the result of the only lookup."""
        leader, follower = await self._start(shared_check)
        cancelled, survivor = (leader, follower) if cancel_leader else (follower, leader)
        await shared_check.cancel([cancelled], [survivor])

        shared_check.dns.answer()
        await _finish(survivor)

        assert _state(survivor) == f"ok: {[_SAFE_IP]}"
        assert shared_check.dns.calls == 1
        assert len(ssrf._dns_cache) == 1
        assert await _resolve(_SHARED_HOST, 8443) == [_SAFE_IP]
        assert shared_check.dns.calls == 1
        shared_check.assert_nothing_left()

    async def test_cancelling_both_ports_stops_check(self, shared_check: _SharedCheck) -> None:
        """AC-16: nothing is cached and a new call never joins the stopping check."""
        leader, follower = await self._start(shared_check)
        leader.cancel()
        follower.cancel()
        # Spawned before the cancelled calls or the old check had a chance to finish.
        new = shared_check.spawn(port=8443)
        await _wait_until(lambda: shared_check.dns.calls == 2 or new.done())
        await _finish(leader, follower)

        assert [_state(leader), _state(follower)] == ["cancelled"] * 2
        assert shared_check.dns.stopped == 1
        assert _state(new) == "pending"
        assert len(ssrf._dns_cache) == 0

        shared_check.dns.answer()
        await _finish(new)
        assert _state(new) == f"ok: {[_SAFE_IP]}"
        assert shared_check.dns.calls == 2
        shared_check.assert_nothing_left()

    @pytest.mark.parametrize("follower_port", [80, 443], ids=["same-port", "other-port"])
    async def test_different_forbidden_sets_never_share_check(
        self, shared_check: _SharedCheck, follower_port: int
    ) -> None:
        """Guard, AC-8: two forbidden sets give two lookups."""
        shared_check.snapshot()
        leader = shared_check.spawn(port=80)
        await _wait_until(lambda: shared_check.dns.calls == 1)
        coalesced = shared_check._coalesced()
        other = shared_check.spawn(
            port=follower_port,
            forbidden_networks=(ipaddress.ip_network("8.8.8.0/24"),),
        )
        await _wait_until(
            lambda: (
                shared_check._coalesced() > coalesced or shared_check.dns.calls == 2 or other.done()
            )
        )

        shared_check.dns.answer()
        await _finish(leader, other)

        assert shared_check.dns.calls == 2
        assert leader.result() == other.result() == [_SAFE_IP]
        shared_check.assert_nothing_left()


class TestLogPortsAcrossPorts:
    """AC-18: a port in a record is the port of the call that produced the record."""

    async def test_shared_check_logs_initiator_and_follower_ports(
        self, shared_check: _SharedCheck, caplog: pytest.LogCaptureFixture
    ) -> None:
        shared_check.snapshot()
        leader = shared_check.spawn(port=80)
        await _wait_until(lambda: shared_check.dns.calls == 1)
        follower = await shared_check.join(port=443)
        shared_check.dns.answer()
        await _finish(leader, follower)

        assert _ports(caplog, "dns_single_flight_coalesced") == [443]
        assert _ports(caplog, "dns_cache_miss") == [80]
        assert _ports(caplog, "dns_resolution_start") == [80]

    async def test_cache_hit_logs_current_port(
        self, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
    ) -> None:
        caplog.set_level(logging.DEBUG, logger="wishenka.items")
        _mock_dns(monkeypatch)

        await _resolve(_SHOP_HOST, 80)
        await _resolve(_SHOP_HOST, 443)

        assert _ports(caplog, "dns_cache_hit") == [443]
        assert _ports(caplog, "dns_cache_miss") == [80]
        assert _ports(caplog, "dns_resolution_start") == [80]

    async def test_expiry_record_has_no_port(
        self, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
    ) -> None:
        caplog.set_level(logging.DEBUG, logger="wishenka.items")
        _mock_dns(monkeypatch)
        clock = {"now": 1000.0}

        with patch("time.monotonic", side_effect=lambda: clock["now"]):
            await resolve_and_validate_host(_SHOP_HOST, 80)
            clock["now"] += 61.0
            await resolve_and_validate_host(_SHOP_HOST, 443)

        expired = _records(caplog, "dns_cache_expired")
        assert [r.getMessage() for r in expired] == [
            f"DNS cache entry expired for host '{_SHOP_HOST}'"
        ]
        assert expired[0].__dict__.get("host") == _SHOP_HOST
        assert not hasattr(expired[0], "port")

    async def test_eviction_record_has_no_port(
        self, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
    ) -> None:
        caplog.set_level(logging.DEBUG, logger="wishenka.items")
        _mock_dns(monkeypatch)
        monkeypatch.setattr(ssrf._dns_cache, "capacity", 1)

        await _resolve(_SHOP_HOST, 80)
        await _resolve("other.example.com", 443)

        evicted = _records(caplog, "dns_cache_evicted")
        assert [r.getMessage() for r in evicted] == [
            f"DNS cache LRU entry evicted for host '{_SHOP_HOST}'"
        ]
        assert evicted[0].__dict__.get("evicted_host") == _SHOP_HOST
        assert evicted[0].__dict__.get("capacity") == 1
        assert not hasattr(evicted[0], "evicted_port")
        assert not hasattr(evicted[0], "port")


class TestPortSharingGuards:
    """Guards that pass before WISHENKA-280 and must keep passing after it."""

    @pytest.mark.parametrize("entrance", ["validate_url", "fetch_html", "transport"])
    @pytest.mark.parametrize(
        ("url", "error_type"),
        [
            (f"https://user:pass@{_SHOP_HOST}/", SSRFBlockedError),
            (f"http://{_SHOP_HOST}/", InvalidUrlSchemeError),
        ],
        ids=["credentials", "scheme"],
    )
    async def test_url_checks_do_not_depend_on_cache(
        self,
        monkeypatch: pytest.MonkeyPatch,
        entrance: str,
        url: str,
        error_type: type[Exception],
    ) -> None:
        """AC-9: a remembered name does not let a forbidden URL through."""
        dns = _mock_dns(monkeypatch)
        backend = _install_backend(monkeypatch)
        await _resolve(_SHOP_HOST, 443)
        policy = ssrf.SSRFPolicy(allowed_schemes=frozenset({"https"}))
        transport = ssrf.SSRFSafeTransport(policy=policy)
        calls: dict[str, Callable[[], Any]] = {
            "validate_url": lambda: validate_url(url, policy=policy),
            "fetch_html": lambda: UrlMetadataService(policy=policy)._fetch_html(url),
            "transport": lambda: transport.handle_async_request(httpx.Request("GET", url)),
        }

        try:
            with pytest.raises(error_type) as caught:
                await asyncio.wait_for(calls[entrance](), _WAIT_SECONDS)
        finally:
            await transport.aclose()

        if error_type is SSRFBlockedError:
            assert getattr(caught.value, "reason", None) == "credentials"
        assert dns.await_count == 1
        assert backend.connect_calls == []

    async def test_redirect_target_with_credentials_is_not_connected(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """AC-9: the redirect target is rejected although its name is remembered."""
        dns = _mock_dns(monkeypatch)
        backend = _install_backend(monkeypatch, f"https://user:pass@{_SHOP_HOST}/")
        await _resolve(_SHOP_HOST, 80)

        with pytest.raises(SSRFBlockedError) as caught:
            await asyncio.wait_for(
                UrlMetadataService()._fetch_html(f"http://{_SHOP_HOST}/"), _WAIT_SECONDS
            )

        assert caught.value.reason == "credentials"
        assert backend.connect_calls == [(_SAFE_IP, 80)]
        assert dns.await_count == 1

    async def test_ip_literal_is_never_cached(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """AC-11: an IP literal is checked on every call, on every port."""
        dns = _mock_dns(monkeypatch)

        for port in (80, 443):
            assert await _resolve(_SAFE_IP, port) == [_SAFE_IP]
            with pytest.raises(SSRFBlockedError):
                await _resolve(_SAFE_IP, port, forbidden_networks=_STRICT_NETWORKS)

        assert dns.await_count == 0
        assert len(ssrf._dns_cache) == 0

    async def test_different_names_do_not_share_result(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """AC-3: a subdomain is another name."""
        dns = _mock_dns(
            monkeypatch,
            _make_addrinfo(_SAFE_IP, 80),
            _make_addrinfo("93.184.216.35", 443),
        )

        assert await _resolve("example.com", 80) == [_SAFE_IP]
        assert await _resolve("www.example.com", 443) == ["93.184.216.35"]
        assert dns.await_count == 2
        assert len(ssrf._dns_cache) == 2

    async def test_empty_answer_is_not_remembered(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """AC-12: after an empty answer another port resolves again."""
        dns = _mock_dns(monkeypatch, [], _make_addrinfo(_SAFE_IP, 443))

        assert await _resolve(_SHOP_HOST, 80) == []
        assert len(ssrf._dns_cache) == 0
        assert await _resolve(_SHOP_HOST, 443) == [_SAFE_IP]
        assert dns.await_count == 2

    async def test_pinned_cache_miss_keeps_connection_port(
        self, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
    ) -> None:
        """AC-19: ``ssrf_pinned_cache_miss`` carries the port of the connection."""
        caplog.set_level(logging.DEBUG, logger="wishenka.items")
        _mock_dns(monkeypatch)
        backend = ssrf.SSRFSafeNetworkBackend(_RedirectBackend())

        await asyncio.wait_for(backend.connect_tcp(_SHOP_HOST, 8443), _WAIT_SECONDS)

        assert _ports(caplog, "ssrf_pinned_cache_miss") == [8443]

    @pytest.mark.parametrize(
        ("host", "answer", "event"),
        [
            (_SHOP_HOST, _SAFE_IP, "dns_resolution_success"),
            (_SAFE_IP, _SAFE_IP, "dns_resolution_success"),
            (_SHOP_HOST, socket.gaierror("no such name"), "dns_resolution_failed"),
            (_SHOP_HOST, "127.0.0.1", "ssrf_blocked"),
            ("127.0.0.1", _SAFE_IP, "ssrf_blocked"),
        ],
        ids=["resolved", "safe-literal", "dns-error", "blocked-answer", "blocked-literal"],
    )
    async def test_resolution_events_have_no_port(
        self,
        monkeypatch: pytest.MonkeyPatch,
        caplog: pytest.LogCaptureFixture,
        host: str,
        answer: str | OSError,
        event: str,
    ) -> None:
        """AC-19: resolution events never get a port field."""
        caplog.set_level(logging.DEBUG, logger="wishenka.items")
        _mock_dns(
            monkeypatch,
            answer if isinstance(answer, OSError) else _make_addrinfo(answer, 443),
        )

        if event == "ssrf_blocked":
            with pytest.raises(SSRFBlockedError):
                await _resolve(host, 443)
        else:
            await _resolve(host, 443)

        records = _records(caplog, event)
        assert len(records) == 1
        assert not hasattr(records[0], "port")

    @pytest.mark.parametrize(
        "url",
        [f"https://user:pass@{_SHOP_HOST}:8443/", f"ftp://{_SHOP_HOST}:8443/"],
        ids=["credentials", "scheme"],
    )
    async def test_url_block_events_have_no_port(
        self, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture, url: str
    ) -> None:
        """AC-19: ``ssrf_blocked`` for credentials or scheme has no port field."""
        caplog.set_level(logging.DEBUG, logger="wishenka.items")
        dns = _mock_dns(monkeypatch)

        with pytest.raises((SSRFBlockedError, InvalidUrlSchemeError)):
            await asyncio.wait_for(validate_url(url), _WAIT_SECONDS)

        blocked = _records(caplog, "ssrf_blocked")
        assert len(blocked) == 1
        assert not hasattr(blocked[0], "port")
        assert dns.await_count == 0


class TestCacheBlockLogAcrossPorts:
    """AC-19: the block of a result cached for another port has no port field."""

    async def test_cache_block_event_has_no_port(
        self, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
    ) -> None:
        caplog.set_level(logging.DEBUG, logger="wishenka.items")
        _mock_dns(monkeypatch)
        await _resolve(_SHOP_HOST, 80)

        with pytest.raises(SSRFBlockedError):
            await _resolve(_SHOP_HOST, 443, forbidden_networks=_STRICT_NETWORKS)

        blocked = _records(caplog, "ssrf_blocked")
        assert len(blocked) == 1
        assert blocked[0].__dict__.get("cache_revalidation") is True
        assert not hasattr(blocked[0], "port")
