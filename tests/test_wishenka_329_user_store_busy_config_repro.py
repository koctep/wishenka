"""Failing repro tests for WISHENKA-329 (Step 3, red before Step 4)."""

from __future__ import annotations

import sqlite3
import time
from pathlib import Path
from typing import Any

import pytest

from tests.receipt_support import OWNER_ID, app_env, bearer
from wishenka.auth.models import TelegramUser
from wishenka.users.store import UserStore, UserStoreBusyError

pytestmark = pytest.mark.timeout(30)


def _db_url(db_path: Path) -> str:
    return f"sqlite+aiosqlite:///{db_path}"


async def test_user_store_busy_timeout_ms_is_configurable_and_fast(tmp_path: Path) -> None:
    """UserStore must respect custom busy_timeout_ms rather than waiting 5000 ms."""
    db_path = tmp_path / "busy-config.sqlite"
    user_store = UserStore(_db_url(db_path), busy_timeout_ms=50)
    ext_conn: sqlite3.Connection | None = None

    try:
        await user_store.initialize()
        ext_conn = sqlite3.connect(db_path, isolation_level=None)
        ext_conn.execute("BEGIN IMMEDIATE")

        started = time.monotonic()
        with pytest.raises(UserStoreBusyError):
            await user_store.upsert_user(
                TelegramUser(id=101, first_name="Alice", language_code="en")
            )
        elapsed = time.monotonic() - started
        assert elapsed < 1.0, f"Expected fast busy timeout (<1.0s), took {elapsed:.2f}s"
    finally:
        if ext_conn is not None:
            ext_conn.rollback()
            ext_conn.close()
        await user_store.dispose()


@pytest.mark.parametrize("bad_timeout", [0, -10, True])
def test_user_store_rejects_invalid_busy_timeout_ms(
    tmp_path: Path,
    bad_timeout: Any,
) -> None:
    """UserStore must reject non-positive or boolean busy_timeout_ms with ValueError."""
    db_path = tmp_path / "invalid-timeout.sqlite"
    with pytest.raises(ValueError):
        UserStore(_db_url(db_path), busy_timeout_ms=bad_timeout)


def test_profile_preferences_returns_503_via_centralized_user_store_busy_handler(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Uncaught UserStoreBusyError in web routes must map to HTTP 503 via app handler."""

    async def raise_busy(*_args: Any, **_kwargs: Any) -> Any:
        raise UserStoreBusyError("User service is temporarily busy; please retry")

    monkeypatch.setattr(UserStore, "get_by_telegram_id", raise_busy)

    with app_env(tmp_path, "busy-handler.db") as (client, sessions, _app):
        headers = bearer(sessions, OWNER_ID, "Alice")
        resp = client.get("/api/profile/preferences", headers=headers)

    assert resp.status_code == 503
    assert resp.json() == {"detail": "User service is temporarily busy; please retry"}
