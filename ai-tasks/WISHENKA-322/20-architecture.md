# WISHENKA-322: Idempotent Wishlist Creation Architecture

## Research

- `wishenka/web/routes/wishlists.py` validates `WishlistCreateInput`, creates via
  `RepoWishlistOps`, and projects an owner response with status 201. The projection includes
  capability tokens and date values; replay must preserve the original JSON response.
- `wishenka/web/idempotency.py` already validates optional keys, hashes canonical operation,
  target, and payload values, and reconstructs stored responses. `wl_idempotency_records` has
  `(actor_id, idempotency_key)` as its primary key and stores the response and expiry. Existing
  cleanup and configured retention apply. `execute_wish_idempotent` requires an existing item or
  reservation and cannot be used unchanged for creation.
- `WishlistStore.transaction` owns one transaction on a connection whose listener issues
  `BEGIN IMMEDIATE`. The normal `WishlistRepo` dependency also acquires this writer transaction.
  Never open a second store transaction inside that dependency: the two writer connections can
  wait on each other. The dedicated creation path must have one transaction owner.
- [SQLite transaction documentation](https://www.sqlite.org/lang_transaction.html) describes
  writer serialization and the possible busy error. Taking the write transaction before looking
  up the retry record avoids a race between a lookup and creation. Existing busy-error handling
  and timeouts remain in force.
- `miniapp.js` uses `nextIdempotencyKey`, `api`, and `withPending`. The form already preserves
  values and blocks duplicate submissions during a request. The browser tests in
  `tests/test_wishlist_create_form_browser.py` exercise the actual create workflow.

## Architecture

```text
Create form -- key + validated payload --> create API -- authenticated actor --> store transaction
                                                   |                         |
                                                   |                 retry record lookup
                                                   |                  /              \\
                                                   |             replay/conflict     RepoWishlistOps
                                                   |                                   |
                                                   +---- stored response <---- list + retry record
```

### Components and interfaces

- **Form (`miniapp.js`):** keep one pending key in the lifetime of `showCreate`. Allocate it lazily
  after client validation, send it as `Idempotency-Key`, and retain it after network, 5xx, and
  other unsuccessful responses with unchanged fields. Clear it on every input change, including
  changes back to a previous value, and on successful create before navigation. Cancel/reopen and
  reload naturally create a new form/key. Preserve existing busy controls and feedback. Ensure all
  relevant value-change events clear it and that key creation is not triggered by opening the form.
- **API (`wishenka/web/routes/wishlists.py`):** authenticate and validate as today, parse the
  optional key through `parse_idempotency_key`, and compute a hash with a distinct operation name,
  authenticated actor context and all validated creation fields using JSON-safe canonical values.
  The operation name prevents cross-endpoint reuse from replaying another mutation. An absent key
  executes the normal creation semantics. Invalid keys produce the existing 400; a retained key
  with a different hash maps `IdempotencyConflictError` to HTTP 409. Do not expose request keys,
  serialized owner response, or capability tokens in logs.
- **Transaction boundary:** replace this route's `WishlistRepo` injection with access to the
  existing store and run the entire creation operation on a single `store.transaction` connection.
  Instantiate `WishlistRepository(conn)` and `RepoWishlistOps(repo)` on that connection; do not
  enter the existing transaction-scoped `WishlistRepo` dependency as well. Preserve existing
  error mapping, token-collision handling, structured logs, owner projection and configured invite
  TTL. Clear pending commit logs on rollback and emit commit logs only after commit. Translate
  SQLite busy and storage errors consistently with the existing repository dependency.
- **Idempotent creation operation:** within that transaction, query the existing record by actor
  and key before generating a wishlist. A live record with equal hash returns its stored status,
  content type and body; a different hash raises conflict. Expired records may be replaced, just
  like the existing mutation path. For a miss, invoke the normal repository-backed creation,
  build the exact 201 response once using FastAPI-compatible JSON encoding, and insert the record
  with the configured expiry on the same connection. A response-encoding or insertion failure
  propagates and rolls back list, tokens and record together. Commit before returning a response.
  Unkeyed requests use the same normal creation in the single transaction without retry lookup or
  record insertion. A small domain/store helper may own this algorithm; it must not duplicate
  business rules or start a nested transaction.
- **Replay and security:** reconstruct the stored response only after authentication and actor
  lookup. The shared table scopes a key to the actor across operation types; including the operation
  in the hash makes reuse for a different operation a 409. Persist the same owner-visible response
  as the initial 201, including date serialization and permitted tokens; no other actor may read it.
  The existing retention/cleanup policy defines the retry guarantee. Existing unauthenticated,
  invalid input, no-key and field validation contracts remain unchanged.

### Interaction

1. Validate input and authenticate; reject malformed retry keys before any mutation.
2. For a key, hash the normalized input. Enter exactly one immediate transaction and query
   `(actor_id, key)`; return replay/conflict when a live record exists.
3. Otherwise create via `RepoWishlistOps`, serialize the owner projection and, for keyed calls,
   persist status, content type, body, hash and expiry. Commit once; return the stored
   representation.
4. A simultaneous retry waits for the first writer, then observes the committed record. If the
   first transaction rolls back, the waiting request may safely create. A busy timeout can return
   the existing transient error without writing a partial result; retry remains safe.

## Implementation Plan

1. **Failing repro (Step 3):** before production edits, add bounded offline API tests under
   `tests/test_wishenka_322_repro.py` using the existing authenticated test client and a temporary
   SQLite database. Submit the same valid body twice with the same key, assert both responses are
   201 with identical owner-visible JSON and exactly one persisted list. The current route ignores
   the header and creates two lists, so this must fail on the duplication/response identity, not
   setup. Also include a browser-level lost-response retry scenario in the existing create-form
   browser tests when its harness can model a committed request whose response is dropped. Keep
   explicit per-test timeouts and bounded waits. No production changes belong to this step.
2. Implement the one-transaction server boundary and idempotent record flow; make the red checks
   green without changing the unkeyed response contract.
3. Add API checks for changed-payload 409, cross-actor isolation, concurrent same-key requests,
   expired records, malformed keys, failure between creation and record insertion rollback, and
   legacy no-key behavior. Include equivalent payload normalization and date serialization cases.
4. Add browser coverage for committed/lost response and unchanged retry, then changed fields,
   successful completion, cancellation/reopen, and pending double-submit protection. Test against
   the actual form/API path with no external network; retain existing validation and feedback.
5. Run focused API, browser and existing creation tests, static analysis and baseline-relative full
   suite. Document the contract and retention in the developer documentation.

## Q&A

- **Why one transaction owner?** Both the ordinary writable dependency and the store use an
  immediate writer transaction. Nesting the latter under the former risks a lock wait; sharing a
  single connection also makes list creation and retry persistence atomic.
- **Can two identical intentional lists be created?** Yes, with different keys or no key. The hash
  is a conflict guard for one actor/key, not a uniqueness constraint on content.
- **What if the form changes after an uncertain response?** It is a new attempt, and the earlier
  list may already exist. The new submission does not delete or change that list.
