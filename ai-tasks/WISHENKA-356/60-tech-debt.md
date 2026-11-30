# WISHENKA-356: Technical Debt Analysis

## Shortcuts Taken

None. No production code was modified, and the change in `tests/test_bot_entry_repro.py` directly aligns the docstring and personal-reservation assertions (`my_reserved_quantity == 0`, `my_reservation_status is None`) with the established `GET /api/public/wishlists/{token}/view` giver-projection contract without workarounds or skipped checks.

## Code Quality Issues

No blocking code quality issues in the WISHENKA-356 diff. Two minor pre-existing test-hygiene items exist in `tests/test_bot_entry_repro.py`:

- **Repeated local `import httpx`:** Six test functions (including `test_anonymous_public_api_does_not_disclose_reservations`) import `httpx` inside the function body rather than at module level.
- **Module-wide `browser` marker:** `pytestmark = [pytest.mark.timeout(45), pytest.mark.browser]` applies `pytest.mark.browser` to `test_anonymous_public_api_does_not_disclose_reservations` and `test_revoked_capability_cannot_create_a_reservation`, even though both are pure HTTP API tests using `httpx.Client` without `chromium_browser` (they still depend on the `wishlist_server` fixture).

## Missing Tests

- **Timeout marker audit:** Passed — `tests/test_bot_entry_repro.py` sets `pytestmark = [pytest.mark.timeout(45), pytest.mark.browser]` at module level (with `@pytest.mark.timeout(90)` on `test_unavailable_link_recovery_is_indistinguishable`), so all 10 tests in the module have explicit timeout markers.
- **Contract coverage:** `test_anonymous_public_api_does_not_disclose_reservations` verifies `identified is False`, `available_quantity` decrement, `"reservations" not in item`, `is_reserved_by_me is False`, `my_reservation_id is None`, `my_reserved_quantity == 0`, and `my_reservation_status is None`, plus identified-giver and recipient isolation. No missing test scenarios remain for WISHENKA-356.

## Performance Concerns

None. The added assertions inspect already-parsed JSON fields from the existing `GET /api/public/wishlists/{token}/view` response and add negligible overhead.

## Follow-up Tasks

None required (no blocking technical debt or pre-existing test failures encountered during the run).
