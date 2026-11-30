# WISHENKA-350: Shared Wishlist Action Delegation

## Research

`wishenka/wishlists/service.py` identifies shared actions in `_SHARED_REPOSITORY_METHODS`.
At class setup, `_repository_forward` wraps those public coroutine methods. With a store, the
wrapper passes work to `WishlistStore.run_repository`, which constructs `RepoWishlistOps` and
awaits its method of the same name. Without a store, it raises `WishlistNotFoundError` before
calling the repository. Invite-token expiry may be supplied by the wrapper when omitted.

`RepoWishlistOps` implements the persistent actions. Existing integration tests exercise some
individual paths, but the inventory itself has no complete delegation contract test. The Python
standard library's [AsyncMock documentation](https://docs.python.org/3/library/unittest.mock.html)
distinguishes awaiting an asynchronous callable from merely calling it; this informs the test
observation at the repository-operation boundary.

## Architecture

```text
Contract tests -> WishlistService shared method -> WishlistStore.run_repository
                        |                              |
                        | no store                     v
                        v                        RepoWishlistOps method
                 WishlistNotFoundError                |
                                                      v
                                             wishlist repository / SQLite
```

- **Contract tests** own the shared-method inventory coverage and observe operation entry and
  results; they do not replace business rules. Fixtures supply a local store and suitable arguments.
- **WishlistService** retains its public coroutine interfaces and existing wrappers. Each shared
  action must select the same-named repository operation, including existing argument handling.
- **WishlistStore** owns the repository transaction. The test uses a real store-backed service,
  without a live external service.
- **RepoWishlistOps** remains the source of persistent business rules. A spy around each real
  coroutine records its execution while allowing the original body to run. Expected domain
  exceptions may be asserted for cases with deliberately absent records; they must not substitute
  for observing the corresponding operation.

This is a regression-contract addition using the established repository and dependency-injection
patterns. No production interface, access rule, storage format, or runtime behavior changes.

## Implementation Plan

1. Add a pytest module with a bounded timeout and a case for each currently shared action. Assert
   exact equality between case names and `_SHARED_REPOSITORY_METHODS`, so an added or removed
   action forces explicit case maintenance. Assert that each named service and repository member
   exists and is a coroutine.
2. For each case, call the public method on a real store-backed service with validly bound inputs;
   spy on the corresponding real `RepoWishlistOps` method and assert it is awaited exactly once.
   Check that the operation's result or expected domain exception propagates; account explicitly
   for default invite TTL. Verify the test fails if delegation is redirected or the fail-closed
   stub is exposed. Do not let broad exception handling hide fixture or signature errors.
3. Exercise each case without a store and assert `WishlistNotFoundError` and no repository
   invocation. No network dependency is needed. Run focused tests and existing relevant tests
   through the repository Makefile workflow.

### Step 3: Failing Repro

**N/A — no behavioral change.** The desired delegation and fail-closed behavior already exist;
this task adds tests to guard them. A desired-behavior test should pass on the current code, so a
naturally red test would not demonstrate a current defect. Step 4 should demonstrate regression
sensitivity with a test-only controlled mutation (temporarily replace one service entry with its
unwrapped fail-closed stub, run the contract, and confirm the intended assertion fails), restoring
it before the normal green run. No production fix is required.

## Q&A

- **Why compare the inventory with explicit cases?** Dynamic iteration alone could miss an
  uncallable method or hide missing input coverage. Exact equality makes new shared actions visible.
- **Why spy on the real coroutine?** It demonstrates the selected implementation is entered while
  retaining its business logic; a replacement mock alone cannot demonstrate that body executes.
