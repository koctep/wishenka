# WISHENKA-344: Optimize Favorites Addition Lookup and Bulk Share-Access Revocation

## Research

1. **Favorites addition over-fetching (`wishenka/wishlists/repo_ops.py`, `wishenka/wishlists/repository.py`, `wishenka/wishlists/policy.py`)**:
   - `RepoWishlistOps.add_favorite` (`wishenka/wishlists/repo_ops.py:1292-1337`) currently calls `await self.repo.get_wishlist(wishlist_id)`, which hydrates the full wishlist aggregate (`wl_lists`, all `wl_members`, all `wl_items`, all `wl_reservations`, etc.).
   - However, `add_favorite` and `WishlistAccessPolicy.can_favorite` (`wishenka/wishlists/policy.py:158-172`) only need:
     - Wishlist metadata from `wl_lists`: `id`, `status`, `owner_id`, and `public_token`.
     - Whether the requesting user (`user.telegram_id`) is a member in `wl_members`.
     - Whether the requesting user has a matching `wl_share_access` grant for `(user.telegram_id, wishlist_id, wl.public_token)` (only needed if the user is not already a member).
   - `WishlistRepository` already provides all three lightweight primitives:
     - `get_wishlist_header(wishlist_id: int) -> Wishlist | None` (`wishenka/wishlists/repository.py:347-356`) — queries only `wl_lists`.
     - `list_user_memberships_by_wishlist_ids(user_id: int, wishlist_ids: Sequence[int]) -> dict[int, WishlistMember]` (`wishenka/wishlists/repository.py:391-425`) — queries only `wl_members` for `(user_id, wishlist_ids)`.
     - `has_valid_share_access(user_id: int, wishlist_id: int, public_token: str) -> bool` (`wishenka/wishlists/repository.py:1262-1273`) — queries `wl_share_access`.
   - `RepoWishlistOps.record_view` (`wishenka/wishlists/repo_ops.py:1362-1387`) already uses this exact `get_wishlist_header` + `list_user_memberships_by_wishlist_ids` + `has_valid_share_access` pattern to attach the single user's `WishlistMember` to `wl.members` before calling `WishlistAccessPolicy`.

2. **Per-grant `wl_share_access` deletion loop (`wishenka/wishlists/store.py`, `wishenka/wishlists/db_models.py`)**:
   - In `WishlistStore._flush_service` (`wishenka/wishlists/store.py:941-947`), revoked share-access grants are computed as `deleted_sa = set(snapshot.share_access.keys()) - current_sa`, where keys are `(user_id, wishlist_id)` tuples.
   - Currently `_flush_service` loops over `for uid, wid in deleted_sa:` and executes one `DELETE FROM wl_share_access WHERE user_id = :uid AND wishlist_id = :wid` statement per revoked grant.
   - `wl_share_access` (`wishenka/wishlists/db_models.py:136-150`) has composite primary key `(user_id, wishlist_id)` and secondary index `idx_wl_share_access_wishlist` on `wishlist_id`.
   - `wishenka/wishlists/store.py` already imports from `wishenka.wishlists.repository`, which provides `_chunked_unique_ids` (`_ID_BATCH_SIZE = 500`) and `_in_clause_params` (`wishenka/wishlists/repository.py:35-46`) to keep SQLite bind parameters well under the 999-parameter limit.
   - Grouping `deleted_sa` by `wishlist_id` and issuing chunked `DELETE FROM wl_share_access WHERE wishlist_id = :wid AND user_id IN (...)` statements collapses `N` per-row deletes into `ceil(N / 500)` batched `DELETE` statements per wishlist (1 statement for up to 500 revoked visitors).

3. **Test & SQL-assertion conventions (`tests/`)**:
   - Existing performance/regression tests (e.g., `tests/test_wishenka_325_history_batch_repro.py`, `tests/test_wishenka_342_user_read_hardening_repro.py`, `tests/test_cabinet_batch_and_read_tx_repro.py`) attach SQLAlchemy `before_cursor_execute` listeners to `store.engine.sync_engine` to assert executed SQL statements and query counts.
   - Per `do-testing` / `lsr-python`, all tests declare `@pytest.mark.timeout(...)` or module-level `pytestmark`.

## Implementation Plan

1. **Optimize `RepoWishlistOps.add_favorite` (`wishenka/wishlists/repo_ops.py`)**:
   - Replace `await self.repo.get_wishlist(wishlist_id)` with `await self.repo.get_wishlist_header(wishlist_id)`.
   - Keep the existing `None` / `WishlistStatus.DELETED` check (and `favorite_deleted_wishlist_denied` warning + `WishlistNotFoundError`) and `wl.owner_id == user.telegram_id` check (and `favorite_own_wishlist_denied` warning + `ValueError`).
   - Fetch only the caller's membership via `await self.repo.list_user_memberships_by_wishlist_ids(user.telegram_id, [wishlist_id])` and attach `member` (if present) to `wl.members` so `WishlistAccessPolicy.can_favorite` resolves `ctx.is_member` accurately.
   - Only query `await self.repo.has_valid_share_access(user.telegram_id, wishlist_id, wl.public_token)` when `member is None` (since `can_favorite` grants access when `ctx.is_member or has_share_access`).
   - Preserve all existing logging (`favorite_deleted_wishlist_denied`, `favorite_own_wishlist_denied`, `favorite_access_denied`), error types, and `upsert_favorite` behavior.

2. **Batch `wl_share_access` deletions in `WishlistStore._flush_service` (`wishenka/wishlists/store.py`)**:
   - Extract a small helper (e.g., `_delete_revoked_share_access(conn, deleted_sa)`) that:
     - Returns early if `not deleted_sa`.
     - Groups `(uid, wid)` pairs into `dict[int, list[int]]` keyed by `wishlist_id`.
     - For each `wid, user_ids`, iterates over `_chunked_unique_ids(user_ids)` and executes a single `DELETE FROM wl_share_access WHERE wishlist_id = :wid AND user_id IN ({placeholders})` using `_in_clause_params(chunk, "uid")`.
   - Call this helper from `_flush_service` in place of the per-row `for uid, wid in deleted_sa:` loop.

3. **Verification**:
   - Add automated tests verifying query structure/counts via `before_cursor_execute` and functional parity (eligibility, error types, selective revocation).
   - Run targeted tests and the repository check/test suite via Makefile.

**Mandatory — Failing Repro (next Step 3):**
- **Test file**: `tests/test_wishenka_344_repro.py` (with `pytestmark = pytest.mark.timeout(15)`).
- **What it asserts (desired behavior)**:
  1. `test_add_favorite_does_not_load_items_or_reservations`: Creates a wishlist with items and reservations, then calls `WishlistService(store).add_favorite(member_or_share_user, wishlist.id)` while capturing all SQL statements via SQLAlchemy `before_cursor_execute` on `store.engine.sync_engine`. Asserts that `add_favorite` succeeds and **zero** executed SQL statements reference `wl_items` or `wl_reservations` (currently fails because `get_wishlist` queries both `wl_items` and `wl_reservations`).
  2. `test_flush_service_batches_wl_share_access_deletes`: Seeds multiple `wl_share_access` grants (e.g., 5 visitors on a wishlist, plus 1 active grant on another wishlist or remaining visitor), revokes multiple grants (e.g., via `rotate_public_token` or `restore_wishlist` / `_flush_service`), and captures SQL statements via `before_cursor_execute`. Asserts that `DELETE FROM wl_share_access` is executed in **at most 1** statement per wishlist (instead of 1 per revoked user) and that only the revoked grants are deleted while unaffected grants remain intact (currently fails because `_flush_service` issues 5 separate `DELETE FROM wl_share_access` statements).
- **How to force failure without live external deps**: Uses an in-process temporary SQLite `WishlistStore` (`tmp_path / "test.db"`) and `WishlistService(store)` with no Telegram/HTTP dependencies.
- **Sequencing**: Research (done) → write red test in `tests/test_wishenka_344_repro.py` and confirm both tests fail against current code (Step 3) → implement both optimizations in `repo_ops.py` and `store.py` until green (Step 4).

## Architecture

### Module Diagram

```mermaid
flowchart LR
    Svc["WishlistService / RepoWishlistOps (repo_ops.py)"] -->|get_wishlist_header| Repo["WishlistRepository (repository.py)"]
    Svc -->|list_user_memberships_by_wishlist_ids| Repo
    Svc -->|has_valid_share_access| Repo
    Svc -->|can_favorite| Policy["WishlistAccessPolicy (policy.py)"]
    Svc -->|upsert_favorite| Repo
    Store["WishlistStore._flush_service (store.py)"] -->|_delete_revoked_share_access| DB[("SQLite wl_share_access")]
    Repo --> DB
    Store -->|_chunked_unique_ids, _in_clause_params| Repo
```

### Module Descriptions and Responsibilities

| Module | Responsibility | Change in WISHENKA-344 |
| --- | --- | --- |
| `wishenka/wishlists/repo_ops.py` (`RepoWishlistOps`) | Repository-backed wishlist operations, access checks, and logging | Update `add_favorite` to use `get_wishlist_header`, `list_user_memberships_by_wishlist_ids`, and conditional `has_valid_share_access` instead of `get_wishlist`. |
| `wishenka/wishlists/repository.py` (`WishlistRepository`) | SQLite read/write queries and chunked `IN`-clause helpers (`_chunked_unique_ids`, `_in_clause_params`) | No new methods required; existing header, membership-by-IDs, share-access, and batching helpers are reused. |
| `wishenka/wishlists/policy.py` (`WishlistAccessPolicy`) | Pure domain RBAC/eligibility checks (`can_favorite`, `resolve_context`) | Unchanged; receives lightweight `Wishlist` header with only the caller's `WishlistMember` attached. |
| `wishenka/wishlists/store.py` (`WishlistStore`) | Snapshot/diff persistence (`_flush_service`) | Replace per-row `DELETE FROM wl_share_access` loop with `_delete_revoked_share_access` batching by `wishlist_id` and 500-ID chunks. |

### Module Interaction Scheme

1. **Favorites Addition (`RepoWishlistOps.add_favorite`)**:
   - `RepoWishlistOps.add_favorite(user, wishlist_id)` → `WishlistRepository.get_wishlist_header(wishlist_id)` (1 query on `wl_lists`).
   - Validates non-null, non-deleted, non-owner.
   - `RepoWishlistOps.add_favorite` → `WishlistRepository.list_user_memberships_by_wishlist_ids(user.telegram_id, [wishlist_id])` (1 query on `wl_members` scoped to `(user_id, wishlist_id)`).
   - If not a member, `RepoWishlistOps.add_favorite` → `WishlistRepository.has_valid_share_access(user.telegram_id, wishlist_id, wl.public_token)` (1 query on `wl_share_access`).
   - Calls `WishlistAccessPolicy.can_favorite(user, wl, has_share_access=has_share)`.
   - Persists via `WishlistRepository.upsert_favorite(fav)`.

2. **Bulk Share-Access Revocation (`WishlistStore._flush_service`)**:
   - Computes `deleted_sa = set(snapshot.share_access.keys()) - set(service._share_access.keys())`.
   - Passes `deleted_sa` to `_delete_revoked_share_access(conn, deleted_sa)`.
   - Helper groups user IDs by `wishlist_id`, chunks each wishlist's user IDs with `_chunked_unique_ids` (max 500 per chunk), builds `placeholders, params = _in_clause_params(chunk, "uid")`, sets `params["wid"] = wid`, and executes `DELETE FROM wl_share_access WHERE wishlist_id = :wid AND user_id IN ({placeholders})`.

### Architectural Patterns and Justification

- **Targeted Projection / Lightweight Header Read**: Using `get_wishlist_header` + single-user membership lookup avoids hydrating `wl_items` and `wl_reservations` (O(items + reservations) → O(1)), matching the established pattern in `RepoWishlistOps.record_view` and `RepoWishlistOps.list_favorites`.
- **Bounded Batching (`_chunked_unique_ids` + `_in_clause_params`)**: Reusing the repository's 500-ID chunking helper avoids SQLite's 999 bind-parameter limit while reducing `N` round-trips to `ceil(N / 500)` statements per wishlist, leveraging the existing `(user_id, wishlist_id)` primary key and `idx_wl_share_access_wishlist` index.
- **No Policy Duplication**: Attaching the single-user `WishlistMember` to the header `Wishlist` instance lets `WishlistAccessPolicy.can_favorite` remain the single source of truth for favorite eligibility.

### Main Interfaces / APIs

- `RepoWishlistOps.add_favorite(self, user: AuthenticatedUser, wishlist_id: int) -> WishlistFavorite` — signature, return type, and exceptions (`WishlistNotFoundError`, `ValueError`) remain unchanged.
- `WishlistStore._flush_service(...)` — internal persistence interface unchanged; `_delete_revoked_share_access(conn: AsyncConnection, deleted_sa: set[tuple[int, int]]) -> None` is an internal module helper in `wishenka/wishlists/store.py`.

## Q&A

- **Q: Is a new `get_member_role` method needed on `WishlistRepository`?**
  - **A:** No. `WishlistRepository.list_user_memberships_by_wishlist_ids(user_id, [wishlist_id])` already exists, queries only `wl_members` for the specific `(user_id, wishlist_id)` pair, and returns a `WishlistMember` that integrates directly with `WishlistAccessPolicy.can_favorite`.
- **Q: Why batch `wl_share_access` deletions by `wishlist_id` + `user_id IN (...)` instead of `executemany`?**
  - **A:** Grouping by `wishlist_id` with chunked `IN` clauses issues a single SQL `DELETE` statement per 500 revoked users per wishlist, which directly reduces SQL statement executions and is straightforward to verify with `before_cursor_execute` assertions while staying within SQLite's bind-parameter limit.
