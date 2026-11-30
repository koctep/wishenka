# WISHENKA-353: Batch share-access checks when opening viewing history

## Research

- **`RepoWishlistOps.get_history`** ([`wishenka/wishlists/repo_ops.py`](file:///home/src/wishenka/wishlists/repo_ops.py#L1440-L1482)):
  1. Loads up to `limit` entries via `self.repo.list_view_history(user.telegram_id, limit=limit)`.
  2. If `entries` is non-empty, batch-loads `headers = await self.repo.get_wishlist_headers_by_ids(ids)` and `memberships = await self.repo.list_user_memberships_by_wishlist_ids(user.telegram_id, ids)`.
  3. Iterates over `entries`, attaches `memberships.get(wl.id)` to `wl.members`, resolves `ctx = WishlistAccessPolicy.resolve_context(user, wl)`, and when `not (ctx.is_owner or ctx.is_member)` calls `await self.repo.has_valid_share_access(user.telegram_id, wl.id, wl.public_token)` inside the loop (N+1 query pattern).
  4. Filters each entry via `WishlistAccessPolicy.can_view_history(user, wl, has_share_access=has_share)` ([`wishenka/wishlists/policy.py`](file:///home/src/wishenka/wishlists/policy.py#L175-L187)), which rejects `None` user or `WishlistStatus.DELETED` and returns `ctx.is_owner or ctx.is_member or has_share_access`.
- **`WishlistRepository` batching helpers** ([`wishenka/wishlists/repository.py`](file:///home/src/wishenka/wishlists/repository.py#L32-L45), [`L358-L428`](file:///home/src/wishenka/wishlists/repository.py#L358-L428)):
  - `_ID_BATCH_SIZE = 500`, `_chunked_unique_ids(ids)`, and `_in_clause_params(ids, prefix)` bound SQLite bind variables safely.
  - `list_user_memberships_by_wishlist_ids(user_id, wishlist_ids)` returns `dict[int, WishlistMember]`, returning `{}` immediately on empty input without issuing SQL, and logs a `wishlist_repo_batch_read` debug event.
  - `has_valid_share_access(user_id, wishlist_id, public_token)` ([`wishenka/wishlists/repository.py`](file:///home/src/wishenka/wishlists/repository.py#L1262-L1273)) checks `SELECT 1 FROM wl_share_access WHERE user_id = :uid AND wishlist_id = :wlid AND public_token = :tok` and is still used by `RepoWishlistOps.record_view` for single-wishlist checks.
- **Database schema** ([`wishenka/wishlists/db_models.py`](file:///home/src/wishenka/wishlists/db_models.py#L136-L149)):
  - `wl_share_access` has composite primary key `(user_id, wishlist_id)` and non-null `public_token`. Thus at most one row exists per `(user_id, wishlist_id)`.
- **Existing batching test pattern** ([`tests/test_wishenka_325_history_batch_repro.py`](file:///home/src/tests/test_wishenka_325_history_batch_repro.py)):
  - Uses SQLite-backed `WishlistStore` / `WishlistService` with SQLAlchemy `before_cursor_execute` event capture (`_capture_sql`) to assert exact SQL statement counts and `IN (` batching without live external dependencies.

## Implementation Plan

1. **Add batch share-access lookup to `WishlistRepository`** (`wishenka/wishlists/repository.py`):
   - Add `list_share_access_tokens_by_wishlist_ids(self, user_id: int, wishlist_ids: Sequence[int]) -> dict[int, str]`.
   - Return `{}` immediately when `wishlist_ids` is empty.
   - Use `_chunked_unique_ids` and `_in_clause_params` to query `SELECT wishlist_id, public_token FROM wl_share_access WHERE user_id = :uid AND wishlist_id IN (...)` in bounded chunks.
   - Emit the standard `wishlist_repo_batch_read` debug log (`entity="share_access"`).
   - Keep `has_valid_share_access` unchanged for single-wishlist callers such as `record_view`.
2. **Batch share-access resolution in `RepoWishlistOps.get_history`** (`wishenka/wishlists/repo_ops.py`):
   - Keep the existing `list_view_history`, `get_wishlist_headers_by_ids`, and `list_user_memberships_by_wishlist_ids` calls.
   - Pass 1: iterate `entries`, skip missing headers (`wl is None`) and deleted wishlists (`wl.status == WishlistStatus.DELETED`), attach `memberships.get(wl.id)` to `wl.members`, resolve `ctx = WishlistAccessPolicy.resolve_context(user, wl)`, and collect `wl.id` into `share_candidate_ids` only when `not (ctx.is_owner or ctx.is_member)`.
   - If `share_candidate_ids` is non-empty, call `share_tokens = await self.repo.list_share_access_tokens_by_wishlist_ids(user.telegram_id, share_candidate_ids)` once; otherwise use `{}` (zero `wl_share_access` queries).
   - Pass 2: iterate the prepared entries in original order, compute `has_share = False if (ctx.is_owner or ctx.is_member) else (share_tokens.get(wl.id) == wl.public_token)`, and append `(wl, entry.viewed_at)` when `WishlistAccessPolicy.can_view_history(user, wl, has_share_access=has_share)` is `True`.
3. **Verify**:
   - Run the new failing-repro test (red before step 2, green after), existing history/batch tests (`tests/test_wishenka_325_history_batch_repro.py`, `tests/test_history_access_control.py`), and repository quality checks.

**Mandatory — Failing Repro (next Step 3):**
- **Where it lives:** `tests/test_wishenka_353_history_share_batch_repro.py` (with `pytestmark = pytest.mark.timeout(30)`).
- **Setup (no external deps):** Local SQLite `WishlistStore` and `WishlistService` with `viewer` and `host` users. Record views for `viewer` across:
  - multiple non-member wishlists with active share-link grants (e.g., 5 wishlists),
  - 1 non-member wishlist whose `public_token` is later rotated (stale grant),
  - 1 non-member wishlist whose share access is later revoked,
  - 1 owned wishlist and 1 member wishlist,
  - 1 deleted wishlist.
- **How it forces failure before the fix:** Capture executed SQL statements via SQLAlchemy `before_cursor_execute` during `await service.get_history(viewer, limit=20)`. Assert:
  1. `wl_share_access` is queried in at most 1 batched `WHERE user_id = ? AND wishlist_id IN (` statement covering the non-deleted, non-owner, non-member candidate IDs (and 0 per-row `wishlist_id = ?` statements on `wl_share_access`). Currently `get_history` issues 1 `SELECT 1 FROM wl_share_access WHERE user_id = ? AND wishlist_id = ? AND public_token = ?` per non-owner, non-member row (7 queries), so the assertion fails red.
  2. Returned wishlist IDs and order match the active share-link, member, and owned wishlists while excluding rotated, revoked, and deleted wishlists.
  3. Empty history and owner/member-only history issue 0 `wl_share_access` statements.
- **Sequencing:** Write red test in Step 3 and confirm it fails on the `wl_share_access` query-count assertion → implement repository batch helper and `get_history` two-pass batching in Step 4 until green.

## Architecture

### Module Diagram

```mermaid
flowchart LR
    Service["WishlistService.get_history"] --> Ops["RepoWishlistOps.get_history"]
    Ops -->|"1. list_view_history(uid, limit)"| Repo["WishlistRepository"]
    Ops -->|"2. get_wishlist_headers_by_ids(ids)"| Repo
    Ops -->|"3. list_user_memberships_by_wishlist_ids(uid, ids)"| Repo
    Ops -->|"4. list_share_access_tokens_by_wishlist_ids(uid, non_member_ids)"| Repo
    Ops -->|"5. resolve_context / can_view_history"| Policy["WishlistAccessPolicy"]
    Repo -->|"SQLite IN-clause batches (chunk=500)"| DB[("wl_view_history, wl_lists, wl_members, wl_share_access")]
```

### Module Responsibilities

- **`WishlistRepository`** (`wishenka/wishlists/repository.py`): Owns chunked SQL batch reads against SQLite (`_chunked_unique_ids`, `_in_clause_params`), returning `{wishlist_id: public_token}` from `wl_share_access` for a given `user_id` and `wishlist_ids`.
- **`RepoWishlistOps`** (`wishenka/wishlists/repo_ops.py`): Orchestrates viewing-history retrieval, attaches memberships, filters out missing/deleted wishlists, identifies non-owner/non-member candidates for a single batched share-access lookup, and delegates final visibility checks to `WishlistAccessPolicy`.
- **`WishlistAccessPolicy`** (`wishenka/wishlists/policy.py`): Remains the single source of truth for `resolve_context` and `can_view_history` without any changes.

### Patterns & Justification

- **Repository Batch Read Pattern:** Mirrors `get_wishlist_headers_by_ids` and `list_user_memberships_by_wishlist_ids` in `WishlistRepository`, reusing `_chunked_unique_ids` (500-ID bound) so large `limit` values cannot exceed SQLite's bind-parameter limit.
- **Policy-Driven Candidate Filtering:** Resolving `WishlistAccessPolicy.resolve_context` before querying `wl_share_access` ensures owners, members, and deleted wishlists never trigger unnecessary `wl_share_access` reads, and an empty candidate set issues zero SQL queries.

### Interfaces

```python
# wishenka/wishlists/repository.py (WishlistRepository)
async def list_share_access_tokens_by_wishlist_ids(
    self, user_id: int, wishlist_ids: Sequence[int]
) -> dict[int, str]:
    """Return granted public_token keyed by wishlist_id for this user.

    Empty input yields an empty dict without querying. IDs are chunked with
    _chunked_unique_ids. Wishlists without a grant for this user are absent.
    """
```

## Q&A

- **Q:** Should `list_share_access_tokens_by_wishlist_ids` filter by `public_token` in SQL or return `{wishlist_id: public_token}` and compare in `RepoWishlistOps.get_history`?
  **A:** Return `{wishlist_id: public_token}` and compare `share_tokens.get(wl.id) == wl.public_token` in `RepoWishlistOps.get_history`. Because `(user_id, wishlist_id)` is the primary key of `wl_share_access`, there is at most one row per wishlist, and returning the map keeps the SQL query a simple `IN`-clause batch identical to `list_user_memberships_by_wishlist_ids`.
