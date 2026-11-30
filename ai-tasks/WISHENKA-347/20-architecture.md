# WISHENKA-347: Add direct WishlistService unit tests for viewing history

## Research

1. **Production service boundary (`wishenka/wishlists/service.py`, `wishenka/wishlists/repo_ops.py`)**:
   - `WishlistService.record_view(user: AuthenticatedUser, wishlist_id: int) -> ViewHistoryEntry`, `WishlistService.get_history(user: AuthenticatedUser, limit: int = 20) -> list[tuple[Wishlist, datetime]]`, and `WishlistService.remove_member(wishlist_id: int, actor: AuthenticatedUser, user_id: int) -> None` are decorated at import time via `_repository_forward` (or `_read_repository_forward` for read-only operations).
   - When `self._store is None` (e.g., `WishlistService.in_memory()`), all three methods fail closed by raising `WishlistNotFoundError` with `"Wishlist action requires the repository path"`.
   - When `self._store` is configured (`WishlistService(store=store)`), calls are forwarded to `RepoWishlistOps` inside `WishlistStore.run_repository(...)` / `WishlistStore.run_repository_read(...)`:
     - `RepoWishlistOps.record_view`: checks that the wishlist exists and is not `WishlistStatus.DELETED`, loads user memberships and `has_valid_share_access`, enforces `WishlistAccessPolicy.can_view_history`, verifies `repo.user_exists(user.telegram_id)`, and persists a `ViewHistoryEntry`. Unauthorized or deleted wishlists raise `WishlistNotFoundError`.
     - `RepoWishlistOps.get_history`: loads `list_view_history(user.telegram_id, limit=limit)`, fetches headers (`get_wishlist_headers_by_ids`) and memberships, and filters entries through `WishlistAccessPolicy.can_view_history` (checking `has_valid_share_access` when the user is neither owner nor member). Returns `list[tuple[Wishlist, datetime]]` in recency order.
     - `RepoWishlistOps.remove_member`: removes the member row, revokes favorites and viewing history via `delete_history_if_no_share_access(user_id, wl.id, wl.public_token)`, and preserves viewing history if an active share-link grant still exists for `wl.public_token`.
   - Share-link access can be granted at the service boundary via `WishlistService.get_wishlist_by_public_token(public_token, current_user=viewer)`.
2. **Test harness & fixtures (`wishenka/wishlists/store.py`, `tests/receipt_support.py`, `tests/test_history_access_control.py`)**:
   - `WishlistStore(database_url)` supports SQLite WAL files and `:memory:` (backed by an isolated temporary file so Alembic sync migrations and `aiosqlite` async connections share state).
   - `tests/receipt_support.py` provides `open_service(path: Path, *actors: AuthenticatedUser)` (already imported in `tests/test_history_access_control.py`), which initializes `WishlistStore`, runs Alembic migrations to head, upserts actors in `UserStore`, yields `WishlistService(store=store)`, and disposes resources on exit.
   - `tests/test_history_access_control.py` currently has module-level `pytestmark = pytest.mark.timeout(30)` and tests viewing history primarily via `TestClient` HTTP routes (`/api/history`, `/api/public/wishlists/{token}/view`, `/share/{token}`), plus `transfer_ownership` and observability rollback tests.

## Implementation Plan

Add direct `WishlistService` unit tests at the end of `tests/test_history_access_control.py` without modifying any production code or existing HTTP route / `transfer_ownership` / observability tests:

1. **Test isolation & fixture usage**:
   - Reuse `open_service(tmp_path / "<case>.db", ...)` from `tests/receipt_support.py` with `asyncio.run(...)` for store-backed `WishlistService` tests, and `WishlistService.in_memory()` for repository-required fail-closed checks.
   - Keep module-level `pytestmark = pytest.mark.timeout(30)` in place so all new tests inherit the bounded timeout.
2. **Coverage groups to add in `tests/test_history_access_control.py`**:
   - `WishlistService.record_view`:
     - Succeeds and returns `ViewHistoryEntry` for owner, collaborator member, and authenticated user with active share-link access (granted via `get_wishlist_by_public_token`).
     - Fails closed with `WishlistNotFoundError` for an unauthorized stranger, for a deleted wishlist (`delete_wishlist`), and when called on `WishlistService.in_memory()` (`_store is None`).
   - `WishlistService.get_history`:
     - Returns `(Wishlist, datetime)` tuples for authorized users (owner, member, active share-link viewer) in recency order.
     - Excludes deleted wishlists and unauthorized entries (including a pre-existing `wl_view_history` row inserted directly via `sqlite3` for a stranger).
     - Respects the `limit` parameter when multiple wishlists have been viewed.
     - Fails closed with `WishlistNotFoundError` on `WishlistService.in_memory()`.
   - `WishlistService.remove_member`:
     - Revokes viewing history when removing a collaborator without active share-link access, and subsequent `record_view` raises `WishlistNotFoundError`.
     - Preserves viewing history when removing a collaborator who holds active share-link access.
3. **Verification**:
   - Run targeted tests via `make test PYTEST_ARGS="tests/test_history_access_control.py"` and confirm all existing and new tests pass.

**Mandatory — Failing Repro (next Step 3):** `N/A — no behavioral change`. This task adds direct unit test coverage for already-implemented and working `WishlistService` viewing history behavior (`record_view`, `get_history`, `remove_member`); there is no production bug or missing runtime behavior to reproduce with a red test before Step 4.

## Architecture

No production architecture changes are introduced. The test suite adds a direct domain-service test layer alongside the existing HTTP adapter tests in `tests/test_history_access_control.py`:

```
tests/test_history_access_control.py
  ├── Existing HTTP & Rollback Tests (TestClient -> FastAPI routes -> WishlistService)
  └── New Direct Service Unit Tests (pytest -> open_service / WishlistService.in_memory)
        ├── WishlistService.record_view       ──▶ WishlistStore ──▶ RepoWishlistOps.record_view
        ├── WishlistService.get_history       ──▶ WishlistStore ──▶ RepoWishlistOps.get_history
        ├── WishlistService.remove_member     ──▶ WishlistStore ──▶ RepoWishlistOps.remove_member
        └── WishlistService.in_memory()       ──▶ fail-closed WishlistNotFoundError
```

### Module Responsibilities & Interfaces

- **`tests/test_history_access_control.py`** (test module): Hosts direct `WishlistService` unit tests using `AuthenticatedUser`, `WishlistRole`, `WishlistNotFoundError`, `open_service`, and `WishlistService.in_memory()`.
- **`tests/receipt_support.py`** (`open_service` helper): Provides an isolated, migrated SQLite-backed `WishlistService(store=store)` with pre-seeded `UserStore` actors, avoiding FastAPI `TestClient` overhead for service-level tests.
- **`wishenka/wishlists/service.py`** (`WishlistService`, read-only reference): Exposes the async domain boundary (`record_view`, `get_history`, `remove_member`, `get_wishlist_by_public_token`, `create_wishlist`, `add_member`, `delete_wishlist`).

### Architectural Patterns & Justification

- **Boundary isolation via `open_service`**: Testing `WishlistService` directly against a real migrated SQLite `WishlistStore` verifies the actual `_repository_forward` / `_read_repository_forward` + `RepoWishlistOps` + `WishlistAccessPolicy` + SQLite persistence path without HTTP/FastAPI coupling or brittle repository mocks.
- **Explicit fail-closed verification via `WishlistService.in_memory()`**: Exercises the `_store is None` guard directly to ensure `record_view`, `get_history`, and `remove_member` never silently succeed in memory.

## Q&A

- **Q**: Should existing HTTP route tests in `tests/test_history_access_control.py` be replaced by the new unit tests?
  - **A**: No. Existing route, migration, observability, and `transfer_ownership` tests remain untouched; the new tests complement them at the domain service boundary.
- **Q**: Why is Step 3 (`td-25-failing-repro`) marked N/A?
  - **A**: Because `record_view`, `get_history`, and `remove_member` already implement the required behavior in production; no runtime behavioral change or bug fix is part of `WISHENKA-347`.
