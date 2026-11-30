# WISHENKA-351: Lock Missing-User View History Skip Behavior

## Research

Inspection of the production and test code confirms that the missing-user view-history skip behavior is already implemented across the domain, service helper, and web route layers:

1. **Domain operation (`wishenka/wishlists/repo_ops.py`, `RepoWishlistOps.record_view`, lines 1373–1438)**:
   - Validates wishlist existence/non-deleted status and access policy (`WishlistAccessPolicy.can_view_history`).
   - Checks `await self.repo.user_exists(user.telegram_id)` (line 1410).
   - When the user row is absent from `users`, emits a `WARNING` log on logger `wishenka.wishlists` with message `"View history record skipped: user %s is not stored"` and structured `extra`:
     - `event`: `"view_history_user_missing"`
     - `wishlist_id`: `wishlist_id`
     - `user_id`: `user.telegram_id`
   - Raises `WishlistNotFoundError(f"Wishlist {wishlist_id} not found")` without calling `self.repo.record_view(entry)`, ensuring no row is inserted into `wl_view_history`.

2. **Service helper (`wishenka/wishlists/service.py`, `record_share_view_if_authenticated`, lines 400–409)**:
   - Returns immediately if `current_user is None`.
   - Calls `await service.record_view(current_user, wishlist_id)` inside `with contextlib.suppress(WishlistNotFoundError):`, preventing the missing-user refusal from interrupting share-link rendering.

3. **Web route (`wishenka/web/routes/sharing.py`, `view_public_share`, lines 43–96)**:
   - Handles `GET /share/{public_token}` with `OptionalUser` (`AuthenticatedUser | None`).
   - Loads the wishlist DTO via `service.get_wishlist_by_public_token(public_token, current_user)` (which grants share access for authenticated visitors even without a `users` row).
   - Invokes `await record_share_view_if_authenticated(service, current_user, dto.id)` (line 66) and returns `templates.TemplateResponse(..., name="share_wishlist.html")` with HTTP 200.

4. **Existing test coverage (`tests/test_wishenka_75_user_fk_cascade.py`, `test_rejects_wishlist_user_links_for_nonexistent_user`, lines 38–98)**:
   - Verifies that `service.record_view(user=ghost_user, wishlist_id=wl.id)` raises `WishlistNotFoundError` when `ghost_user` (`NONEXISTENT_USER_ID`) has no row in `users`.
   - Does **not** yet assert:
     - Emission of the `view_history_user_missing` warning log record with `wishlist_id` and `user_id`.
     - Absence of persisted rows for `NONEXISTENT_USER_ID` in `wl_view_history`.
     - End-to-end `GET /share/{public_token}` behavior for an authenticated visitor without a `users` row (HTTP 200 response, `view_history_user_missing` log event, and zero `wl_view_history` rows).

## Implementation Plan

Because the production behavior is already implemented and only automated verification is missing, all changes are confined to `tests/test_wishenka_75_user_fk_cascade.py` (following `lsr-python` and `do-testing` standards, including the existing module-level `pytestmark = pytest.mark.timeout(30)`):

1. **Strengthen `test_rejects_wishlist_user_links_for_nonexistent_user` (`tests/test_wishenka_75_user_fk_cascade.py`)**:
   - Wrap `await service.record_view(user=ghost_user, wishlist_id=wl.id)` in `caplog.at_level(logging.WARNING, logger="wishenka.wishlists")` after `caplog.clear()`.
   - Assert exactly one log record with `getattr(rec, "event", None) == "view_history_user_missing"`, `getattr(rec, "wishlist_id", None) == wl.id`, and `getattr(rec, "user_id", None) == NONEXISTENT_USER_ID`.
   - Assert `sql_rows(db, "SELECT user_id, wishlist_id FROM wl_view_history WHERE user_id = ?", (NONEXISTENT_USER_ID,)) == []`.

2. **Add end-to-end share-route test `test_share_page_returns_200_and_skips_history_for_missing_user` (`tests/test_wishenka_75_user_fk_cascade.py`)**:
   - Use `with app_env(tmp_path, "share-missing-user.db") as (client, sessions, app):` to obtain an isolated FastAPI `TestClient`, `SessionTokenService`, and temporary SQLite database.
   - Seed `OWNER` in `app.state.user_store` and create a wishlist via `WishlistService(store).create_wishlist(owner=OWNER, title="Shared List")` (while leaving `NONEXISTENT_USER_ID` absent from `users`).
   - Issue `client.get(f"/share/{wl.public_token}", headers={"Authorization": f"Bearer {sessions.create_token(NONEXISTENT_USER_ID, 'Ghost')}"})` under `caplog.at_level(logging.WARNING, logger="wishenka.wishlists")`.
   - Assert `response.status_code == 200`.
   - Assert one `view_history_user_missing` warning record with `wishlist_id == wl.id` and `user_id == NONEXISTENT_USER_ID`.
   - Assert `sql_rows(db, "SELECT user_id, wishlist_id FROM wl_view_history WHERE user_id = ?", (NONEXISTENT_USER_ID,)) == []`.

**Mandatory — Failing Repro (next Step 3):** `N/A — no behavioral change`. `RepoWishlistOps.record_view`, `record_share_view_if_authenticated`, and `GET /share/{public_token}` already implement the missing-user skip, `view_history_user_missing` warning log, and HTTP 200 share-page response; this task only adds automated test assertions to lock the existing contract.

## Architecture

No production modules or interfaces are modified. The verification architecture exercises the existing layered request and domain pipeline in isolation against a temporary SQLite WAL database:

```mermaid
flowchart LR
    Test["tests/test_wishenka_75_user_fk_cascade.py"] -->|"GET /share/{public_token} (Bearer)"| Route["wishenka.web.routes.sharing.view_public_share"]
    Test -->|"direct domain call"| Ops["RepoWishlistOps.record_view"]
    Route -->|"record_share_view_if_authenticated (suppresses WishlistNotFoundError)"| Ops
    Ops -->|"user_exists(user_id) == False"| Repo["WishlistRepository (SQLite)"]
    Ops -->|"WARNING event=view_history_user_missing"| Log["caplog (wishenka.wishlists)"]
    Route -->|"HTTP 200 HTMLResponse"| Test
    Repo -->|"0 rows in wl_view_history"| Test
```

### Modules and Responsibilities

| Module | Role in Contract | Verification Interface |
| --- | --- | --- |
| `wishenka/web/routes/sharing.py` (`view_public_share`) | Serves `GET /share/{public_token}` and invokes `record_share_view_if_authenticated` | `TestClient.get(...)` -> asserts HTTP `200` |
| `wishenka/wishlists/service.py` (`record_share_view_if_authenticated`) | Suppresses `WishlistNotFoundError` from `record_view` for authenticated share visitors | Exercised via `GET /share/{public_token}` |
| `wishenka/wishlists/repo_ops.py` (`RepoWishlistOps.record_view`) | Checks `repo.user_exists`; logs `view_history_user_missing` and raises `WishlistNotFoundError` before `repo.record_view` | `caplog` on `"wishenka.wishlists"` + `pytest.raises(WishlistNotFoundError)` |
| `wishenka/wishlists/repository.py` (`WishlistRepository`) | Queries `users` and persists `wl_view_history` | `sql_rows(db, ...)` -> asserts `[]` for `NONEXISTENT_USER_ID` |
| `tests/test_wishenka_75_user_fk_cascade.py` | Owns user-FK and missing-user persistence/skip tests using `app_env`, `open_store`, and `sql_rows` | Extended in-place; no new test harness files needed |

### Architectural Patterns & Justification

- **In-place test extension (`tests/test_wishenka_75_user_fk_cascade.py`)**: Reuses existing `app_env`, `open_store`, `sql_rows`, `make_user`, and `NONEXISTENT_USER_ID` helpers from `tests/receipt_support.py` and the FK cascade suite rather than duplicating setup in a separate test file.
- **Real SQLite + FastAPI `TestClient` integration**: Tests run against a real temporary SQLite database with `PRAGMA foreign_keys = ON` and real `SessionTokenService` bearer tokens, avoiding mocks of `RepoWishlistOps` or `WishlistRepository` so that logging, exception suppression, and DB state are verified end-to-end.

## Q&A

- **Q: Should a separate test file be created for this task?**
  **A:** No. `tests/test_wishenka_75_user_fk_cascade.py` already tests `service.record_view(user=ghost_user, wishlist_id=wl.id)` with `NONEXISTENT_USER_ID` and `app_env`/`sql_rows`; extending that file keeps all missing-user view-history skip assertions cohesive and avoids helper duplication.
- **Q: Is `GET /api/public/wishlists/{token}/view` also in scope?**
  **A:** It shares the same `record_share_view_if_authenticated` helper, while `10-requirements.md` specifically requires verifying HTTP 200 on the shared wishlist page (`GET /share/{public_token}`).
