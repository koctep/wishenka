# WISHENKA-322: Technical Debt Analysis

## Shortcuts Taken

1. **Direct `wl_idempotency_records` SQL in web route (`wishenka/web/routes/wishlists.py`):**
   - `create_wishlist` queries and inserts into `wl_idempotency_records` directly using raw `sqlalchemy.text(...)` inside `work(repo)` (`wishenka/web/routes/wishlists.py:284-325`).
   - This duplicates the lookup, expiry check, `request_hash` conflict check, and `INSERT OR REPLACE` logic already implemented in `WishlistStore.execute_wish_idempotent` (`wishenka/wishlists/store.py:1281-1349`).
   - `20-architecture.md` allowed a small domain/store helper to own this algorithm; keeping it in the route was faster and avoided touching `WishlistStore` for a single endpoint, but any future repository-backed idempotent endpoint would duplicate the same SQL unless extracted.

2. **Dual `wishlist_created` log emission (service + post-commit route):**
   - `RepoWishlistOps.create_wishlist` still emits its pre-existing `wishlist_created` log inside the transaction while `create_wishlist` in `wishenka/web/routes/wishlists.py:345-358` emits post-commit `wishlist_created` and `wishlist_mutation_committed` logs. Preserved for backward compatibility with `tests/test_wishlist_create_observability.py` and `tests/test_wishlist_roles_lifecycle.py`.

## Code Quality Issues

1. **Route handler size and mixed responsibilities (`wishenka/web/routes/wishlists.py:256-370`):**
   - `create_wishlist` (~115 lines) combines HTTP header parsing/hashing, wishlist creation action, raw SQL idempotency lookup/persistence, `IdempotencyConflictError` mapping, and post-commit/replay logging. Extracting the idempotency record lookup/persistence into a `WishlistStore` helper would keep the route thin.
2. **Test timeout markers (`do-testing` check):**
   - No issues found: `tests/test_wishenka_322_repro.py` uses module-level `pytestmark = pytest.mark.timeout(30)` and `tests/test_wishlist_create_form_browser.py` uses module-level `pytestmark = [pytest.mark.timeout(45), pytest.mark.browser]`, with bounded waits on barriers, futures, and Playwright helpers.

## Missing Tests

1. **Cross-endpoint `Idempotency-Key` reuse (409 conflict):**
   - `tests/test_wishenka_322_repro.py` verifies same-endpoint changed-payload 409 and cross-actor isolation, but does not explicitly test reusing the same `Idempotency-Key` between `POST /api/wishlists` and another idempotent mutation endpoint to assert HTTP 409.
2. **Browser coverage for `409 Conflict` and cancel/reopen fresh key:**
   - `tests/test_wishlist_create_form_browser.py` covers lost-response retry and changed-form new-attempt key rotation, but does not explicitly test a `409` server response in the Mini App form or assert that cancelling and reopening `showCreate` sends a new `Idempotency-Key`.

## Performance Concerns

- **Single `BEGIN IMMEDIATE` writer lock on replay:** Every `POST /api/wishlists` (including idempotent replays) enters `store.run_repository(work)` and acquires SQLite's `BEGIN IMMEDIATE` lock before checking `wl_idempotency_records`. This is intentional per `20-architecture.md` to eliminate lookup-vs-create races, and the lookup is a primary-key point query `(actor_id, idempotency_key)` with small JSON payloads, so lock hold time is negligible under expected load.
- **Retention cleanup:** Relies on the existing periodic `wl_idempotency_records` purge (`expires_at <= :now`) and `expires_at` index.

## Follow-up Tasks

- **Extract shared repository idempotency helper in `WishlistStore`:** Factor the `wl_idempotency_records` lookup/conflict/upsert logic out of `wishenka/web/routes/wishlists.py:create_wishlist` (and align with `WishlistStore.execute_wish_idempotent` in `wishenka/wishlists/store.py`) so non-wish-item endpoints share one tested helper — Jira: [WISHENKA-374](https://pypost.atlassian.net/browse/WISHENKA-374).
- **Expand idempotency edge-case tests:** Add an API test for cross-endpoint `Idempotency-Key` reuse returning 409 and browser assertions for `409` feedback and cancel/reopen fresh-key generation — Jira: [WISHENKA-375](https://pypost.atlassian.net/browse/WISHENKA-375).
- `NON-BLOCKER — pre-existing`: `tests/test_wishenka_60_repro.py::test_purge_finished_cleans_terminal_reminder_outbox_rows` and `tests/test_wishenka_181_observability.py::test_retention_purge_and_cleanup_cycle_structured_logging` failed on baseline HEAD `2b808bc` in `reminder_outbox` (unrelated to `WISHENKA-322`) — Jira: [WISHENKA-372](https://pypost.atlassian.net/browse/WISHENKA-372).
