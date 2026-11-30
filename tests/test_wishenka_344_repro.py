"""Failing reproduction tests for WISHENKA-344.

1. ``RepoWishlistOps.add_favorite`` currently calls ``get_wishlist``, which
   loads ``wl_items`` and ``wl_reservations`` even though only wishlist metadata,
   membership, and share-access eligibility are needed.
2. ``WishlistStore._write`` currently deletes revoked ``wl_share_access`` rows
   one by one in a loop instead of batching by ``wishlist_id``.
"""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

import pytest
from sqlalchemy import event, text
from sqlalchemy.ext.asyncio import AsyncConnection

from wishenka.auth.models import AuthenticatedUser, TelegramUser
from wishenka.users.store import UserStore
from wishenka.wishlists.service import WishlistService
from wishenka.wishlists.store import WishlistStore, _delete_revoked_share_access

pytestmark = pytest.mark.timeout(30)

_OWNER_ID = 34401
_NEW_OWNER_ID = 34402
_SHARE_VISITOR_IDS = (34410, 34411, 34412, 34413, 34414)
_KEEP_VISITOR_ID = 34420


def _user(telegram_id: int, first_name: str) -> AuthenticatedUser:
    return AuthenticatedUser(
        telegram_id=telegram_id,
        first_name=first_name,
        auth_method="session_token",
    )


@contextmanager
def _capture_sql(store: WishlistStore) -> Iterator[list[str]]:
    """Record executed SQL statements on the wishlist store engine."""
    captured: list[str] = []

    def capture(
        _conn: object,
        _cursor: object,
        statement: str,
        _parameters: object,
        _context: object,
        _executemany: object,
    ) -> None:
        captured.append(statement)

    event.listen(store.engine.sync_engine, "before_cursor_execute", capture)
    try:
        yield captured
    finally:
        event.remove(store.engine.sync_engine, "before_cursor_execute", capture)


async def _open_stores(tmp_path: Path, name: str) -> tuple[WishlistStore, UserStore]:
    db_url = f"sqlite+aiosqlite:///{tmp_path / name}"
    store = WishlistStore(db_url)
    await store.initialize()
    return store, UserStore(db_url)


async def _seed_user(users: UserStore, telegram_id: int, first_name: str) -> AuthenticatedUser:
    await users.upsert_user(TelegramUser(id=telegram_id, first_name=first_name))
    return _user(telegram_id, first_name)


@pytest.mark.asyncio
async def test_add_favorite_does_not_load_items_or_reservations(tmp_path: Path) -> None:
    """add_favorite must not query wl_items or wl_reservations."""
    store, users = await _open_stores(tmp_path, "wishenka_344_fav_repro.db")
    try:
        owner = await _seed_user(users, _OWNER_ID, "Owner")
        visitor = await _seed_user(users, _SHARE_VISITOR_IDS[0], "Visitor")

        service = WishlistService(store)
        wl = await service.create_wishlist(owner=owner, title="Birthday List")
        item = await service.add_wish_item(wl.id, owner, title="Coffee Grinder")
        await service.create_reservation(item.id, visitor, quantity=1, wishlist_id=wl.id)
        await service.get_wishlist_by_public_token(wl.public_token, current_user=visitor)

        with _capture_sql(store) as statements:
            fav = await service.add_favorite(visitor, wl.id)

        assert fav.user_id == visitor.telegram_id
        assert fav.wishlist_id == wl.id
        assert await service.is_favorite(visitor, wl.id) is True

        heavy_queries = [
            stmt
            for stmt in statements
            if "wl_items" in stmt.lower() or "wl_reservations" in stmt.lower()
        ]
        assert heavy_queries == [], (
            f"add_favorite must not query wl_items or wl_reservations, saw: {heavy_queries}"
        )
    finally:
        await store.dispose()


@pytest.mark.asyncio
async def test_write_batches_wl_share_access_deletes(tmp_path: Path) -> None:
    """Revoking multiple wl_share_access grants must issue at most 1 DELETE per wishlist."""
    store, users = await _open_stores(tmp_path, "wishenka_344_share_delete_repro.db")
    try:
        owner = await _seed_user(users, _OWNER_ID, "Owner")
        new_owner = await _seed_user(users, _NEW_OWNER_ID, "NewOwner")
        visitors = [
            await _seed_user(users, uid, f"Visitor{idx}")
            for idx, uid in enumerate(_SHARE_VISITOR_IDS, start=1)
        ]
        keep_visitor = await _seed_user(users, _KEEP_VISITOR_ID, "KeepVisitor")

        service = WishlistService(store)
        wl1 = await service.create_wishlist(owner=owner, title="Primary List")
        wl2 = await service.create_wishlist(owner=owner, title="Secondary List")

        for visitor in visitors:
            await service.get_wishlist_by_public_token(wl1.public_token, current_user=visitor)
        await service.get_wishlist_by_public_token(wl2.public_token, current_user=keep_visitor)

        with _capture_sql(store) as statements:
            await store.execute(
                lambda svc: svc.transfer_ownership(wl1.id, owner, new_owner.telegram_id),
                wishlist_id=wl1.id,
            )

        delete_sa_stmts = [
            stmt
            for stmt in statements
            if "delete" in stmt.lower() and "wl_share_access" in stmt.lower()
        ]
        assert len(delete_sa_stmts) == 1, (
            f"Expected 1 batched DELETE FROM wl_share_access for 5 revoked grants, "
            f"got {len(delete_sa_stmts)}: {delete_sa_stmts}"
        )

        async def _remaining_grants(conn: AsyncConnection) -> set[tuple[int, int]]:
            rows = (
                await conn.execute(text("SELECT user_id, wishlist_id FROM wl_share_access"))
            ).all()
            return {(int(r.user_id), int(r.wishlist_id)) for r in rows}

        remaining = await store.execute_read(_remaining_grants)
        assert remaining == {(keep_visitor.telegram_id, wl2.id)}
    finally:
        await store.dispose()


@pytest.mark.asyncio
async def test_add_favorite_member_skips_items_reservations_and_share_access(
    tmp_path: Path,
) -> None:
    """An existing member can favorite without querying items, reservations, or share access."""
    store, users = await _open_stores(tmp_path, "wishenka_344_fav_member.db")
    try:
        owner = await _seed_user(users, _OWNER_ID, "Owner")
        member = await _seed_user(users, _SHARE_VISITOR_IDS[0], "Member")

        service = WishlistService(store)
        wl = await service.create_wishlist(owner=owner, title="Family List")
        await service.add_wish_item(wl.id, owner, title="Kettle")
        await service.add_member(wl.id, owner, member.telegram_id)

        with _capture_sql(store) as statements:
            fav = await service.add_favorite(member, wl.id)

        assert fav.user_id == member.telegram_id
        assert fav.wishlist_id == wl.id
        assert await service.is_favorite(member, wl.id) is True

        skipped_tables = ("wl_items", "wl_reservations", "wl_share_access")
        unexpected = [
            stmt for stmt in statements if any(table in stmt.lower() for table in skipped_tables)
        ]
        assert unexpected == [], f"Unexpected queries for member favorite: {unexpected}"
    finally:
        await store.dispose()


@pytest.mark.asyncio
async def test_delete_revoked_share_access_chunks_over_500_users(tmp_path: Path) -> None:
    """_delete_revoked_share_access chunks >500 user IDs to stay under SQLite's bind limit."""
    store, users = await _open_stores(tmp_path, "wishenka_344_share_chunk.db")
    try:
        owner = await _seed_user(users, _OWNER_ID, "Owner")
        keep_visitor = await _seed_user(users, _KEEP_VISITOR_ID, "KeepVisitor")
        service = WishlistService(store)
        wl1 = await service.create_wishlist(owner=owner, title="Large Shared List")
        wl2 = await service.create_wishlist(owner=owner, title="Other List")
        await service.get_wishlist_by_public_token(wl2.public_token, current_user=keep_visitor)

        bulk_uids = list(range(500_000, 500_505))
        async with store.engine.begin() as conn:
            await conn.execute(
                text(
                    "INSERT INTO users (telegram_id, first_name, created_at, updated_at) "
                    "VALUES (:uid, 'Bulk', '2026-01-01T00:00:00+00:00', "
                    "'2026-01-01T00:00:00+00:00')"
                ),
                [{"uid": uid} for uid in bulk_uids],
            )
            await conn.execute(
                text(
                    "INSERT INTO wl_share_access (user_id, wishlist_id, public_token, granted_at) "
                    "VALUES (:uid, :wid, :token, '2026-01-01T00:00:00+00:00')"
                ),
                [{"uid": uid, "wid": wl1.id, "token": wl1.public_token} for uid in bulk_uids],
            )

        deleted_sa = {(uid, wl1.id) for uid in bulk_uids}
        with _capture_sql(store) as statements:
            async with store.engine.begin() as conn:
                await _delete_revoked_share_access(conn, deleted_sa)

        delete_sa_stmts = [
            stmt
            for stmt in statements
            if "delete" in stmt.lower() and "wl_share_access" in stmt.lower()
        ]
        assert len(delete_sa_stmts) == 2, (
            f"Expected 2 chunked DELETE statements for 505 users, got {len(delete_sa_stmts)}"
        )

        async def _remaining_grants(conn: AsyncConnection) -> set[tuple[int, int]]:
            rows = (
                await conn.execute(text("SELECT user_id, wishlist_id FROM wl_share_access"))
            ).all()
            return {(int(r.user_id), int(r.wishlist_id)) for r in rows}

        remaining = await store.execute_read(_remaining_grants)
        assert remaining == {(keep_visitor.telegram_id, wl2.id)}
    finally:
        await store.dispose()
