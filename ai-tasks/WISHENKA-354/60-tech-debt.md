# WISHENKA-354: Technical Debt Analysis

## Shortcuts Taken

- **Resolution via prior commit without new regression test**: The issue in `tests/test_receipt_modal_browser.py::test_busy_keeps_dialog_and_chosen_quantity` (patching `receipts_ui._execute` instead of `WishlistService.record_item_fulfillment` after `Idempotency-Key` routing was added) was already resolved in commit `5df3877`. No additional code changes were introduced in `WISHENKA-354`.
- **Loose typing in the browser test monkeypatch (`tests/test_receipt_modal_browser.py:338-355`)**: `flaky` types `actor: object` and `-> object` with `# type: ignore[arg-type]` on line 352 instead of importing `AuthenticatedUser` and `WishItemRecipientViewDTO | WishItemGifterViewDTO`.

## Code Quality Issues

1. **Test-suite hygiene (timeout markers & bounded waits)**:
   - **Timeout markers**: `tests/test_receipt_modal_browser.py` declares module-level `pytestmark = [pytest.mark.timeout(45), pytest.mark.browser]` (line 44), so `test_busy_keeps_dialog_and_chosen_quantity` and all other tests in the file have explicit timeout markers. **No BLOCKER.**
   - **Bounded waits**: `_wait_until` (`timeout: float = 6.0` with `time.monotonic()` deadline) and `test_unmarked_error_neither_shows_notice_nor_reloads` (`deadline = time.monotonic() + 2.0`) use bounded waits.

2. **Unused `request` parameter in `_execute` (`wishenka/web/routes/receipts_ui.py:69-76`)**:
   - `_execute(request: Request, action: Callable[[Any], Awaitable[T]], *, repo: WishlistRepository)` accepts `request` positionally but never reads it; all five call sites (lines 241, 397, 521, 662, 774) still pass `request`.

3. **Inconsistent `wishlist_store` access (`wishenka/web/routes/receipts_ui.py:460, 501, 726, 747`)**:
   - Both `record_receipt_ui` and `_execute_receipt_mutation_ui` bind `store = request.app.state.wishlist_store`, yet inside the `if idempotency_key is not None:` branch they still access `request.app.state.wishlist_store.execute_wish_idempotent(...)` directly instead of using `store`.

4. **Duplicated idempotency & error-handling boilerplate (`wishenka/web/routes/receipts_ui.py:486-564` vs `731-805`)**:
   - `record_receipt_ui` and `_execute_receipt_mutation_ui` repeat the same `execute_wish_idempotent` / `execute_wish` + `run_repository_read` branching and the same `except InventoryBusyError / IdempotencyConflictError / WishlistError` handling (plus four separate `InventoryBusyError` -> `503, BUSY` checks at lines 254, 529, 693, 789).
   - `_execute_receipt_mutation_ui` also accepts both `action: Any` and `mutate: Any = None`, and both callers (`correct_receipt_ui` at lines 859/862 and `cancel_receipt_ui` at lines 913/916) pass `mutate` for both arguments, leaving the `else` branch (lines 783–788) unused.
   - Helper functions `_execute`, `_read_state`, `_check_receipt_entry_open`, and `_read_full_mutation_state` use `Any` for `svc` instead of `WishlistService | RepoWishlistOps`.

## Missing Tests

- **Browser-level `Idempotency-Key` preservation across 503 retry**: `tests/test_receipt_modal_browser.py::test_busy_keeps_dialog_and_chosen_quantity` verifies that two `POST .../receipt` requests are sent and the second succeeds, while `tests/test_booking_idempotency_extended.py` covers `Idempotency-Key` replay at the HTTP layer. However, `test_busy_keeps_dialog_and_chosen_quantity` does not assert that the `Idempotency-Key` header on the retry matches the first 503 attempt in the real browser flow.

## Performance Concerns

- None identified for `WISHENKA-354`. Both `get_receipt_dialog` and `record_receipt_ui` perform bounded single-item queries and short-lived transactions; on `InventoryBusyError`, `record_receipt_ui` returns `503` immediately without an extra `_effect_fragments` read.

## Follow-up Tasks

- **[NON-BLOCKER] Refactor `wishenka/web/routes/receipts_ui.py` shared mutation/error helper and typing**:
  - Remove the unused `request` parameter from `_execute`, use the local `store` variable in `execute_wish_idempotent` calls, drop the redundant `action` parameter in `_execute_receipt_mutation_ui`, unify `InventoryBusyError` mapping with `_classify`, and tighten `Any` annotations on `svc`/`mutate`. Jira: [WISHENKA-362](https://pypost.atlassian.net/browse/WISHENKA-362)
- **[NON-BLOCKER] Strengthen `test_busy_keeps_dialog_and_chosen_quantity` (`tests/test_receipt_modal_browser.py`)**:
  - Assert that both `POST .../receipt` requests in the 503-then-retry browser flow carry the same `Idempotency-Key` header, and replace `actor: object` + `# type: ignore[arg-type]` with `AuthenticatedUser`. Jira: [WISHENKA-363](https://pypost.atlassian.net/browse/WISHENKA-363)
