# WISHENKA-356: Align anonymous public wishlist view verification with the giver perspective

## Research

1. **Production endpoint (`wishenka/web/routes/wishlists.py`, lines 758–790):**
   - `GET /api/public/wishlists/{token}/view` (`public_wishlist_view`) accepts `user: OptionalUser` and delegates to `service.get_wishlist_by_public_token(token, user)`.
   - It returns `{"id", "title", "description", "status", "identified": user is not None, "items": [item.model_dump(mode="json") for item in view.items]}`.
   - When `user is None`, `get_wishlist_by_public_token` projects items using `WishItemGifterViewDTO` (`wishenka/wishlists/schemas.py`, lines 57–93), which exposes aggregate availability (`available_quantity`, `is_fully_reserved`, `quantity`, `received_quantity`, `remaining_quantity`, `is_fully_received`) and caller-scoped reservation fields (`is_reserved_by_me`, `my_reserved_quantity`, `my_reservation_status`, `my_reservation_id`, `my_latest_reservation_quantity`, `my_occupying_reservation_count`), with no `reservations` list or giver identities.
2. **Existing test & commit `5df3877` (`tests/test_bot_entry_repro.py`, lines 158–194):**
   - Commit `5df3877` (`fix(auth): break the wishlist store import cycle`) resolved the pre-existing circular import in `wishenka/auth/dependencies.py` and already updated the core assertions in `test_anonymous_public_api_does_not_disclose_reservations`:
     - Removed `assert before.json() == after.json()` and the expectation that `available_quantity` / `is_fully_reserved` are absent.
     - Added assertions checking `after_body["identified"] is False`, `item["id"] == before_item["id"]`, `"reservations" not in item`, `item["is_reserved_by_me"] is False`, `item["my_reservation_id"] is None`, and `item["available_quantity"] == before_item["available_quantity"] - 1`.
     - Retained identified giver (`is_reserved_by_me is True`) and recipient (`"available_quantity" not in recipient.json()["items"][0]`) checks.
   - Running `.venv/bin/pytest tests/test_bot_entry_repro.py -k test_anonymous_public_api_does_not_disclose_reservations` currently passes (`1 passed` in 1.09s).
3. **Remaining gap:**
   - Line 161 of `tests/test_bot_entry_repro.py` still has the outdated docstring:
     `"""An unidentified recipient gets the same public response before and after reservation."""`
   - This contradicts both the current assertions and WISHENKA-356 requirements (DoD item 2: refer to the unauthenticated caller as an anonymous visitor / prospective giver rather than an "unidentified recipient").
   - Optionally, personal reservation emptiness assertions can also explicitly verify `item["my_reserved_quantity"] == 0` and `item["my_reservation_status"] is None` alongside `is_reserved_by_me is False` and `my_reservation_id is None`.

## Implementation Plan

1. **Test documentation & assertion alignment (`tests/test_bot_entry_repro.py`):**
   - Update the docstring of `test_anonymous_public_api_does_not_disclose_reservations` (line 161) to state that an anonymous visitor (prospective giver) sees updated aggregate availability after a reservation while individual reservation records and personal reservation details remain hidden/empty.
   - Verify/keep explicit assertions for:
     - `after_body["identified"] is False`
     - `item["available_quantity"] == before_item["available_quantity"] - 1`
     - `"reservations" not in item`
     - `item["is_reserved_by_me"] is False`, `item["my_reservation_id"] is None`, `item["my_reserved_quantity"] == 0`, `item["my_reservation_status"] is None`
     - Identified giver (`is_reserved_by_me is True`) and recipient (`"available_quantity" not in ...`) checks.
2. **Verification:**
   - Run `.venv/bin/pytest tests/test_bot_entry_repro.py -k test_anonymous_public_api_does_not_disclose_reservations` (and `make check` / `make test` per repository standards in Step 4/5) to confirm green execution with no production code changes.

**Mandatory — Failing Repro (next Step 3):** N/A — no behavioral change. Production behavior for `GET /api/public/wishlists/{token}/view` (`WishItemGifterViewDTO` projection for unauthenticated callers) is already implemented, and commit `5df3877` already updated the test's behavioral assertions. Only the outdated test docstring (and optional defensive empty-reservation-field assertions) remains in `tests/test_bot_entry_repro.py`.

## Architecture

No production modules or runtime interfaces are modified. The verification boundary is strictly between the HTTP test client and the existing public view endpoint:

```text
tests/test_bot_entry_repro.py (test_anonymous_public_api_does_not_disclose_reservations)
   │
   ├──► GET /api/public/wishlists/{token}/view (no auth)  ──► public_wishlist_view(user=None)
   │                                                           └─► WishItemGifterViewDTO (aggregate availability, no reservations list)
   ├──► POST /api/wishlists/{id}/items/{id}/reservations  ──► viewer reserves 1 unit
   ├──► GET /api/public/wishlists/{token}/view (no auth)  ──► available_quantity decreased by 1, personal fields empty
   ├──► GET /api/public/wishlists/{token}/view (viewer)   ──► is_reserved_by_me is True
   └──► GET /api/public/wishlists/{token}/view (owner)    ──► WishItemRecipientViewDTO (no available_quantity)
```

### Modules & Responsibilities
- **`tests/test_bot_entry_repro.py`**: End-to-end API/browser verification of public-link entry and role-based projection. Owns the docstring and assertions for `test_anonymous_public_api_does_not_disclose_reservations` (module-level `pytestmark` already enforces `pytest.mark.timeout(45)`).
- **`wishenka/web/routes/wishlists.py`** *(read-only, unchanged)*: Exposes `GET /api/public/wishlists/{token}/view` (`public_wishlist_view`), passing `OptionalUser` to `WishlistService.get_wishlist_by_public_token`.
- **`wishenka/wishlists/schemas.py`** *(read-only, unchanged)*: Defines `WishItemGifterViewDTO` used for both anonymous visitors and identified givers.

### Architectural Patterns
- **Role-based DTO projection**: Unchanged; `public_wishlist_view` delegates role projection to the domain service/repository layer.
- **Test isolation**: Uses `seed_wishlist` and `wishlist_server` fixtures with `httpx.Client` and bounded timeout (`timeout=10`, `pytest.mark.timeout(45)`).

## Q&A

- **Q: Should `test_anonymous_public_api_does_not_disclose_reservations` be renamed?**
  **A:** No. Keeping the existing node name `test_anonymous_public_api_does_not_disclose_reservations` preserves continuity with the Jira reference and still accurately describes the non-disclosure of individual reservation records; updating its docstring (and ensuring personal reservation fields are asserted empty) resolves the outdated "unidentified recipient" wording.
- **Q: Are any production code changes needed?**
  **A:** No. `GET /api/public/wishlists/{token}/view` already implements the WISHENKA-235 giver projection for unauthenticated callers.
