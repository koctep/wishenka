"""History open batches share-access checks (WISHENKA-353).

``RepoWishlistOps.get_history`` must verify active share-link grants in a
single batched ``wl_share_access`` query for non-deleted, non-owner,
non-member wishlists instead of issuing one ``has_valid_share_access`` query
per row. Empty history and owner/member-only history must issue zero
``wl_share_access`` queries.
"""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path
from unittest.mock import patch

import pytest
from sqlalchemy import event, text

from wishenka.auth.models import AuthenticatedUser, TelegramUser
from wishenka.users.store import UserStore
from wishenka.wishlists.models import WishlistRole
from wishenka.wishlists.service import WishlistService
from wishenka.wishlists.store import WishlistStore

pytestmark = pytest.mark.timeout(30)

_FROZEN = datetime(2026, 6, 1, 12, 0, tzinfo=UTC)
_VIEWER_ID = 35301
_HOST_ID = 35302
_EMPTY_USER_ID = 35303
_OPEN_LIMIT = 20
_SHARE_COUNT = 5
_SHARE_BATCH = "FROM wl_share_access WHERE user_id = ? AND wishlist_id IN ("


def _user(telegram_id: int, first_name: str) -> AuthenticatedUser:
    return AuthenticatedUser(
        telegram_id=telegram_id,
        first_name=first_name,
        auth_method="session_token",
    )


def _compact(statement: str) -> str:
    return " ".join(statement.split())


def _batch_ids_from_params(parameters: object, user_id: int) -> set[int]:
    if isinstance(parameters, dict):
        return {
            int(value)
            for key, value in parameters.items()
            if key.startswith("id_") and isinstance(value, int) and not isinstance(value, bool)
        }
    if isinstance(parameters, (list, tuple)):
        return {
            int(value)
            for value in parameters
            if isinstance(value, int) and not isinstance(value, bool) and value != user_id
        }
    return set()


def _share_access_observation(
    captured: list[tuple[str, object]],
    *,
    user_id: int,
) -> dict[str, object]:
    """Count total, per-row, and batched ``wl_share_access`` SQL statements."""
    total = 0
    per_row = 0
    batches = 0
    batch_ids: set[int] = set()
    for statement, parameters in captured:
        compact = _compact(statement)
        if "FROM wl_share_access WHERE" not in compact:
            continue
        total += 1
        if _SHARE_BATCH in compact:
            batches += 1
            batch_ids.update(_batch_ids_from_params(parameters, user_id))
        else:
            per_row += 1
    return {
        "total": total,
        "per_row": per_row,
        "batches": batches,
        "batch_ids": batch_ids,
    }


@contextmanager
def _frozen_recording_clock(moment: datetime) -> Iterator[None]:
    """Freeze view timestamps in both record paths."""
    with (
        patch("wishenka.wishlists.service.datetime") as service_clock,
        patch("wishenka.wishlists.repo_ops.datetime") as repo_clock,
    ):
        service_clock.now.return_value = moment
        repo_clock.now.return_value = moment
        yield


@contextmanager
def _capture_sql(store: WishlistStore) -> Iterator[list[tuple[str, object]]]:
    """Record compiled SQL statements on the wishlist engine."""
    captured: list[tuple[str, object]] = []

    def capture(
        _conn: object,
        _cursor: object,
        statement: str,
        parameters: object,
        _context: object,
        _executemany: object,
    ) -> None:
        captured.append((statement, parameters))

    event.listen(store.engine.sync_engine, "before_cursor_execute", capture)
    try:
        yield captured
    finally:
        event.remove(store.engine.sync_engine, "before_cursor_execute", capture)


async def _open_stores(tmp_path: Path) -> tuple[WishlistStore, UserStore]:
    db_url = f"sqlite+aiosqlite:///{tmp_path / 'wishenka_353_history_share_batch.db'}"
    store = WishlistStore(db_url)
    await store.initialize()
    return store, UserStore(db_url)


async def _seed_users(
    users: UserStore,
) -> tuple[AuthenticatedUser, AuthenticatedUser, AuthenticatedUser]:
    await users.upsert_user(TelegramUser(id=_VIEWER_ID, first_name="Viewer"))
    await users.upsert_user(TelegramUser(id=_HOST_ID, first_name="Host"))
    await users.upsert_user(TelegramUser(id=_EMPTY_USER_ID, first_name="Empty"))
    return (
        _user(_VIEWER_ID, "Viewer"),
        _user(_HOST_ID, "Host"),
        _user(_EMPTY_USER_ID, "Empty"),
    )


@pytest.mark.asyncio
async def test_history_open_batches_share_access_for_non_member_wishlists(
    tmp_path: Path,
) -> None:
    """History open issues one batched wl_share_access check and preserves visibility."""
    store, users = await _open_stores(tmp_path)
    try:
        viewer, host, _ = await _seed_users(users)
        service = WishlistService(store=store)

        share_ids: list[int] = []
        for idx in range(_SHARE_COUNT):
            wl = await service.create_wishlist(owner=host, title=f"Shared {idx}")
            await service.get_wishlist_by_public_token(wl.public_token, current_user=viewer)
            share_ids.append(wl.id)

        rotated_wl = await service.create_wishlist(owner=host, title="Rotated Share")
        await service.get_wishlist_by_public_token(rotated_wl.public_token, current_user=viewer)

        revoked_wl = await service.create_wishlist(owner=host, title="Revoked Share")
        await service.get_wishlist_by_public_token(revoked_wl.public_token, current_user=viewer)

        owned_wl = await service.create_wishlist(owner=viewer, title="Owned")
        member_wl = await service.create_wishlist(owner=host, title="Member")
        await service.add_member(member_wl.id, host, viewer.telegram_id, WishlistRole.MEMBER)

        deleted_wl = await service.create_wishlist(owner=host, title="Deleted Share")
        await service.get_wishlist_by_public_token(deleted_wl.public_token, current_user=viewer)

        with _frozen_recording_clock(_FROZEN):
            await service.record_view(viewer, deleted_wl.id)
            await service.record_view(viewer, rotated_wl.id)
            await service.record_view(viewer, revoked_wl.id)
            for wl_id in share_ids:
                await service.record_view(viewer, wl_id)
            await service.record_view(viewer, owned_wl.id)
            await service.record_view(viewer, member_wl.id)

        # Simulate stale grant (rotated token) and revoked grant while history rows remain.
        async with store.engine.begin() as conn:
            await conn.execute(
                text(
                    "UPDATE wl_share_access SET public_token = 'stale-token' "
                    "WHERE user_id = :uid AND wishlist_id = :wlid"
                ),
                {"uid": viewer.telegram_id, "wlid": rotated_wl.id},
            )
            await conn.execute(
                text("DELETE FROM wl_share_access WHERE user_id = :uid AND wishlist_id = :wlid"),
                {"uid": viewer.telegram_id, "wlid": revoked_wl.id},
            )

        await service.delete_wishlist(deleted_wl.id, host)

        expected_ids = [member_wl.id, owned_wl.id, *reversed(share_ids)]
        expected_share_candidates = set(share_ids)

        with _capture_sql(store) as captured:
            history = await service.get_history(viewer, limit=_OPEN_LIMIT)

        returned_ids = [wishlist.id for wishlist, _viewed_at in history]
        assert returned_ids == expected_ids
        assert rotated_wl.id not in returned_ids
        assert revoked_wl.id not in returned_ids
        assert deleted_wl.id not in returned_ids

        observed = _share_access_observation(captured, user_id=viewer.telegram_id)
        assert observed == {
            "total": 1,
            "per_row": 0,
            "batches": 1,
            "batch_ids": expected_share_candidates,
        }
    finally:
        await users.engine.dispose()
        await store.engine.dispose()


@pytest.mark.asyncio
async def test_history_open_skips_share_access_for_empty_and_owner_member_only(
    tmp_path: Path,
) -> None:
    """Empty history and owner/member-only history issue zero wl_share_access queries."""
    store, users = await _open_stores(tmp_path)
    try:
        viewer, host, empty_user = await _seed_users(users)
        service = WishlistService(store=store)

        owned_wl = await service.create_wishlist(owner=viewer, title="Viewer Owned")
        member_wl = await service.create_wishlist(owner=host, title="Viewer Member")
        await service.add_member(member_wl.id, host, viewer.telegram_id, WishlistRole.MEMBER)

        with _frozen_recording_clock(_FROZEN):
            await service.record_view(viewer, owned_wl.id)
            await service.record_view(viewer, member_wl.id)

        with _capture_sql(store) as empty_captured:
            empty_history = await service.get_history(empty_user, limit=_OPEN_LIMIT)
        assert empty_history == []
        assert _share_access_observation(empty_captured, user_id=empty_user.telegram_id) == {
            "total": 0,
            "per_row": 0,
            "batches": 0,
            "batch_ids": set(),
        }

        with _capture_sql(store) as direct_captured:
            direct_history = await service.get_history(viewer, limit=_OPEN_LIMIT)
        assert [wishlist.id for wishlist, _viewed_at in direct_history] == [
            member_wl.id,
            owned_wl.id,
        ]
        assert _share_access_observation(direct_captured, user_id=viewer.telegram_id) == {
            "total": 0,
            "per_row": 0,
            "batches": 0,
            "batch_ids": set(),
        }
    finally:
        await users.engine.dispose()
        await store.engine.dispose()
