"""Staggered, bounded TCP connect attempts sharing one connect budget (RFC 8305 style).

The scheduler only decides when attempts start and stop. It connects through the injected
``dial`` function and works strictly on the addresses it is given: no name resolution, no
host name, no security decisions. Requires asyncio.
"""

import asyncio
import logging
from collections.abc import Callable, Coroutine, Sequence
from dataclasses import dataclass
from typing import Any

import httpcore

logger = logging.getLogger("wishenka.items")

CONNECT_ATTEMPT_DELAY_SECONDS = 0.25
MAX_PARALLEL_CONNECT_ATTEMPTS = 4

_TIMER_TOLERANCE_SECONDS = 0.001
_BUDGET_EXHAUSTED_ERROR = "connect budget exhausted"
_EXPECTED_FAILURES = (httpcore.ConnectError, httpcore.ConnectTimeout, OSError)

_Attempt = asyncio.Task[httpcore.AsyncNetworkStream]


@dataclass(frozen=True, slots=True)
class DialOutcome:
    """Result of one connection to a host across all of its addresses."""

    stream: httpcore.AsyncNetworkStream | None
    attempted_count: int
    budget_exhausted: bool
    last_error: Exception | None  # last expected failure
    fatal_error: BaseException | None  # unexpected exception of an attempt


async def race_connect(
    addresses: Sequence[str],
    dial: Callable[[str], Coroutine[Any, Any, httpcore.AsyncNetworkStream]],
    *,
    budget: float | None,
    on_failure: Callable[[str, str], None],
) -> DialOutcome:
    """Connect to the first of ``addresses`` that answers, within one shared ``budget``.

    Args:
        addresses: Non-empty, duplicate-free addresses in the order of first attempts.
        dial: Opens a connection to one address.
        budget: Seconds for the whole connection, or None for no limit.
        on_failure: Called with (address, error text) for every attempt that fails or is
            cut off by the budget.

    Returns:
        The outcome. Unexpected attempt exceptions are returned in ``fatal_error``, not raised.
        Every stream other than the returned one is closed before returning.

    Raises:
        asyncio.CancelledError: The caller was cancelled; no stream is left open.
    """
    attempts: list[_Attempt] = []  # every attempt, in start order
    unhandled: dict[_Attempt, str] = {}  # attempt -> address, in start order
    outcome: DialOutcome | None = None
    cancellation: asyncio.CancelledError | None = None
    try:
        outcome = await _schedule(addresses, dial, budget, on_failure, attempts, unhandled)
    except asyncio.CancelledError as exc:
        cancellation = exc
    finally:
        # Before any cancel() or await: record failures that happened but were not handled.
        for attempt, address in unhandled.items():
            if attempt.done():
                error = _attempt_error(attempt, address)
                if error is not None:
                    on_failure(address, str(error))
        for attempt in attempts:
            attempt.cancel()
        winner = outcome.stream if outcome is not None else None
        interrupted = await _run_to_completion(_discard(attempts, keep=winner))
        cancellation = cancellation or interrupted
        if cancellation is not None:
            if winner is not None:
                await _run_to_completion(_close(winner))
            # The first received instance: cancel scopes recognise their own cancellation.
            raise cancellation

    assert outcome is not None
    return outcome


async def _schedule(
    addresses: Sequence[str],
    dial: Callable[[str], Coroutine[Any, Any, httpcore.AsyncNetworkStream]],
    budget: float | None,
    on_failure: Callable[[str, str], None],
    attempts: list[_Attempt],
    unhandled: dict[_Attempt, str],
) -> DialOutcome:
    """Start and watch attempts until one wins, all fail or the budget runs out."""
    loop = asyncio.get_running_loop()
    deadline = None if budget is None else loop.time() + budget
    last_start = 0.0
    failed_since_start = False
    last_error: Exception | None = None

    def start_next() -> None:
        nonlocal last_start, failed_since_start
        address = addresses[len(attempts)]
        attempt = asyncio.create_task(dial(address))
        attempts.append(attempt)
        unhandled[attempt] = address
        last_start = loop.time()
        failed_since_start = False

    def can_start() -> bool:
        return len(attempts) < len(addresses) and len(unhandled) < MAX_PARALLEL_CONNECT_ATTEMPTS

    def result(
        stream: httpcore.AsyncNetworkStream | None = None,
        *,
        budget_exhausted: bool = False,
        fatal_error: BaseException | None = None,
    ) -> DialOutcome:
        return DialOutcome(stream, len(attempts), budget_exhausted, last_error, fatal_error)

    start_next()
    while True:
        timers = [] if deadline is None else [deadline]
        # Without a free slot or an untried address this timer would stay in the past.
        if can_start():
            timers.append(last_start + CONNECT_ATTEMPT_DELAY_SECONDS)
        wait = max(0.0, min(timers) - loop.time()) if timers else None
        await asyncio.wait(unhandled, timeout=wait, return_when=asyncio.FIRST_COMPLETED)

        winner: httpcore.AsyncNetworkStream | None = None
        fatal_error: BaseException | None = None
        for attempt in [a for a in unhandled if a.done()]:
            address = unhandled.pop(attempt)
            error = _attempt_error(attempt, address)
            if error is None:
                if winner is None:
                    winner = attempt.result()
                continue
            on_failure(address, str(error))
            if isinstance(error, _EXPECTED_FAILURES):
                last_error = error
                failed_since_start = True
            else:
                fatal_error = fatal_error or error

        if fatal_error is not None:
            return result(fatal_error=fatal_error)
        if winner is not None:
            return result(winner)
        now = loop.time() + _TIMER_TOLERANCE_SECONDS
        if deadline is not None and now >= deadline:
            for address in unhandled.values():
                on_failure(address, _BUDGET_EXHAUSTED_ERROR)
            unhandled.clear()
            return result(budget_exhausted=True)
        if can_start() and (
            failed_since_start or now >= last_start + CONNECT_ATTEMPT_DELAY_SECONDS or not unhandled
        ):
            start_next()
        if not unhandled:
            return result()


def _attempt_error(attempt: _Attempt, address: str) -> BaseException | None:
    """Error of a finished attempt, or None if it produced a stream.

    Call only before the scheduler cancels the attempt: a cancelled one has then cancelled
    itself, which is an unexpected error and not a cancellation of the caller.
    """
    if attempt.cancelled():
        return RuntimeError(f"Connect attempt to {address} cancelled itself")
    return attempt.exception()


async def _discard(attempts: list[_Attempt], *, keep: httpcore.AsyncNetworkStream | None) -> None:
    """Wait for cancelled attempts and close every stream except ``keep``."""
    if not attempts:
        return
    await asyncio.wait(attempts)
    for attempt in attempts:
        # exception() also marks the error as retrieved.
        if attempt.cancelled() or attempt.exception() is not None:
            continue
        stream = attempt.result()
        if stream is not keep:
            await _close(stream)


async def _close(stream: httpcore.AsyncNetworkStream) -> None:
    """Close a surplus stream; a close error never changes the connection result."""
    try:
        await stream.aclose()
    except Exception as exc:
        logger.debug(
            "Failed to close surplus connection: %s",
            exc,
            extra={"event": "ssrf_surplus_connection_close_failed", "error": str(exc)},
        )


async def _run_to_completion(cleanup: Coroutine[Any, Any, None]) -> asyncio.CancelledError | None:
    """Run ``cleanup`` to the end even if the caller is cancelled meanwhile.

    Returns:
        The first cancellation received while waiting, for the caller to re-raise.
    """
    task = asyncio.create_task(cleanup)
    cancellation: asyncio.CancelledError | None = None
    while not task.done():
        try:
            await asyncio.wait([task])
        except asyncio.CancelledError as exc:
            cancellation = cancellation or exc
    task.result()
    return cancellation
