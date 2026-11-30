# WISHENKA-184: Unify Reminder Eligibility Rules and Wishlist Mutation Ownership

## Research

### 1. Reminder Live-Eligibility Duplication (`wishenka/notices/reminders.py`)
Inspection of `wishenka/notices/reminders.py` on `HEAD` shows two independent copies of live-eligibility queries and date/item validation:
- `claim_reminder` (lines 250–335):
  - For `kind == "birthday"`: queries `birthday_entries` joined with `users` (`b.id=:id AND b.revision=:revision AND b.deleted=0 AND u.telegram_id=:user`).
  - For change events (`kind not in ("list", "birthday")`): queries `wl_lists` left-joined with `wl_items`, checking `l.status IN ('active', 'archived')`, `(:item IS NULL OR i.id IS NOT NULL)`, and ownership / `wl_members` / `wl_reservations` (active/purchased or `reservation_confirmation`, recipient exclusion `ri.recipient_user_id IS NULL OR ri.recipient_user_id<>:user`, collaborative/non-owner guard `l.is_collaborative=1 OR l.owner_id<>:user`).
  - For `kind == "list"`: queries `wl_lists`, checking `l.status='active'` and ownership / `wl_members` / `wl_favorites`, then validates `utc_event_date(str(wl["event_date"])).isoformat() == row["event_date"]` (catching `ValueError`).
- `refresh_reminder` (lines 442–512):
  - For `kind == "birthday"`: repeats the exact same `birthday_entries` query.
  - For `kind == "list"` and change events: executes a unified `wl_lists` + `wl_items` SQL query covering ownership, `wl_members`, `(:kind='list' AND EXISTS (... wl_favorites ...))`, and `wl_reservations` (whose `(:item=ri.id OR (:item IS NULL AND :kind IN ('list_archived','list_restored','list_updated')))` predicate evaluates to false for `kind='list'`), followed by:
    - missing item check (`row["item_id"] is not None and result["item_id"] is None`), and
    - for `kind == "list"`, `result["status"] == "active"` and `utc_event_date(str(result["event_date"])).isoformat() == row["event_date"]`.
- No other live-eligibility queries exist in `wishenka/notices/reminders.py` (`settle_reminder` only updates `reminder_outbox`, `bot_destinations`, `notice_rate_limits`, and `receipt_delivery_fence`).

### 2. Wishlist Mutation Ownership (`wishenka/web/routes/wishlists.py`, `wishenka/wishlists/repo_ops.py`, `wishenka/wishlists/service.py`)
Inspection of the wishlist domain and transport layers on `HEAD` shows:
- `wishenka/web/routes/wishlists.py` wraps route handlers with `execute(request, action, repo=repo)` (line 92), which instantiates `RepoWishlistOps(repo)` and passes it to `action(service)`.
- `WishlistService` (`wishenka/wishlists/service.py`) forwards repository-backed methods listed in `_SHARED_REPOSITORY_METHODS` to `RepoWishlistOps` via `_repository_forward` inside `self._store.run_repository(work)`, while failing closed with `WishlistNotFoundError` when `self._store is None`.
- Currently, two mutations in `wishenka/web/routes/wishlists.py` bypass `RepoWishlistOps` and `WishlistService`:
  1. `update_wishlist` (`PATCH /api/wishlists/{wishlist_id}`, lines 463–509): loads `wl`, calls `require_member(wl, user, manager=True)`, checks `wl.status != WishlistStatus.ACTIVE`, checks `classify_stored_name(wl.title)` when `"name"` is omitted, mutates `wl` attributes and `wl.updated_at` directly, calls `await service.repo.upsert_wishlist(wl)`, and calls `await service.record_shared_event("list_updated", wl, None, user.telegram_id)`.
  2. `set_role` (`PATCH /api/wishlists/{wishlist_id}/members/{user_id}/role`, lines 866–937): loads `wl`, calls `require_member(wl, user, manager=True)`, checks `wl.owner_id != user.telegram_id or user_id == wl.owner_id`, checks `wl.status != WishlistStatus.ACTIVE`, looks up `target` in `wl.members`, mutates `target.role`, calls `await service.record_shared_event("membership_changed", wl, None, user.telegram_id)`, and calls `await service.repo.update_member_role(wishlist_id, user_id, new_role)`.
- `WishlistService` already has `update_wishlist_settings(...)` (used by snapshot/in-memory callers and existing tests such as `tests/test_wishenka_60_repro.py`), which must remain intact for zero regression. Neither `RepoWishlistOps` nor `WishlistService` exposes `update_wishlist` or `set_member_role` yet.

### 3. Existing Tests
- `tests/test_wishenka_60_repro.py` exercises reminder claiming/delivery, `PATCH /api/wishlists/{wishlist_id}`, `PATCH /api/wishlists/{wishlist_id}/members/{user_id}/role`, and `record_shared_event` end-to-end.
- `tests/test_wishlist_api.py`, `tests/test_wishlist_name_contract_api.py`, `tests/test_wishlist_management_observability.py`, `tests/test_wishlist_deleted_restore.py`, and `tests/test_wishlist_delete_api.py` cover HTTP contracts, name validation, archived guards, and observability for wishlist updates and role changes.

## Implementation Plan

1. **Consolidate reminder live-eligibility in `wishenka/notices/reminders.py`:**
   - Extract a shared async helper `_resolve_live_reminder_content(conn: AsyncConnection, row: Any) -> tuple[str, str | None] | None` that evaluates live eligibility for `"birthday"`, `"list"`, and shared change events in one place and returns `(title, item_title)` or `None` when ineligible.
   - Replace the duplicated birthday/list/change SQL queries and `utc_event_date` checks in both `claim_reminder` and `refresh_reminder` with calls to `_resolve_live_reminder_content(conn, row)`.
2. **Move wishlist update & member role change into domain operations (`wishenka/wishlists/exceptions.py`, `wishenka/wishlists/repo_ops.py`, `wishenka/wishlists/service.py`):**
   - Add `WishlistNameContractError(WishlistError)` in `wishenka/wishlists/exceptions.py` carrying `failure: NameFailure` so domain-level stored-name validation does not depend on FastAPI `HTTPException`.
   - Implement `RepoWishlistOps.update_wishlist(...)` and `RepoWishlistOps.set_member_role(...)` in `wishenka/wishlists/repo_ops.py`, owning authorization (`WishlistAccessPolicy`), active-status guards (`_ensure_wishlist_active`), stored-name contract validation, entity mutation, repository persistence (`upsert_wishlist` / `update_member_role`), `record_shared_event`, and structured domain logging.
   - Expose `WishlistService.update_wishlist(...)` and `WishlistService.set_member_role(...)` in `wishenka/wishlists/service.py` and register both in `_SHARED_REPOSITORY_METHODS` so `WishlistService(store)` forwards them via `_repository_forward` to `RepoWishlistOps` (and fails closed when `_store is None`).
3. **Thin out `wishenka/web/routes/wishlists.py`:**
   - Update `execute(...)` to map `WishlistNameContractError` to HTTP `422` using `stored_name_error_detail(exc.failure)`.
   - Refactor `update_wishlist` and `set_role` route handlers to delegate to `service.update_wishlist(...)` and `service.set_member_role(...)` and return the HTTP projections (`projection(wl, user, False)` and `{"role": member.role.value}`).
4. **Verify:**
   - Run the existing reminder, notification, and wishlist test suites (`test_wishenka_60_repro.py`, `test_wishlist_api.py`, `test_wishlist_name_contract_api.py`, `test_wishlist_management_observability.py`, `test_wishlist_roles_lifecycle.py`, etc.) and the new unit/integration tests.

**Mandatory — Failing Repro (next Step 3):**
- **Where it lives:** `tests/test_wishenka_184_repro.py` (with `@pytest.mark.timeout(...)` per `do-testing`).
- **What it asserts (desired behavior):**
  1. `wishenka.notices.reminders` exposes `_resolve_live_reminder_content` (and `claim_reminder` / `refresh_reminder` both route through it), verifying with an in-memory/SQLite `AsyncConnection` that eligible and ineligible rows (archived list for `list` kind, date mismatch, non-member, recipient-excluded reservation, deleted birthday) yield identical results from both `claim_reminder` and `refresh_reminder`.
  2. `WishlistService(store).update_wishlist(...)` and `RepoWishlistOps(repo).update_wishlist(...)` update title/description/event fields, persist via repository, emit `list_updated` shared events, enforce manager authorization and archived/stored-name guards.
  3. `WishlistService(store).set_member_role(...)` and `RepoWishlistOps(repo).set_member_role(...)` update a member's role, persist via `update_member_role`, emit `membership_changed` shared events, and enforce owner-only authorization, archived guard, and missing-member/owner-target rejections.
- **How it fails before Step 4:** On `HEAD`, `_resolve_live_reminder_content`, `WishlistService.update_wishlist`, `WishlistService.set_member_role`, `RepoWishlistOps.update_wishlist`, and `RepoWishlistOps.set_member_role` do not exist (`AttributeError` / missing symbol), so the red tests fail immediately without external dependencies.
- **Sequencing:** Write red tests in `tests/test_wishenka_184_repro.py` and confirm failure (Step 3) → implement the shared helper and domain methods and thin the routes (Step 4) → re-run until green.

## Architecture

### System Module Diagram

```mermaid
flowchart LR
    subgraph Transport["Web Transport (wishenka/web/routes/wishlists.py)"]
        PATCH_WL["PATCH /api/wishlists/{id}\nupdate_wishlist"]
        PATCH_ROLE["PATCH /api/wishlists/{id}/members/{uid}/role\nset_role"]
        EXEC["execute() error mapper"]
    end

    subgraph Domain["Wishlist Domain"]
        SVC["WishlistService\n(wishenka/wishlists/service.py)"]
        OPS["RepoWishlistOps\n(wishenka/wishlists/repo_ops.py)"]
        POLICY["WishlistAccessPolicy"]
        NAME["name_contract.classify_stored_name"]
        REPO["WishlistRepository"]
        PRODUCER["EventProducer / record_shared_event"]
    end

    subgraph Notices["Reminder Worker (wishenka/notices/reminders.py)"]
        CLAIM["claim_reminder()"]
        REFRESH["refresh_reminder()"]
        ELIG["_resolve_live_reminder_content()"]
    end

    PATCH_WL --> EXEC --> OPS
    PATCH_ROLE --> EXEC --> OPS
    SVC -- "_repository_forward" --> OPS
    OPS --> POLICY
    OPS --> NAME
    OPS --> REPO
    OPS --> PRODUCER

    CLAIM --> ELIG
    REFRESH --> ELIG
```

### Module Responsibilities

- **`wishenka/notices/reminders.py`**:
  - `_resolve_live_reminder_content(conn, row)`: Single source of truth for live reminder eligibility and content resolution across `"birthday"`, `"list"`, and shared change events. Validates entity existence, list status (`active` vs `active`/`archived`), membership/favorite/open-reservation access, recipient exclusion, and `utc_event_date` matching.
  - `claim_reminder` and `refresh_reminder`: Retain their respective outbox state-machine responsibilities (claiming/rate-limiting/marking `skipped` vs pre-delivery recheck/re-rendering) while delegating live eligibility and title lookup to `_resolve_live_reminder_content`.
- **`wishenka/wishlists/exceptions.py`**:
  - `WishlistNameContractError(WishlistError)`: Domain exception wrapping `NameFailure` when an existing stored wishlist title violates the name contract during a partial update that omits `title`/`name`.
- **`wishenka/wishlists/repo_ops.py`**:
  - `RepoWishlistOps.update_wishlist(...)`: Owns wishlist metadata updates (manager authorization, active-status check, stored-name contract check, change detection, `updated_at` timestamp, `repo.upsert_wishlist`, `record_shared_event("list_updated", ...)`, and audit logging).
  - `RepoWishlistOps.set_member_role(...)`: Owns member role changes (owner-only authorization, non-owner target check, active-status check, member lookup, `repo.update_member_role`, `record_shared_event("membership_changed", ...)`, and audit logging).
- **`wishenka/wishlists/service.py`**:
  - `WishlistService.update_wishlist(...)` and `WishlistService.set_member_role(...)`: Public domain service methods registered in `_SHARED_REPOSITORY_METHODS`, forwarding store-backed calls to `RepoWishlistOps` and failing closed when no store is configured.
- **`wishenka/web/routes/wishlists.py`**:
  - Thin FastAPI route handlers (`update_wishlist`, `set_role`) that parse/validate HTTP payloads (`WishlistInput`, `RoleInput`), call the corresponding `RepoWishlistOps` domain method via `execute(...)`, and format HTTP responses. `execute(...)` maps `WishlistNameContractError` to HTTP `422`.

### Architectural Patterns and Justification

- **Single Source of Truth / Extracted Query Helper (`reminders.py`)**: Extracting `_resolve_live_reminder_content` eliminates duplicated SQL predicates and date-parsing logic between `claim_reminder` and `refresh_reminder`, ensuring authorization or eligibility changes apply atomically to both phases.
- **Repository-Backed Domain Service (`RepoWishlistOps` + `WishlistService`)**: Following the existing `_SHARED_REPOSITORY_METHODS` / `_repository_forward` pattern in `wishenka/wishlists/service.py` keeps FastAPI routes free of domain mutations and persistence/event orchestration while making both operations available to any domain caller (`WishlistService(store)` or `RepoWishlistOps(repo)`).
- **Domain Exception Translation at Transport Boundary**: Raising `WishlistNameContractError` from the domain layer and translating it in `execute(...)` preserves clean separation between domain invariants and FastAPI HTTP responses.

### Main Interfaces

```python
# wishenka/notices/reminders.py
async def _resolve_live_reminder_content(
    conn: AsyncConnection, row: Any
) -> tuple[str, str | None] | None: ...

# wishenka/wishlists/exceptions.py
class WishlistNameContractError(WishlistError):
    def __init__(self, failure: NameFailure) -> None: ...

# wishenka/wishlists/repo_ops.py & wishenka/wishlists/service.py
async def update_wishlist(
    self,
    wishlist_id: int,
    actor: AuthenticatedUser,
    *,
    title: str | None = ...,      # or sentinel _UNSET / explicit fields_set
    description: str | None = ...,
    event_title: str | None = ...,
    event_date: datetime | None = ...,
) -> Wishlist: ...

async def set_member_role(
    self,
    wishlist_id: int,
    actor: AuthenticatedUser,
    user_id: int,
    role: WishlistRole,
) -> WishlistMember: ...
```

*(Using an internal `_UNSET` sentinel or explicit field mapping in `update_wishlist` allows partial updates to distinguish omitted fields from fields explicitly cleared to `None`, matching `body.model_dump(exclude_unset=True)`.)*

## Q&A

- **Why keep `WishlistService.update_wishlist_settings` alongside `WishlistService.update_wishlist`?**
  `update_wishlist_settings` is a `_SINGLE_WISHLIST_METHODS` snapshot method used by existing callers and tests (e.g., `tests/test_wishenka_60_repro.py`), whereas `update_wishlist` is a `_SHARED_REPOSITORY_METHODS` operation backed by `RepoWishlistOps` (used by `wishenka/web/routes/wishlists.py`). Keeping `update_wishlist_settings` preserves zero regression while giving repository-backed callers and web routes a clean domain method.
- **Does `set_member_role` preserve the existing `404` / `409` HTTP responses on `PATCH /api/wishlists/{wishlist_id}/members/{user_id}/role`?**
  Yes. Non-manager or non-owner actors and owner-target attempts raise `PermissionDeniedError`, missing members raise `WishlistNotFoundError` (both mapped to `404` by `execute`), and archived wishlists raise `WishlistArchivedError` (mapped to `409` by `execute`).
