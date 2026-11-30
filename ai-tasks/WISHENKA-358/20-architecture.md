# WISHENKA-358: Concurrent Wish Preview Architecture

## Research

- `preview_item_input` in `wishenka/web/routes/items_ui.py` injects `WishlistRepo`, loads the
  wishlist via `_execute` and `RepoWishlistOps.get_wishlist_by_id`, checks membership and status,
  then awaits external metadata before returning. Its yielded repository transaction remains
  open through this work. The store listener starts the ordinary transaction with
  `BEGIN IMMEDIATE`, so concurrent preview requests compete for SQLite's writer slot.
- `WishlistReadRepo` in `wishenka/web/dependencies.py` already yields the same repository type
  through `WishlistStore.read_transaction`: a deferred `BEGIN`, `query_only`, rollback, and
  connection cleanup. `_execute` and the authorization path only read. Other UI routes already
  use this dependency.
- `tests/test_preview_resource_reuse.py` has a real app, a local database, and an offline fake
  origin. Its concurrent cookie test starts two threads but has no rendezvous, so it can pass
  with serialized requests. The fake origin returns a cookie for `/private`.
- SQLite documents that WAL allows readers and a writer concurrently while only one writer
  exists at a time, and that a long reader may delay checkpoints
  ([SQLite WAL](https://www.sqlite.org/wal.html)). FastAPI's yielded dependency cleanup surrounds
  the request handler; changing to a read dependency avoids the write lock but does not imply
  the read transaction ends before the network call
  ([FastAPI dependencies with yield][fastapi-yield]).

## Architecture

```text
HTTP preview request
  -> authenticated user + WishlistReadRepo
  -> _execute(RepoWishlistOps) -> get_wishlist_by_id -> member/active check
  -> input classifier -> plain-text response OR ItemPreviewService -> safe HTTP transport
  -> preview response -> read transaction cleanup
```

- **Route and authorization:** Change only the injected repository type of `preview_item_input`
  to the existing `WishlistReadRepo`. Keep `_execute`, `get_wishlist_by_id`, and
  `_ensure_member_and_active` unchanged. Unauthorized, missing, and deleted lists still map to
  404; archived lists still map to 409. These checks precede classification and remote fetching.
- **Read repository and store:** Existing dependency supplies `WishlistRepository` with a
  query-only deferred read transaction. It retains the existing read error handling, rollback,
  and connection-reset lifecycle. A read snapshot may persist during the remote request; this
  design removes the writer reservation, not the lifetime of the read transaction. No write,
  migration, new repository interface, or endpoint contract is introduced.
- **Preview service and transport:** Existing classification, rendering, fallback, SSRF checks,
  and request-isolated HTTP state remain unchanged. The endpoint does not create or alter items.
- **Regression tests:** Keep the real UI route and existing offline fake origin. The test
  synchronizes two distinct uncached URLs at the origin, before either origin response returns,
  then checks successful responses and absence of request cookies. Existing coverage continues
  to exercise plain text, permissions, preview fallback, and output.

## Implementation Plan

1. **Failing repro (Step 3):** Modify
   `tests/test_preview_resource_reuse.py::test_concurrent_responses_do_not_share_cookies` only.
   Wrap the existing patched async origin handler with a rendezvous: record each arrival, set an
   `asyncio.Event` after both distinct requests arrive, and have each await it before calling the
   existing handler. Bound the wait explicitly with `asyncio.wait_for` and retain the module's
   pytest timeout. Assert independently that both arrivals reached the barrier before any origin
   response, that both previews succeed, and that neither recorded outbound request has a cookie.
   Use two different URLs to avoid request coalescing or cache hits. The barrier timeout must
   result in an explicit assertion failure even if preview fallback catches the timeout. Ensure
   cleanup and bounded thread completion on all paths; do not depend on a live external service.
   Run this test against the unchanged route and confirm it fails because the second request
   cannot reach the fake origin before the first releases the writer slot, not due to fixture,
   import, or event-loop errors. No production fix belongs in Step 3.
2. **Development (Step 4):** Replace the preview endpoint's `WishlistRepo` dependency with
   `WishlistReadRepo`. Run the repro until green and run relevant access, preview, fallback, and
   resource-reuse tests. Confirm rejected requests do not reach the origin and the preview creates
   no items. The barrier must prove overlap, not merely two requests or status codes.
3. Run project static checks and appropriate full-suite validation. Classify any baseline
   failures under the runner's pre-existing-failure procedure.

## Q&A

- **Does this alter who may preview?** No. The existing access and status checks remain in the
  same order and use the same repository methods.
- **Why not end the read before fetching?** This task reuses the established request-scoped read
  dependency. Shortening the snapshot lifetime would require a different dependency boundary;
  the bounded goal is to stop holding a write reservation during remote I/O.
- **What proves true concurrency?** Both origin calls must reach a bounded rendezvous before
  either is released; a sequential test cannot satisfy this assertion.

[fastapi-yield]: https://fastapi.tiangolo.com/tutorial/dependencies/dependencies-with-yield/
