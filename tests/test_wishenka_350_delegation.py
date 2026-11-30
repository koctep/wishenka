"""Contract for shared service methods and their repository implementations."""

from __future__ import annotations

from datetime import timedelta
from inspect import iscoroutinefunction, signature
from pathlib import Path
from typing import Any
from unittest.mock import AsyncMock

import pytest

from tests.receipt_support import OWNER, open_service
from wishenka.wishlists.exceptions import (
    InvalidInviteTokenError,
    WishlistError,
    WishlistNotFoundError,
)
from wishenka.wishlists.models import WishlistRole
from wishenka.wishlists.repo_ops import RepoWishlistOps
from wishenka.wishlists.service import _SHARED_REPOSITORY_METHODS, WishlistService

pytestmark = pytest.mark.timeout(30)

# Each case uses an empty database and deliberately missing IDs or tokens, except creation
# and collection operations. Explicit entries make additions to the public inventory visible.
NOT_FOUND = WishlistNotFoundError
CASES: dict[str, tuple[tuple[Any, ...], dict[str, Any], type[Exception] | None]] = {
    "create_wishlist": ((OWNER,), {"title": "Delegation"}, None),
    "get_wishlist_or_none": ((999,), {}, None),
    "get_wishlist_by_public_token": (("missing",), {}, NOT_FOUND),
    "get_wishlist_by_invite_token": (("missing",), {}, None),
    "add_member": ((999, OWNER, 202), {}, NOT_FOUND),
    "remove_member": ((999, OWNER, 202), {}, NOT_FOUND),
    "set_member_role": ((999, OWNER, 202, WishlistRole.MEMBER), {}, NOT_FOUND),
    "update_wishlist": ((999, OWNER), {"title": "Updated"}, NOT_FOUND),
    "archive_wishlist": ((999, OWNER), {}, NOT_FOUND),
    "unarchive_wishlist": ((999, OWNER), {}, NOT_FOUND),
    "classify_owner_delete": ((999, OWNER, 30), {}, None),
    "delete_wishlist": ((999, OWNER), {}, NOT_FOUND),
    "list_deleted_wishlists": ((OWNER,), {}, None),
    "restore_deleted_wishlist": ((999, OWNER), {}, NOT_FOUND),
    "add_wish_item": ((999, OWNER, "Gift"), {}, NOT_FOUND),
    "reorder_wish_items": ((999, OWNER, [1]), {}, NOT_FOUND),
    "archive_wish_item": ((999, 1, OWNER), {}, NOT_FOUND),
    "restore_wish_item": ((999, 1, OWNER), {}, NOT_FOUND),
    "join_by_invite": (("missing", OWNER), {}, InvalidInviteTokenError),
    "regenerate_public_token": ((999, OWNER), {}, NOT_FOUND),
    "regenerate_invite_token": ((999, OWNER), {}, NOT_FOUND),
    "add_favorite": ((OWNER, 999), {}, NOT_FOUND),
    "remove_favorite": ((OWNER, 999), {}, None),
    "list_favorites": ((OWNER,), {}, None),
    "record_view": ((OWNER, 999), {}, NOT_FOUND),
    "get_history": ((OWNER,), {}, None),
    "clear_history": ((OWNER,), {}, None),
}


def test_inventory_and_coroutine_contract() -> None:
    assert CASES.keys() == _SHARED_REPOSITORY_METHODS
    for name in CASES:
        assert iscoroutinefunction(getattr(WishlistService, name))
        assert iscoroutinefunction(getattr(RepoWishlistOps, name))
        args, kwargs, _ = CASES[name]
        signature(getattr(WishlistService, name)).bind(None, *args, **kwargs)


async def _assert_delegates(
    service: WishlistService, name: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    args, kwargs, expected_error = CASES[name]
    original = getattr(RepoWishlistOps, name)
    observed: list[tuple[str, Any]] = []

    async def spy(ops: RepoWishlistOps, *actual_args: Any, **actual_kwargs: Any) -> Any:
        try:
            result = await original(ops, *actual_args, **actual_kwargs)
        except WishlistError as exc:
            observed.append(("error", exc))
            raise
        observed.append(("result", result))
        return result

    monkeypatch.setattr(RepoWishlistOps, name, spy)
    try:
        result = await getattr(service, name)(*args, **kwargs)
    except WishlistError as exc:
        assert expected_error is not None, f"{name} unexpectedly failed: {exc}"
        assert type(exc) is expected_error
        assert observed == [("error", exc)]
    else:
        assert expected_error is None, f"{name} did not raise {expected_error}"
        assert len(observed) == 1 and observed[0][0] == "result"
        assert result is observed[0][1]


@pytest.mark.asyncio
@pytest.mark.parametrize("name", sorted(CASES))
async def test_store_backed_shared_methods_enter_real_repository(
    name: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    async with open_service(tmp_path / "delegation.db", OWNER) as service:
        await _assert_delegates(service, name, monkeypatch)


@pytest.mark.asyncio
@pytest.mark.parametrize("name", sorted(CASES))
async def test_shared_methods_fail_closed_without_store(
    name: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    args, kwargs, _ = CASES[name]
    operation = AsyncMock()
    monkeypatch.setattr(RepoWishlistOps, name, operation)
    with pytest.raises(WishlistNotFoundError, match="repository path"):
        await getattr(WishlistService.in_memory(), name)(*args, **kwargs)
    operation.assert_not_awaited()


@pytest.mark.asyncio
async def test_contract_detects_exposed_fail_closed_stub(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    name = "get_wishlist_or_none"
    original = getattr(WishlistService, name).__wrapped__
    monkeypatch.setattr(WishlistService, name, original)
    async with open_service(tmp_path / "mutation.db", OWNER) as service:
        with pytest.raises(AssertionError, match="unexpectedly failed"):
            await _assert_delegates(service, name, monkeypatch)


@pytest.mark.asyncio
async def test_configured_invite_ttl_is_forwarded(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    ttl = timedelta(days=2)
    async with open_service(tmp_path / "ttl.db", OWNER) as service:
        service._default_invite_ttl = ttl
        original = RepoWishlistOps.create_wishlist
        observed: list[timedelta | None] = []

        async def spy(ops: RepoWishlistOps, *args: Any, **kwargs: Any) -> Any:
            bound = signature(original).bind(ops, *args, **kwargs)
            observed.append(bound.arguments["invite_token_expires_in"])
            return await original(ops, *args, **kwargs)

        monkeypatch.setattr(RepoWishlistOps, "create_wishlist", spy)
        await service.create_wishlist(OWNER, title="TTL")
        assert observed == [ttl]
