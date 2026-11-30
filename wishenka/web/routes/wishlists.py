"""Authenticated wishlist management and public sharing endpoints."""

import json
import logging
from collections.abc import Awaitable, Callable
from datetime import UTC, datetime, timedelta
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from fastapi.encoders import jsonable_encoder
from pydantic import BaseModel, field_validator, model_validator
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from wishenka.auth.dependencies import get_current_user, get_optional_current_user, get_settings
from wishenka.auth.models import AuthenticatedUser
from wishenka.config import Settings
from wishenka.sqlite import is_sqlite_busy
from wishenka.web.dependencies import WishlistReadRepo, WishlistRepo, get_wishlist_store
from wishenka.web.idempotency import (
    build_replay_response,
    compute_request_hash,
    parse_idempotency_key,
    retention_hours_from_request,
)
from wishenka.web.routes.reservations import execute as execute_reservation
from wishenka.wishlists.exceptions import (
    IdempotencyConflictError,
    InvalidInviteTokenError,
    PermissionDeniedError,
    WishlistArchivedError,
    WishlistDeletedError,
    WishlistNameContractError,
    WishlistNotFoundError,
    WishlistRetentionExpiredError,
)
from wishenka.wishlists.models import Wishlist, WishlistRole, WishlistStatus
from wishenka.wishlists.name_contract import (
    coerce_optional_detail,
    coerce_wishlist_name,
    stored_name_error_detail,
)
from wishenka.wishlists.policy import WishlistAccessPolicy
from wishenka.wishlists.repo_ops import RepoWishlistOps
from wishenka.wishlists.repository import WishlistRepository
from wishenka.wishlists.retention import OwnerDeleteKind, wishlist_retention_days
from wishenka.wishlists.schemas import PromiseActionDTO, ReservationQuantityDTO
from wishenka.wishlists.service import (
    WishlistService,
    project_reservation_action,
    record_share_view_if_authenticated,
)
from wishenka.wishlists.store import WishlistStore

router = APIRouter()
logger = logging.getLogger("wishenka.web.wishlists")
User = Annotated[AuthenticatedUser, Depends(get_current_user)]
OptionalUser = Annotated[AuthenticatedUser | None, Depends(get_optional_current_user)]


def get_retention_days(settings: Annotated[Settings, Depends(get_settings)]) -> int:
    """Period the wishlist routes pass into the shared retention rule."""
    return wishlist_retention_days(settings)


RetentionDays = Annotated[int, Depends(get_retention_days)]


class WishlistInput(BaseModel):
    """Editable wishlist details. A present name must pass the shared contract."""

    name: str | None = None
    description: str | None = None
    event_title: str | None = None
    event_date: datetime | None = None

    @field_validator("name", mode="before")
    @classmethod
    def _name(cls, value: object) -> object:
        return coerce_wishlist_name(value)

    @field_validator("description", "event_title", mode="before")
    @classmethod
    def _optional_text(cls, value: object) -> object:
        return coerce_optional_detail(value)


class WishlistCreateInput(WishlistInput):
    """Creation payload: the title is required, including when the key is absent."""

    name: str

    @model_validator(mode="before")
    @classmethod
    def _missing_name_is_present(cls, data: Any) -> Any:
        """A missing name is the required-name error, not Pydantic's missing type."""
        if isinstance(data, dict) and "name" not in data:
            return {**data, "name": None}
        return data


async def execute[T](
    request: Request,
    action: Callable[[Any], Awaitable[T]],
    *,
    repo: WishlistRepository | None = None,
) -> T:
    """Run an operation against WishlistRepository or an injected test service."""
    operation = getattr(request.scope.get("endpoint"), "__name__", "")
    storage_failed = False
    try:
        if repo is None:
            raise RuntimeError("WishlistRepository dependency is required")
        result = await action(RepoWishlistOps(repo))
        if operation in {
            "update_wishlist",
            "change_status",
            "reset_share",
            "restore_deleted_wishlist",
            "delete_wishlist",
        }:
            logger.info(
                "Wishlist mutation committed: %s",
                operation,
                extra={"event": "wishlist_mutation_committed", "operation": operation},
            )
        return result
    except SQLAlchemyError as exc:
        if is_sqlite_busy(exc):
            raise
        logger.error(
            "Wishlist storage operation failed due to database error",
            extra={"event": "wishlist_store_error"},
        )
        storage_failed = True
    except WishlistRetentionExpiredError as exc:
        logger.warning(
            "Wishlist restore rejected because retention window expired: %s",
            operation,
            extra={"event": "wishlist_retention_expired", "operation": operation},
        )
        raise HTTPException(
            status_code=410,
            detail={
                "code": "retention_expired",
                "message": "Wishlist retention window has expired",
            },
        ) from exc
    except (WishlistNotFoundError, WishlistDeletedError, PermissionDeniedError) as exc:
        if isinstance(exc, PermissionDeniedError):
            logger.warning(
                "Wishlist operation permission denied: %s",
                operation,
                extra={"event": "wishlist_permission_denied", "operation": operation},
            )
        raise HTTPException(status_code=404, detail="Wishlist not found") from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except WishlistNameContractError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=stored_name_error_detail(exc.failure),
        ) from exc
    except WishlistArchivedError as exc:
        logger.warning(
            "Wishlist operation on archived list rejected: %s",
            operation,
            extra={"event": "wishlist_archived_mutation_blocked", "operation": operation},
        )
        raise HTTPException(status_code=409, detail="Wishlist is archived") from exc
    if storage_failed:
        raise RuntimeError("Wishlist storage operation failed")
    raise AssertionError("Unreachable")


def require_member(wishlist: Wishlist, user: AuthenticatedUser, manager: bool = False) -> None:
    """Reject non-members and non-managers without revealing whether a list exists."""
    ctx = WishlistAccessPolicy.resolve_context(user, wishlist)
    if not (ctx.is_admin if manager else ctx.is_member):
        logger.warning(
            "Access denied for user %s on wishlist %s (required_manager=%s)",
            user.telegram_id,
            wishlist.id,
            manager,
            extra={
                "event": "wishlist_access_denied",
                "wishlist_id": wishlist.id,
                "user_id": user.telegram_id,
                "required_manager": manager,
            },
        )
        raise HTTPException(status_code=404, detail="Wishlist not found")


def projection(
    wishlist: Wishlist,
    user: AuthenticatedUser | None,
    public: bool,
    is_favorite: bool | None = None,
) -> dict[str, Any]:
    """Return only fields permitted for the caller, never reservation data publicly."""
    result: dict[str, Any] = {
        "id": wishlist.id,
        "name": wishlist.title,
        "description": wishlist.description,
        "event_title": wishlist.event_title,
        "event_date": wishlist.event_date,
        "status": wishlist.status.value,
        "items": [],
    }
    is_member = (
        not public
        and user is not None
        and WishlistAccessPolicy.resolve_context(user, wishlist).is_member
    )
    for item in wishlist.items:
        if not is_member and not item.is_active:
            continue
        result["items"].append(
            {
                "id": item.id,
                "title": item.title,
                "description": item.description,
                "link": item.link,
                "image_url": item.image_url,
                "price": item.price,
                "currency": item.currency,
                "quantity": item.quantity,
                "received_quantity": item.received_quantity,
                "remaining_quantity": item.remaining_quantity,
                "is_active": item.is_active,
                "priority": item.priority.value,
                "category": item.category,
                "is_archived": item.is_archived,
                "recipient_name": item.recipient_name,
            }
        )
    if not public and user is not None:
        ctx = WishlistAccessPolicy.resolve_context(user, wishlist)
        if ctx.role:
            result["role"] = ctx.role.value
        elif is_favorite:
            result["role"] = "favorite"
        else:
            result["role"] = None
        if is_favorite is not None:
            result["is_favorite"] = is_favorite
        result["members"] = member_projection(wishlist)
        if ctx.is_admin:
            result["share_token"] = wishlist.public_token
            result["invite_token"] = wishlist.invite_token
    return result


@router.post("/api/wishlists", status_code=201)
async def create_wishlist(
    request: Request,
    body: WishlistCreateInput,
    user: User,
    store: Annotated[WishlistStore, Depends(get_wishlist_store)],
) -> Response:
    key = parse_idempotency_key(request)
    fingerprint = compute_request_hash(
        "create_wishlist", {"actor_id": user.telegram_id}, body.model_dump(mode="json")
    )

    async def action(service: Any) -> dict[str, Any]:
        settings = getattr(request.app.state, "settings", None)
        ttl_seconds = getattr(settings, "invite_token_ttl_seconds", None)
        expires_in = timedelta(seconds=ttl_seconds) if ttl_seconds is not None else None
        wl = await service.create_wishlist(
            owner=user,
            title=body.name,
            description=body.description,
            event_title=body.event_title,
            event_date=body.event_date,
            invite_token_expires_in=expires_in,
        )
        return projection(wl, user, False, is_favorite=False)

    async def work(repo: WishlistRepository) -> tuple[int, str, str, int | None]:
        now = datetime.now(UTC)
        if key is not None:
            existing = (
                await repo.conn.execute(
                    text(
                        "SELECT request_hash, response_status, response_content_type, "
                        "response_body, expires_at FROM wl_idempotency_records "
                        "WHERE actor_id=:actor AND idempotency_key=:key"
                    ),
                    {"actor": user.telegram_id, "key": key},
                )
            ).one_or_none()
            if existing is not None and datetime.fromisoformat(existing.expires_at) > now:
                if existing.request_hash != fingerprint:
                    raise IdempotencyConflictError()
                return (
                    int(existing.response_status),
                    str(existing.response_content_type),
                    str(existing.response_body),
                    None,
                )
        result = await execute(request, action, repo=repo)
        response_body = json.dumps(
            jsonable_encoder(result), ensure_ascii=False, separators=(",", ":")
        )
        if key is not None:
            await repo.conn.execute(
                text(
                    "INSERT OR REPLACE INTO wl_idempotency_records "
                    "(actor_id, idempotency_key, request_hash, response_status, "
                    "response_content_type, response_body, created_at, expires_at) "
                    "VALUES (:actor, :key, :hash, 201, 'application/json', :body, :now, :expires)"
                ),
                {
                    "actor": user.telegram_id,
                    "key": key,
                    "hash": fingerprint,
                    "body": response_body,
                    "now": now.isoformat(),
                    "expires": (
                        now + timedelta(hours=retention_hours_from_request(request))
                    ).isoformat(),
                },
            )
        return 201, "application/json", response_body, int(result["id"])

    try:
        response_status, content_type, response_body, created_id = await store.run_repository(work)
    except IdempotencyConflictError as exc:
        logger.warning(
            "Wishlist creation idempotency conflict for user %s",
            user.telegram_id,
            extra={
                "event": "wishlist_idempotency_conflict",
                "reason": "idempotency_conflict",
                "operation": "create_wishlist",
                "user_id": user.telegram_id,
            },
        )
        raise HTTPException(
            status_code=409, detail="Idempotency key conflicts with request"
        ) from exc
    if created_id is not None:
        logger.info(
            "Wishlist created: id=%s by user=%s",
            created_id,
            user.telegram_id,
            extra={
                "event": "wishlist_created",
                "wishlist_id": created_id,
                "user_id": user.telegram_id,
            },
        )
        logger.info(
            "Wishlist mutation committed: create_wishlist",
            extra={"event": "wishlist_mutation_committed", "operation": "create_wishlist"},
        )
    else:
        logger.info(
            "Idempotent wishlist creation replayed for user %s",
            user.telegram_id,
            extra={
                "event": "idempotency_replay_hit",
                "operation": "create_wishlist",
                "user_id": user.telegram_id,
                "response_status": response_status,
            },
        )
    return build_replay_response(response_status, content_type, response_body)


@router.get("/api/wishlists")
async def list_wishlists(
    request: Request, user: User, repo: WishlistRepo, include_archived: bool = False
) -> list[dict[str, Any]]:
    async def action(service: RepoWishlistOps) -> list[dict[str, Any]]:
        wls = await service.repo.list_accessible_wishlists(
            user.telegram_id, include_archived=include_archived
        )
        fav_ids = await service.repo.list_favorite_ids(user.telegram_id)
        return [projection(wl, user, False, is_favorite=(wl.id in fav_ids)) for wl in wls]

    return await execute(request, action, repo=repo)


@router.get("/api/wishlists/deleted")
async def list_deleted_wishlists(
    request: Request, user: User, repo: WishlistRepo, retention_days: RetentionDays
) -> list[dict[str, Any]]:
    """Return owner's soft-deleted wishlists still inside the retention window."""

    async def action(service: Any) -> list[dict[str, Any]]:
        entries = await service.list_deleted_wishlists(user, retention_days=retention_days)
        logger.info(
            "Deleted wishlists listed for user %s",
            user.telegram_id,
            extra={
                "event": "wishlist_deleted_listed",
                "user_id": user.telegram_id,
                "count": len(entries),
                "retention_days": retention_days,
            },
        )
        return [
            {
                "id": wl.id,
                "name": wl.title,
                "description": wl.description,
                "event_title": wl.event_title,
                "event_date": wl.event_date.isoformat() if wl.event_date else None,
                "deleted_at": wl.updated_at.isoformat(),
                "expires_at": expires_at.isoformat(),
                "days_remaining": days_remaining,
            }
            for wl, expires_at, days_remaining in entries
        ]

    return await execute(request, action, repo=repo)


@router.get("/api/wishlists/{wishlist_id}")
async def get_wishlist(
    request: Request, wishlist_id: int, user: User, repo: WishlistReadRepo
) -> dict[str, Any]:
    async def action(service: Any) -> dict[str, Any]:
        wl = await service.get_wishlist_by_id(wishlist_id)
        require_member(wl, user)
        is_fav = await service.repo.is_favorite(user.telegram_id, wl.id)
        return projection(
            wl,
            user,
            False,
            is_favorite=is_fav,
        )

    return await execute(request, action, repo=repo)


@router.get("/api/favorites")
async def list_favorites(request: Request, user: User, repo: WishlistRepo) -> list[dict[str, Any]]:
    async def action(service: Any) -> list[dict[str, Any]]:
        favs = await service.list_favorites(user)
        result = []
        for wl in favs:
            ctx = WishlistAccessPolicy.resolve_context(user, wl)
            role = ctx.role.value if ctx.role else "favorite"
            result.append(
                {
                    "id": wl.id,
                    "name": wl.title,
                    "description": wl.description,
                    "event_title": wl.event_title,
                    "event_date": wl.event_date.isoformat() if wl.event_date else None,
                    "status": wl.status.value,
                    "role": role,
                    "is_favorite": True,
                }
            )
        logger.info(
            "Favorites listed for user %s (count=%s)",
            user.telegram_id,
            len(result),
            extra={
                "event": "favorites_listed",
                "user_id": user.telegram_id,
                "count": len(result),
            },
        )
        return result

    return await execute(request, action, repo=repo)


@router.post("/api/favorites/{wishlist_id}")
async def add_favorite(
    request: Request, wishlist_id: int, user: User, repo: WishlistRepo
) -> dict[str, Any]:
    async def action(service: Any) -> dict[str, Any]:
        await service.add_favorite(user, wishlist_id)
        logger.info(
            "Wishlist %s favorited by user %s",
            wishlist_id,
            user.telegram_id,
            extra={
                "event": "favorite_added",
                "wishlist_id": wishlist_id,
                "user_id": user.telegram_id,
            },
        )
        return {"status": "favorited", "wishlist_id": wishlist_id}

    return await execute(request, action, repo=repo)


@router.delete("/api/favorites/{wishlist_id}")
async def remove_favorite(
    request: Request, wishlist_id: int, user: User, repo: WishlistRepo
) -> dict[str, Any]:
    async def action(service: Any) -> dict[str, Any]:
        await service.remove_favorite(user, wishlist_id)
        logger.info(
            "Wishlist %s unfavorited by user %s",
            wishlist_id,
            user.telegram_id,
            extra={
                "event": "favorite_removed",
                "wishlist_id": wishlist_id,
                "user_id": user.telegram_id,
            },
        )
        return {"status": "removed", "wishlist_id": wishlist_id}

    return await execute(request, action, repo=repo)


@router.get("/api/history")
async def get_history(request: Request, user: User, repo: WishlistRepo) -> list[dict[str, Any]]:
    async def action(service: Any) -> list[dict[str, Any]]:
        history_entries = await service.get_history(user, limit=20)
        fav_ids = await service.repo.list_favorite_ids(user.telegram_id)
        result = []
        for wl, viewed_at in history_entries:
            ctx = WishlistAccessPolicy.resolve_context(user, wl)
            is_fav = wl.id in fav_ids
            role = ctx.role.value if ctx.role else ("favorite" if is_fav else None)
            result.append(
                {
                    "id": wl.id,
                    "name": wl.title,
                    "description": wl.description,
                    "event_title": wl.event_title,
                    "event_date": wl.event_date.isoformat() if wl.event_date else None,
                    "viewed_at": viewed_at.isoformat(),
                    "is_favorite": is_fav,
                    "role": role,
                }
            )
        return result

    return await execute(request, action, repo=repo)


@router.post("/api/history/{wishlist_id}")
async def record_view(
    request: Request, wishlist_id: int, user: User, repo: WishlistRepo
) -> dict[str, Any]:
    async def action(service: Any) -> dict[str, Any]:
        await service.record_view(user, wishlist_id)
        return {"status": "recorded", "wishlist_id": wishlist_id}

    return await execute(request, action, repo=repo)


@router.delete("/api/history")
async def clear_history(request: Request, user: User, repo: WishlistRepo) -> dict[str, Any]:
    async def action(service: Any) -> dict[str, Any]:
        await service.clear_history(user)
        return {"status": "cleared"}

    return await execute(request, action, repo=repo)


@router.patch("/api/wishlists/{wishlist_id}")
async def update_wishlist(
    request: Request, wishlist_id: int, body: WishlistInput, user: User, repo: WishlistRepo
) -> dict[str, Any]:
    async def action(service: Any) -> dict[str, Any]:
        updates = body.model_dump(exclude_unset=True)
        kwargs: dict[str, Any] = {}
        for key, value in updates.items():
            kwargs["title" if key == "name" else key] = value
        wl = await service.update_wishlist(wishlist_id, user, **kwargs)
        logger.info(
            "Wishlist updated: id=%s by user=%s",
            wishlist_id,
            user.telegram_id,
            extra={
                "event": "wishlist_updated",
                "wishlist_id": wishlist_id,
                "user_id": user.telegram_id,
            },
        )
        return projection(wl, user, False)

    return await execute(request, action, repo=repo)


@router.delete("/api/wishlists/{wishlist_id}")
async def delete_wishlist(
    request: Request,
    wishlist_id: int,
    user: User,
    repo: WishlistRepo,
    retention_days: RetentionDays,
) -> dict[str, Any]:
    """Soft-delete a wishlist for its owner; repeats inside the retention window succeed."""

    async def action(service: Any) -> dict[str, Any]:
        decision = await service.classify_owner_delete(wishlist_id, user, retention_days)
        if decision.kind == OwnerDeleteKind.MISSING:
            logger.warning(
                "Wishlist delete rejected: wishlist %s not found",
                wishlist_id,
                extra={
                    "event": "wishlist_delete_not_found",
                    "wishlist_id": wishlist_id,
                    "user_id": user.telegram_id,
                },
            )
            raise WishlistNotFoundError("Wishlist not found")
        if decision.kind == OwnerDeleteKind.FORBIDDEN:
            # Server-side only: the client gets the same 404 as for an unknown id.
            logger.warning(
                "Wishlist delete rejected: user %s is not the owner of wishlist %s",
                user.telegram_id,
                wishlist_id,
                extra={
                    "event": "wishlist_delete_denied",
                    "wishlist_id": wishlist_id,
                    "user_id": user.telegram_id,
                },
            )
            raise PermissionDeniedError("Only the owner can delete a wishlist")
        if decision.kind == OwnerDeleteKind.EXPIRED:
            raise WishlistRetentionExpiredError("Wishlist retention window has expired")
        outcome = "deleted"
        if decision.kind == OwnerDeleteKind.REPEAT:
            outcome = "already_deleted"
        else:
            await service.delete_wishlist(wishlist_id, user)
        logger.info(
            "Wishlist %s deleted by owner %s (%s)",
            wishlist_id,
            user.telegram_id,
            outcome,
            extra={
                "event": "wishlist_deleted_by_owner",
                "wishlist_id": wishlist_id,
                "user_id": user.telegram_id,
                "retention_days": retention_days,
                "outcome": outcome,
            },
        )
        return {"status": "deleted", "wishlist_id": wishlist_id, "retention_days": retention_days}

    return await execute(request, action, repo=repo)


@router.post("/api/wishlists/{wishlist_id}/restore-deleted")
async def restore_deleted_wishlist(
    request: Request,
    wishlist_id: int,
    user: User,
    repo: WishlistRepo,
    retention_days: RetentionDays,
) -> dict[str, Any]:
    """Restore owner's soft-deleted wishlist within the retention window."""

    async def action(service: Any) -> dict[str, Any]:
        wl = await service.restore_deleted_wishlist(
            wishlist_id,
            user,
            retention_days=retention_days,
        )
        logger.info(
            "Deleted wishlist %s restored for user %s",
            wishlist_id,
            user.telegram_id,
            extra={
                "event": "wishlist_restored_from_deleted",
                "wishlist_id": wishlist_id,
                "user_id": user.telegram_id,
                "retention_days": retention_days,
            },
        )
        is_fav = await service.repo.is_favorite(user.telegram_id, wl.id)
        return projection(
            wl,
            user,
            False,
            is_favorite=is_fav,
        )

    return await execute(request, action, repo=repo)


@router.post("/api/wishlists/{wishlist_id}/{operation}")
async def change_status(
    request: Request, wishlist_id: int, operation: str, user: User, repo: WishlistRepo
) -> dict[str, Any]:
    async def action(service: Any) -> dict[str, Any]:
        wl = await service.get_wishlist_by_id(wishlist_id)
        require_member(wl, user, manager=True)
        if operation == "archive" and wl.status == WishlistStatus.ACTIVE:
            wl = await service.archive_wishlist(wishlist_id, user)
        elif operation == "restore" and wl.status == WishlistStatus.ARCHIVED:
            wl = await service.unarchive_wishlist(wishlist_id, user)
        elif operation not in {"archive", "restore"}:
            raise HTTPException(status_code=404, detail="Not found")
        else:
            logger.warning(
                "Invalid wishlist state transition: id=%s operation=%s status=%s",
                wishlist_id,
                operation,
                wl.status.value,
                extra={
                    "event": "wishlist_state_transition_invalid",
                    "wishlist_id": wishlist_id,
                    "operation": operation,
                    "status": wl.status.value,
                    "user_id": user.telegram_id,
                },
            )
            raise HTTPException(status_code=409, detail="Invalid wishlist state")
        logger.info(
            "Wishlist status changed: id=%s operation=%s new_status=%s by user=%s",
            wishlist_id,
            operation,
            wl.status.value,
            user.telegram_id,
            extra={
                "event": "wishlist_status_changed",
                "wishlist_id": wishlist_id,
                "operation": operation,
                "new_status": wl.status.value,
                "user_id": user.telegram_id,
            },
        )
        return projection(wl, user, False)

    return await execute(request, action, repo=repo)


@router.post("/api/wishlists/{wishlist_id}/share/reset")
async def reset_share(
    request: Request, wishlist_id: int, user: User, repo: WishlistRepo
) -> dict[str, Any]:
    async def action(service: Any) -> dict[str, Any]:
        wl = await service.get_wishlist_by_id(wishlist_id)
        require_member(wl, user, manager=True)
        if wl.status != WishlistStatus.ACTIVE:
            logger.warning(
                "Share token reset rejected: wishlist %s is archived",
                wishlist_id,
                extra={
                    "event": "wishlist_archived_mutation_blocked",
                    "wishlist_id": wishlist_id,
                    "user_id": user.telegram_id,
                },
            )
            raise HTTPException(status_code=409, detail="Wishlist is archived")
        old = wl.public_token
        for _ in range(5):
            new_tok = await service.regenerate_public_token(wishlist_id, user)
            wl.public_token = new_tok
            if wl.public_token != old:
                break
        else:
            logger.warning(
                "Failed to generate unique sharing link for wishlist %s",
                wishlist_id,
                extra={
                    "event": "share_token_generation_failed",
                    "wishlist_id": wishlist_id,
                    "user_id": user.telegram_id,
                },
            )
            raise HTTPException(status_code=503, detail="Could not generate sharing link")
        logger.info(
            "Wishlist share token reset: id=%s by user=%s",
            wishlist_id,
            user.telegram_id,
            extra={
                "event": "wishlist_share_token_reset",
                "wishlist_id": wishlist_id,
                "user_id": user.telegram_id,
            },
        )
        return projection(wl, user, False)

    return await execute(request, action, repo=repo)


@router.get("/api/public/wishlists/{token}")
async def public_wishlist(request: Request, token: str, repo: WishlistRepo) -> dict[str, Any]:
    """Return the anonymous-safe public wishlist payload via the domain projection."""

    async def action(service: Any) -> dict[str, Any]:
        try:
            view = await service.get_wishlist_by_public_token(token, None)
        except (WishlistNotFoundError, WishlistDeletedError):
            logger.warning(
                "Public wishlist lookup failed: token not found or deleted",
                extra={"event": "public_wishlist_not_found"},
            )
            raise HTTPException(status_code=404, detail="Wishlist not found") from None
        logger.info(
            "Public wishlist viewed: id=%s",
            view.id,
            extra={"event": "public_wishlist_viewed", "wishlist_id": view.id},
        )
        return {
            "id": view.id,
            "name": view.title,
            "description": view.description,
            "event_title": view.event_title,
            "event_date": view.event_date,
            "status": view.status.value,
            "items": [
                {
                    "id": item.id,
                    "title": item.title,
                    "description": item.description,
                    "link": item.link,
                    "image_url": item.image_url,
                    "price": item.price,
                    "currency": item.currency,
                    "quantity": item.quantity,
                    "received_quantity": item.received_quantity,
                    "remaining_quantity": item.remaining_quantity,
                    "is_active": not item.is_archived and (item.remaining_quantity or 0) > 0,
                    "priority": item.priority.value,
                    "category": item.category,
                    "is_archived": item.is_archived,
                    "recipient_name": item.recipient_name,
                }
                for item in view.items
            ],
        }

    return await execute(request, action, repo=repo)


@router.get("/api/public/wishlists/{token}/view")
async def public_wishlist_view(
    request: Request, token: str, user: OptionalUser, repo: WishlistRepo
) -> dict[str, Any]:
    """Return the domain's role-specific view without membership or invite secrets."""

    async def action(service: Any) -> dict[str, Any]:
        try:
            view = await service.get_wishlist_by_public_token(token, user)
        except (WishlistNotFoundError, WishlistDeletedError, PermissionDeniedError):
            logger.warning(
                "Public wishlist entry unavailable", extra={"event": "public_entry_unavailable"}
            )
            raise
        await record_share_view_if_authenticated(service, user, view.id)
        logger.info(
            "Public wishlist entry viewed",
            extra={
                "event": "public_entry_viewed",
                "wishlist_id": view.id,
                "identified": user is not None,
            },
        )
        return {
            "id": view.id,
            "title": view.title,
            "description": view.description,
            "status": view.status.value,
            "identified": user is not None,
            "items": [item.model_dump(mode="json") for item in view.items],
        }

    return await execute(request, action, repo=repo)


@router.post(
    "/api/public/wishlists/{token}/items/{item_id}/reservations",
    status_code=201,
    response_model=PromiseActionDTO,
)
async def reserve_from_public_link(
    request: Request, token: str, item_id: int, payload: ReservationQuantityDTO, user: User
) -> PromiseActionDTO | Response:
    """Resolve capability and reserve within the same transactional operation."""
    idempotency_key = parse_idempotency_key(request)

    async def action(service: WishlistService) -> PromiseActionDTO:
        wishlist = service._resolve_loaded_public_token(token, user)
        reservation = await service.create_reservation(
            item_id, user, payload.quantity, wishlist_id=wishlist.id
        )
        return project_reservation_action(reservation, user)

    request_hash = (
        compute_request_hash(
            "reserve_from_public_link",
            {"token": token, "item_id": item_id},
            {"quantity": payload.quantity},
        )
        if idempotency_key is not None
        else None
    )
    return await execute_reservation(
        request,
        action,
        item_id=item_id,
        idempotency_key=idempotency_key,
        actor_id=user.telegram_id,
        request_hash=request_hash,
        response_status=status.HTTP_201_CREATED,
    )


def member_projection(wishlist: Wishlist) -> list[dict[str, Any]]:
    """Expose roles without trusting client-supplied names or reservation data."""
    members = [
        {"user_id": wishlist.owner_id, "display_name": f"User {wishlist.owner_id}", "role": "owner"}
    ]
    members.extend(
        {
            "user_id": member.user_id,
            "display_name": f"User {member.user_id}",
            "role": member.role.value,
        }
        for member in wishlist.members
        if member.user_id != wishlist.owner_id
    )
    return members


class RoleInput(BaseModel):
    """Allowed role change values."""

    role: Literal["admin", "member"]


@router.get("/api/wishlists/{wishlist_id}/members")
async def list_members(
    request: Request, wishlist_id: int, user: User, repo: WishlistReadRepo
) -> list[dict[str, Any]]:
    async def action(service: Any) -> list[dict[str, Any]]:
        wl = await service.get_wishlist_by_id(wishlist_id)
        require_member(wl, user)
        return member_projection(wl)

    return await execute(request, action, repo=repo)


@router.patch("/api/wishlists/{wishlist_id}/members/{user_id}/role")
async def set_role(
    request: Request,
    wishlist_id: int,
    user_id: int,
    body: RoleInput,
    user: User,
    repo: WishlistRepo,
) -> dict[str, str]:
    async def action(service: Any) -> dict[str, str]:
        try:
            member = await service.set_member_role(
                wishlist_id, user, user_id, WishlistRole(body.role)
            )
        except PermissionDeniedError:
            logger.warning(
                "Unauthorized role change attempt by user %s on wishlist %s for member %s",
                user.telegram_id,
                wishlist_id,
                user_id,
                extra={
                    "event": "role_change_denied",
                    "wishlist_id": wishlist_id,
                    "actor_id": user.telegram_id,
                    "target_user_id": user_id,
                },
            )
            raise
        logger.info(
            "Member role updated: member %s role changed to %s on wishlist %s by user %s",
            user_id,
            member.role.value,
            wishlist_id,
            user.telegram_id,
            extra={
                "event": "member_role_updated",
                "wishlist_id": wishlist_id,
                "target_user_id": user_id,
                "new_role": member.role.value,
                "actor_id": user.telegram_id,
            },
        )
        return {"role": member.role.value}

    return await execute(request, action, repo=repo)


@router.delete("/api/wishlists/{wishlist_id}/members/{user_id}")
async def delete_member(
    request: Request, wishlist_id: int, user_id: int, user: User, repo: WishlistRepo
) -> dict[str, str]:
    async def action(service: Any) -> dict[str, str]:
        wl = await service.get_wishlist_by_id(wishlist_id)
        require_member(wl, user, manager=True)
        if wl.status != WishlistStatus.ACTIVE:
            logger.warning(
                "Member removal rejected: wishlist %s is archived",
                wishlist_id,
                extra={
                    "event": "wishlist_archived_mutation_blocked",
                    "wishlist_id": wishlist_id,
                    "user_id": user.telegram_id,
                },
            )
            raise HTTPException(status_code=409, detail="Wishlist is archived")
        target = next((m for m in wl.members if m.user_id == user_id), None)
        if target is None or target.role != WishlistRole.MEMBER or user_id == wl.owner_id:
            logger.warning(
                "Invalid member removal attempted by user %s on wishlist %s for member %s",
                user.telegram_id,
                wishlist_id,
                user_id,
                extra={
                    "event": "member_removal_denied",
                    "wishlist_id": wishlist_id,
                    "actor_id": user.telegram_id,
                    "target_user_id": user_id,
                },
            )
            raise HTTPException(status_code=404, detail="Member not found")
        await service.remove_member(wishlist_id, user, user_id)
        logger.info(
            "Member removed: user %s removed from wishlist %s by user %s",
            user_id,
            wishlist_id,
            user.telegram_id,
            extra={
                "event": "member_removed",
                "wishlist_id": wishlist_id,
                "target_user_id": user_id,
                "actor_id": user.telegram_id,
            },
        )
        return {"status": "removed"}

    return await execute(request, action, repo=repo)


@router.post("/api/wishlists/{wishlist_id}/invite/reset")
async def reset_invite(
    request: Request, wishlist_id: int, user: User, repo: WishlistRepo
) -> dict[str, str]:
    async def action(service: Any) -> dict[str, str]:
        wl = await service.get_wishlist_by_id(wishlist_id)
        require_member(wl, user, manager=True)
        if wl.status != WishlistStatus.ACTIVE:
            logger.warning(
                "Invite token reset rejected: wishlist %s is archived",
                wishlist_id,
                extra={
                    "event": "wishlist_archived_mutation_blocked",
                    "wishlist_id": wishlist_id,
                    "user_id": user.telegram_id,
                },
            )
            raise HTTPException(status_code=409, detail="Wishlist is archived")
        settings = getattr(request.app.state, "settings", None)
        ttl_seconds = getattr(settings, "invite_token_ttl_seconds", None)
        expires_in = timedelta(seconds=ttl_seconds) if ttl_seconds is not None else None
        token = await service.regenerate_invite_token(wishlist_id, user, expires_in=expires_in)
        logger.info(
            "Invite token reset for wishlist %s by user %s",
            wishlist_id,
            user.telegram_id,
            extra={
                "event": "invite_token_reset",
                "wishlist_id": wishlist_id,
                "user_id": user.telegram_id,
            },
        )
        return {"invite_token": token}

    return await execute(request, action, repo=repo)


async def find_invitation(service: RepoWishlistOps, token: str) -> Wishlist:
    """Resolve an active invite without exposing whether a token previously existed."""
    if not token or len(token) > 128:
        logger.warning(
            "Invitation lookup rejected: token empty or length exceeded",
            extra={"event": "invitation_token_malformed"},
        )
        raise HTTPException(status_code=404, detail="Invitation not found")
    wl = await service.repo.get_by_invite_token(token)
    if (
        wl is None
        or wl.status != WishlistStatus.ACTIVE
        or (wl.invite_token_expires_at and wl.invite_token_expires_at <= datetime.now(UTC))
    ):
        logger.warning(
            "Invitation lookup rejected: token not found, inactive or expired",
            extra={"event": "invitation_token_invalid_or_expired"},
        )
        raise HTTPException(status_code=404, detail="Invitation not found")
    return wl


@router.get("/api/invitations/preview")
async def preview_invite(request: Request, repo: WishlistRepo) -> dict[str, str]:
    async def action(service: Any) -> dict[str, str]:
        wl = await find_invitation(service, request.headers.get("x-invite-token", ""))
        logger.info(
            "Invitation preview accessed for wishlist %s",
            wl.id,
            extra={"event": "invitation_previewed", "wishlist_id": wl.id},
        )
        return {"name": wl.title, "access": "member"}

    return await execute(request, action, repo=repo)


@router.post("/api/invitations/accept")
async def accept_invite(request: Request, user: User, repo: WishlistRepo) -> dict[str, Any]:
    async def action(service: Any) -> dict[str, Any]:
        token = request.headers.get("x-invite-token", "")
        wl = await find_invitation(service, token)
        ctx = WishlistAccessPolicy.resolve_context(user, wl)
        if ctx.is_member:
            logger.info(
                "User %s is already a member of wishlist %s",
                user.telegram_id,
                wl.id,
                extra={
                    "event": "invitation_already_member",
                    "wishlist_id": wl.id,
                    "user_id": user.telegram_id,
                },
            )
            return {"wishlist_id": wl.id, "role": ctx.role.value if ctx.role else "member"}
        try:
            member = await service.join_by_invite(token, user)
        except (InvalidInviteTokenError, WishlistArchivedError, WishlistDeletedError):
            logger.warning(
                "Invitation join failed for user %s on wishlist %s",
                user.telegram_id,
                wl.id,
                extra={
                    "event": "invitation_join_failed",
                    "wishlist_id": wl.id,
                    "user_id": user.telegram_id,
                },
            )
            raise HTTPException(status_code=404, detail="Invitation not found") from None
        logger.info(
            "User %s accepted invitation to wishlist %s with role %s",
            user.telegram_id,
            wl.id,
            member.role.value,
            extra={
                "event": "invitation_accepted",
                "wishlist_id": wl.id,
                "user_id": user.telegram_id,
                "role": member.role.value,
            },
        )
        return {"wishlist_id": wl.id, "role": member.role.value}

    return await execute(request, action, repo=repo)
