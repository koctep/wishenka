"""Send-time re-authorization tests for item_quantity_overbooked notices (WISHENKA-260).

Verifies that queued ``item_quantity_overbooked`` notices are re-authorized against
live database state before delivery and suppressed with ``status='skipped'`` and
privacy-safe ``service_notice_skipped`` (``reason='unauthorized'``) logs when:
1. The giver's reservation was cancelled before delivery.
2. The wish item's required quantity was raised so it is no longer overbooked.
3. The giver became the designated recipient on a collaborative wishlist.
4. The wishlist was deleted before delivery.
Plus a positive control confirming delivery occurs once when still authorized.
"""

from __future__ import annotations

import logging
import sqlite3
import time
from pathlib import Path

import pytest

from tests.notice_support import FakeNoticeSender
from tests.receipt_support import (
    GIFTER,
    GIFTER_ID,
    OWNER,
    OWNER_ID,
    open_store,
    seed_users,
    sql_exec,
)
from tests.test_notice_delivery_repro import _verify_start
from tests.test_receipt_notices import _Env
from wishenka.wishlists.models import WishlistRole
from wishenka.wishlists.service import WishlistService
from wishenka.wishlists.store import WishlistStore

pytestmark = pytest.mark.timeout(30)

_NOTICE_LOGGER = "wishenka.wishlists.notices"
_FORBIDDEN_LOG_KEYS = {
    "receipt_id",
    "item_id",
    "wishlist_id",
    "event_type",
    "giver_user_id",
    "user_id",
    "chat_id",
}
_SECRET_LIST_TITLE = "Secret Birthday List"
_SECRET_ITEM_TITLE = "Secret Espresso Machine"
_STANDARD_LOG_ATTRS = frozenset(logging.LogRecord("", 0, "", 0, "", (), None).__dict__.keys()) | {
    "message",
    "asctime",
    "taskName",
}


def _notice_events(caplog: pytest.LogCaptureFixture, event_name: str) -> list[logging.LogRecord]:
    return [
        r
        for r in caplog.records
        if r.name == _NOTICE_LOGGER and getattr(r, "event", "") == event_name
    ]


def _assert_no_private_leak(
    records: list[logging.LogRecord],
    forbidden_strings: tuple[str, ...],
    forbidden_ids: tuple[int, ...],
) -> None:
    for record in records:
        assert not (_FORBIDDEN_LOG_KEYS & set(record.__dict__.keys()))
        extras = {
            k: v
            for k, v in record.__dict__.items()
            if k not in _STANDARD_LOG_ATTRS and isinstance(v, (str, int))
        }
        rendered = f"{record.getMessage()} {extras}"
        for text_val in forbidden_strings:
            assert text_val not in rendered
        for uid in forbidden_ids:
            assert str(uid) not in rendered


def _outbox_statuses(db: Path, kind: str) -> list[str]:
    with sqlite3.connect(db) as conn:
        rows = conn.execute(
            "SELECT status FROM reminder_outbox WHERE kind = ? ORDER BY id",
            (kind,),
        ).fetchall()
    return [str(row[0]) for row in rows]


async def _seed_overbooked_notice(
    store: WishlistStore,
    db: Path,
    monkeypatch: pytest.MonkeyPatch,
    *,
    collaborative: bool = False,
) -> tuple[int, int, int]:
    """Create a wishlist, item, reservation, and reduce quantity to queue overbooked notice."""
    seed_users(db, OWNER_ID, GIFTER_ID)
    await _verify_start(monkeypatch, db, GIFTER_ID)

    async def setup(svc: WishlistService) -> tuple[int, int, int]:
        wl = await svc.create_wishlist(owner=OWNER, title=_SECRET_LIST_TITLE)
        if collaborative:
            wl.is_collaborative = True
            await svc.add_member(wl.id, OWNER, GIFTER_ID, role=WishlistRole.MEMBER)
        item = await svc.add_wish_item(wl.id, OWNER, title=_SECRET_ITEM_TITLE, quantity=4)
        res = await svc.create_reservation(item.id, GIFTER, quantity=3)
        return wl.id, item.id, res.id

    wl_id, item_id, res_id = await setup(WishlistService(store))

    await store.execute_wish(
        lambda svc: svc.update_wish_item(item_id=item_id, actor=OWNER, quantity=2),
        item_id=item_id,
        operation_name="reduce_to_overbooked",
    )
    sql_exec(db, "DELETE FROM reminder_outbox WHERE kind != 'item_quantity_overbooked'")
    assert _outbox_statuses(db, "item_quantity_overbooked") == ["pending"]
    return wl_id, item_id, res_id


async def _assert_suppressed_unauthorized(
    store: WishlistStore,
    db: Path,
    caplog: pytest.LogCaptureFixture,
) -> None:
    caplog.clear()
    caplog.set_level(logging.DEBUG, logger=_NOTICE_LOGGER)
    sender = FakeNoticeSender()
    worker = _Env(store, db).worker(sender)
    await worker.run_once(int(time.time()) + 10)

    assert sender.calls == []
    assert _outbox_statuses(db, "item_quantity_overbooked") == ["skipped"]
    skip_logs = _notice_events(caplog, "service_notice_skipped")
    assert len(skip_logs) == 1
    assert skip_logs[0].__dict__["kind"] == "item_quantity_overbooked"
    assert skip_logs[0].__dict__["reason"] == "unauthorized"
    _assert_no_private_leak(
        skip_logs,
        (_SECRET_LIST_TITLE, _SECRET_ITEM_TITLE),
        (OWNER_ID, GIFTER_ID),
    )


async def test_overbooked_suppressed_when_promise_cancelled(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    """Cancelling the giver's reservation before delivery skips the overbooked notice."""
    db = tmp_path / "reauth_cancelled.db"
    async with open_store(db) as store:
        _, item_id, res_id = await _seed_overbooked_notice(store, db, monkeypatch)

        await store.execute_wish(
            lambda svc: svc.cancel_reservation(res_id, GIFTER),
            item_id=item_id,
            operation_name="cancel_before_delivery",
        )
        sql_exec(db, "DELETE FROM reminder_outbox WHERE kind != 'item_quantity_overbooked'")

        await _assert_suppressed_unauthorized(store, db, caplog)


async def test_overbooked_suppressed_when_quantity_raised(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    """Raising item quantity back to >= reserved+received skips the overbooked notice."""
    db = tmp_path / "reauth_qty_raised.db"
    async with open_store(db) as store:
        _, item_id, _ = await _seed_overbooked_notice(store, db, monkeypatch)

        await store.execute_wish(
            lambda svc: svc.update_wish_item(item_id=item_id, actor=OWNER, quantity=3),
            item_id=item_id,
            operation_name="raise_quantity_before_delivery",
        )
        sql_exec(db, "DELETE FROM reminder_outbox WHERE kind != 'item_quantity_overbooked'")

        await _assert_suppressed_unauthorized(store, db, caplog)


async def test_overbooked_suppressed_when_giver_becomes_recipient(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    """Assigning the giver as designated recipient before delivery skips the overbooked notice."""
    db = tmp_path / "reauth_recipient.db"
    async with open_store(db) as store:
        _, item_id, _ = await _seed_overbooked_notice(store, db, monkeypatch, collaborative=True)

        await store.execute_wish(
            lambda svc: svc.update_wish_item(
                item_id=item_id, actor=OWNER, recipient_user_id=GIFTER_ID
            ),
            item_id=item_id,
            operation_name="assign_giver_as_recipient",
        )
        sql_exec(db, "DELETE FROM reminder_outbox WHERE kind != 'item_quantity_overbooked'")

        await _assert_suppressed_unauthorized(store, db, caplog)


async def test_overbooked_suppressed_when_wishlist_deleted(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    """Deleting the wishlist before delivery skips the overbooked notice."""
    db = tmp_path / "reauth_deleted.db"
    async with open_store(db) as store:
        wl_id, _, _ = await _seed_overbooked_notice(store, db, monkeypatch)

        await WishlistService(store).delete_wishlist(wl_id, OWNER)
        sql_exec(db, "DELETE FROM reminder_outbox WHERE kind != 'item_quantity_overbooked'")

        await _assert_suppressed_unauthorized(store, db, caplog)


async def test_overbooked_delivered_once_when_still_authorized(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Positive control: when still overbooked and authorized, notice is delivered once."""
    db = tmp_path / "reauth_positive.db"
    async with open_store(db) as store:
        await _seed_overbooked_notice(store, db, monkeypatch)

        sender = FakeNoticeSender()
        worker = _Env(store, db).worker(sender)
        now = int(time.time()) + 10
        await worker.run_once(now)
        await worker.run_once(now + 1)

        assert len(sender.calls) == 1
        assert sender.calls[0][0] == GIFTER_ID
        assert _outbox_statuses(db, "item_quantity_overbooked") == ["sent"]
