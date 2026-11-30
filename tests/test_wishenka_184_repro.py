"""Failing repro tests for WISHENKA-184 (Step 3, red before Step 4)."""

from __future__ import annotations

import ast
import inspect
from datetime import UTC, datetime
from pathlib import Path

import pytest

from tests.receipt_support import (
    GIFTER,
    GIFTER_ID,
    OWNER,
    OWNER_ID,
    STRANGER_ID,
    open_store,
    sql_exec,
    table_rows,
)
from wishenka.notices import reminders
from wishenka.notices.scheduler import utc_event_date
from wishenka.wishlists import exceptions as wishlist_exceptions
from wishenka.wishlists.exceptions import (
    PermissionDeniedError,
    WishlistArchivedError,
    WishlistNotFoundError,
)
from wishenka.wishlists.models import WishlistRole
from wishenka.wishlists.service import WishlistService

pytestmark = pytest.mark.timeout(15)


def _seed_user(db: Path, user_id: int, username: str) -> None:
    now = "2030-01-01T00:00:00+00:00"
    sql_exec(
        db,
        f"INSERT OR IGNORE INTO users (telegram_id, username, first_name, created_at, updated_at) "
        f"VALUES ({user_id}, '{username}', '{username}', '{now}', '{now}')",
    )
    sql_exec(
        db,
        f"INSERT OR REPLACE INTO bot_destinations (user_id, chat_id, active) "
        f"VALUES ({user_id}, {user_id}, 1)",
    )


async def test_resolve_live_reminder_content_is_shared_and_consistent(tmp_path: Path) -> None:
    """_resolve_live_reminder_content exists, is used by claim/refresh, and handles all kinds."""
    resolve_fn = reminders._resolve_live_reminder_content
    assert callable(resolve_fn)
    assert "_resolve_live_reminder_content" in inspect.getsource(reminders.claim_reminder)
    assert "_resolve_live_reminder_content" in inspect.getsource(reminders.refresh_reminder)

    db = tmp_path / "reminders_184.db"
    async with open_store(db) as store:
        _seed_user(db, OWNER_ID, "alice")
        _seed_user(db, GIFTER_ID, "greta")
        _seed_user(db, STRANGER_ID, "sven")

        event_dt = datetime(2030, 6, 15, 0, 0, tzinfo=UTC)
        event_iso = utc_event_date(event_dt.isoformat()).isoformat()

        service = WishlistService(store)
        wl = await service.create_wishlist(
            owner=OWNER,
            title="Birthday Wishes",
            event_title="Birthday",
            event_date=event_dt,
        )
        await service.add_member(wl.id, OWNER, GIFTER_ID, WishlistRole.MEMBER)
        item = await service.add_wish_item(wl.id, OWNER, title="Espresso Machine")

        sql_exec(
            db,
            f"INSERT INTO wl_reservations (id, wish_item_id, user_id, quantity, status, "
            f"created_at, updated_at) "
            f"VALUES (801, {item.id}, {GIFTER_ID}, 1, 'active', "
            f"'2030-01-01T00:00:00+00:00', '2030-01-01T00:00:00+00:00')",
        )
        sql_exec(
            db,
            f"INSERT INTO birthday_entries "
            f"(id, owner_id, label, day, month, revision, deleted) "
            f"VALUES (701, {OWNER_ID}, 'Alice Birthday', 15, 6, 1, 0)",
        )

        async with store.engine.connect() as conn:
            assert await resolve_fn(
                conn,
                {
                    "kind": "birthday",
                    "birthday_id": 701,
                    "revision": 1,
                    "user_id": OWNER_ID,
                    "list_id": None,
                    "item_id": None,
                    "event_date": event_iso,
                },
            ) == ("Alice Birthday", None)

            assert await resolve_fn(
                conn,
                {
                    "kind": "list",
                    "birthday_id": None,
                    "revision": None,
                    "user_id": GIFTER_ID,
                    "list_id": wl.id,
                    "item_id": None,
                    "event_date": event_iso,
                },
            ) == ("Birthday Wishes", None)

            assert (
                await resolve_fn(
                    conn,
                    {
                        "kind": "list",
                        "birthday_id": None,
                        "revision": None,
                        "user_id": GIFTER_ID,
                        "list_id": wl.id,
                        "item_id": None,
                        "event_date": "2030-06-16",
                    },
                )
                is None
            )

            assert await resolve_fn(
                conn,
                {
                    "kind": "reservation_changed",
                    "birthday_id": None,
                    "revision": None,
                    "user_id": GIFTER_ID,
                    "list_id": wl.id,
                    "item_id": item.id,
                    "event_date": event_iso,
                },
            ) == ("Birthday Wishes", "Espresso Machine")

            assert (
                await resolve_fn(
                    conn,
                    {
                        "kind": "reservation_changed",
                        "birthday_id": None,
                        "revision": None,
                        "user_id": STRANGER_ID,
                        "list_id": wl.id,
                        "item_id": item.id,
                        "event_date": event_iso,
                    },
                )
                is None
            )


async def test_wishlist_service_update_wishlist_and_name_contract(tmp_path: Path) -> None:
    """WishlistService.update_wishlist updates metadata, emits events, and enforces guards."""
    name_contract_error = wishlist_exceptions.WishlistNameContractError
    db = tmp_path / "update_wl_184.db"
    async with open_store(db) as store:
        _seed_user(db, OWNER_ID, "alice")
        _seed_user(db, GIFTER_ID, "greta")
        service = WishlistService(store)
        wl = await service.create_wishlist(owner=OWNER, title="Initial Title")
        await service.add_member(wl.id, OWNER, GIFTER_ID, WishlistRole.MEMBER)

        new_date = datetime(2031, 1, 10, 0, 0, tzinfo=UTC)
        updated = await service.update_wishlist(
            wl.id,
            OWNER,
            title="Updated Title",
            description="Updated description",
            event_title="Party",
            event_date=new_date,
        )
        assert updated.title == "Updated Title"
        assert updated.description == "Updated description"
        assert updated.event_title == "Party"

        reloaded = await service.get_wishlist_by_id(wl.id)
        assert reloaded.title == "Updated Title"
        assert any(row["kind"] == "list_updated" for row in table_rows(db, "reminder_outbox"))

        with pytest.raises(PermissionDeniedError):
            await service.update_wishlist(wl.id, GIFTER, title="Hacked")

        # Stored invalid title triggers WishlistNameContractError when title is omitted
        sql_exec(db, f"UPDATE wl_lists SET title = '   ' WHERE id = {wl.id}")
        with pytest.raises(name_contract_error):
            await service.update_wishlist(
                wl.id,
                OWNER,
                description="Partial update without title",
            )

        sql_exec(db, f"UPDATE wl_lists SET title = 'Valid Again' WHERE id = {wl.id}")
        await service.archive_wishlist(wl.id, OWNER)
        with pytest.raises(WishlistArchivedError):
            await service.update_wishlist(
                wl.id,
                OWNER,
                title="Archived Edit",
            )


async def test_wishlist_service_set_member_role_and_guards(tmp_path: Path) -> None:
    """WishlistService.set_member_role updates role, emits event, and enforces guards."""
    db = tmp_path / "set_role_184.db"
    async with open_store(db) as store:
        _seed_user(db, OWNER_ID, "alice")
        _seed_user(db, GIFTER_ID, "greta")
        _seed_user(db, STRANGER_ID, "sven")
        service = WishlistService(store)
        wl = await service.create_wishlist(owner=OWNER, title="Role List")
        await service.add_member(wl.id, OWNER, GIFTER_ID, WishlistRole.MEMBER)

        updated_member = await service.set_member_role(
            wl.id,
            OWNER,
            GIFTER_ID,
            WishlistRole.ADMIN,
        )
        assert updated_member.role == WishlistRole.ADMIN
        assert any(row["kind"] == "membership_changed" for row in table_rows(db, "reminder_outbox"))

        with pytest.raises(PermissionDeniedError):
            await service.set_member_role(
                wl.id,
                GIFTER,
                GIFTER_ID,
                WishlistRole.MEMBER,
            )

        with pytest.raises(PermissionDeniedError):
            await service.set_member_role(
                wl.id,
                OWNER,
                OWNER_ID,
                WishlistRole.ADMIN,
            )

        with pytest.raises(WishlistNotFoundError):
            await service.set_member_role(
                wl.id,
                OWNER,
                STRANGER_ID,
                WishlistRole.ADMIN,
            )

        await service.archive_wishlist(wl.id, OWNER)
        with pytest.raises(WishlistArchivedError):
            await service.set_member_role(
                wl.id,
                OWNER,
                GIFTER_ID,
                WishlistRole.MEMBER,
            )


def test_web_wishlists_routes_delegate_mutations_to_service() -> None:
    """update_wishlist and set_role routes delegate to WishlistService without repo/event calls."""
    routes_path = (
        Path(__file__).resolve().parents[1] / "wishenka" / "web" / "routes" / "wishlists.py"
    )
    tree = ast.parse(routes_path.read_text(encoding="utf-8"))
    funcs = {
        node.name: node
        for node in ast.walk(tree)
        if isinstance(node, ast.AsyncFunctionDef) and node.name in {"update_wishlist", "set_role"}
    }
    assert set(funcs) == {"update_wishlist", "set_role"}

    for route_name, expected_method in (
        ("update_wishlist", "update_wishlist"),
        ("set_role", "set_member_role"),
    ):
        fn_node = funcs[route_name]
        attr_calls = {
            node.attr
            for node in ast.walk(fn_node)
            if isinstance(node, ast.Attribute)
            and isinstance(node.value, ast.Name)
            and node.value.id == "service"
        }
        assert expected_method in attr_calls, f"{route_name} must call service.{expected_method}"
        assert "repo" not in attr_calls, f"{route_name} must not access service.repo directly"
        assert "record_shared_event" not in attr_calls, (
            f"{route_name} must not call service.record_shared_event directly"
        )
