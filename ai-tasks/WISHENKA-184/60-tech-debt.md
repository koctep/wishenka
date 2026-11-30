# WISHENKA-184: Technical Debt Analysis

## Shortcuts Taken

- **Duplicated structured logs across domain and web layers (`NON-BLOCKER`, Priority: Low)**:
  - `wishenka/wishlists/repo_ops.py` (`RepoWishlistOps.update_wishlist`, `RepoWishlistOps.set_member_role`) and `wishenka/web/routes/wishlists.py` (`update_wishlist`, `set_role`) both emit `wishlist_updated`, `role_change_denied`, and `member_role_updated` for the same HTTP request (in addition to `wishlist_mutation_committed` / `wishlist_permission_denied` in `execute()`). Kept in both places to preserve existing `tests/test_wishlist_management_observability.py` assertions while ensuring non-HTTP service callers also emit domain logs.
- **Unconditional success logs on no-op mutations (`NON-BLOCKER`, Priority: Low)**:
  - `RepoWishlistOps.update_wishlist` (`wishenka/wishlists/repo_ops.py:449-458`) emits `wishlist_updated` even when no fields changed (`(wl.title, wl.description, wl.event_title, wl.event_date) == before`), and `RepoWishlistOps.set_member_role` (`wishenka/wishlists/repo_ops.py:503-516`) emits `member_role_updated` even when `target.role == role`. Shared events (`list_updated`, `membership_changed`) are already gated on actual changes.
- **Duplicated `_UNSET` sentinel (`NON-BLOCKER`, Priority: Low)**:
  - `_UNSET: Any = object()` is defined independently in `wishenka/wishlists/service.py:130` and `wishenka/wishlists/repo_ops.py` rather than sharing one module-level sentinel.

## Code Quality Issues

- **Asymmetric `title` contract validation in `RepoWishlistOps.update_wishlist` (`NON-BLOCKER`, Priority: Low)**:
  - `wishenka/wishlists/repo_ops.py:432-438` validates `classify_stored_name(wl.title)` only when `title is _UNSET`, while `title is not _UNSET` coerces `title or ""` without calling `classify_stored_name`. HTTP callers validate input via `WishlistInput`, but direct `WishlistService.update_wishlist(..., title="")` callers can store an empty title.
- **Duplicated list notification override query in `wishenka/notices/reminders.py` (`NON-BLOCKER`, Priority: Low)**:
  - `claim_reminder` (`lines 312-321`) and `refresh_reminder` (`lines 403-412`) both execute the same `wl_list_notification_settings` override lookup inline.
- **Stale Step 3 docstring in `tests/test_wishenka_184_repro.py` (`NON-BLOCKER`, Priority: Low)**:
  - `tests/test_wishenka_184_repro.py:1` still carries the Step 3 red-phase docstring `"""Failing repro tests for WISHENKA-184 (Step 3, red before Step 4)."""`.

## Missing Tests

- **Timeout marker check**: `tests/test_wishenka_184_repro.py:33` sets `pytestmark = pytest.mark.timeout(15)` (no blocker).
- **HTTP 422 `WishlistNameContractError` route integration (`NON-BLOCKER`, Priority: Low)**:
  - `test_web_wishlists_routes_delegate_mutations_to_service` verifies AST delegation of `update_wishlist` and `set_role`, but no test in `tests/test_wishenka_184_repro.py` exercises `PATCH /api/wishlists/{wishlist_id}` end-to-end returning HTTP 422 when `WishlistNameContractError` is raised.
- **No-op mutation event suppression (`NON-BLOCKER`, Priority: Low)**:
  - No explicit test verifies that `update_wishlist` with unchanged fields and `set_member_role` with `target.role == role` suppress `list_updated` and `membership_changed` outbox events.
- **`_resolve_live_reminder_content` negative branches (`NON-BLOCKER`, Priority: Low)**:
  - Missing direct tests for `kind="list"` on an `archived` wishlist, `kind="list"` with malformed `event_date` (`ValueError`), and `kind="birthday"` with `deleted=1` or mismatched `revision`.

## Performance Concerns

- **Eager `_resolve_live_reminder_content` query in `claim_reminder` (`NON-BLOCKER`, Priority: Low)**:
  - In `wishenka/notices/reminders.py:311-327`, `claim_reminder` calls `_resolve_live_reminder_content(conn, row)` before checking `not dest or setting == 0` (unlike `refresh_reminder`, which checks `enabled == 0` first). Checking `dest` and `setting` first would skip the multi-join `wl_lists` / `wl_items` / `wl_reservations` query for disabled or unroutable reminders.

## Follow-up Tasks

- **`NON-BLOCKER` (Priority: Low)** — Consolidate duplicated `wishlist_updated`, `role_change_denied`, and `member_role_updated` logs between `wishenka/wishlists/repo_ops.py` and `wishenka/web/routes/wishlists.py`, and update `tests/test_wishlist_management_observability.py` accordingly.
- **`NON-BLOCKER` (Priority: Low)** — Gate `wishlist_updated` and `member_role_updated` `INFO` logs on actual state changes in `RepoWishlistOps`, and share a single `_UNSET` sentinel across `repo_ops.py` and `service.py`.
- **`NON-BLOCKER` (Priority: Low)** — In `wishenka/notices/reminders.py`, check `dest` and `setting` before calling `_resolve_live_reminder_content` in `claim_reminder` and extract the shared `wl_list_notification_settings` override helper.
- **`NON-BLOCKER` (Priority: Low)** — Add tests for HTTP 422 `WishlistNameContractError` route handling, no-op `update_wishlist` / `set_member_role` event suppression, and `_resolve_live_reminder_content` archived-list / invalid-date / deleted-birthday edge cases; update `tests/test_wishenka_184_repro.py` module docstring.
