# WISHENKA-203: Technical Debt Analysis

## Shortcuts Taken

- The deleted-lists retry re-renders only the deleted section; it does not refresh the active
  lists, which are loaded in the same `Promise.all`. This is intentional for scope.
- Retry failures show the same generic `miniapp.deleted.load_failed` text. HTTP status and
  error detail are not distinguished (for example 401 vs 500 vs network).
- After a retry, `status('')` clears the whole global status line. A message set meanwhile by
  another action on the same screen would be cleared too. Accepted.
- `renderDeletedSectionContent` sets the modifier class through `getAttribute`/`setAttribute`
  and keeps `section.remove?.()`, because the Node fake-DOM harnesses have no `classList` and
  not all of them have `remove`. In a browser `remove` always exists. The initial render never
  reaches that branch; only a retry that returns an empty list does.

## Code Quality Issues

- `miniapp.js` is a monolithic file. The new helpers (`loadDeletedWishlists`,
  `deletedWishlistCard`, `renderDeletedSectionContent`) depend on the global `homeRenderToken`
  and could move into a module.
- `homeRenderToken` is declared (`let`) below functions that read it. It works because the
  calls happen later, but the declaration order is fragile.
- `showList` and `showHistory` do not advance `homeRenderToken`, so the retry handler also
  checks `section.isConnected`. While `showList` is still loading, the home section stays
  connected and a finishing retry can clear its loading status.
- The CSS uses `#app button.deleted-retry` / `#app button.wishlist-card-restore` to win over
  generic button rules. This specificity also outranks `button:disabled`, so the disabled
  look has to be repeated for these two classes.
- The disabled colours (`#ece6e9`, `#a7979e`, `#5d5056`) are hardcoded copies of the global
  `button:disabled` rule, not shared variables.
- The restore handler lives inside `deletedWishlistCard` with inline error handling and no
  shared error helper.

## Deviations from the Architecture

Compared with `20-architecture.md`:

- `renderDeletedSection(root, result, token)` does not exist. `showHome` decides whether to
  show the section, creates it and calls `renderDeletedSectionContent`.
- `deletedErrorState(onRetry)` does not exist. The error markup is built in the `!result.ok`
  branch of `renderDeletedSectionContent`.
- `retryDeletedSection(section, token)` does not exist. The retry is an anonymous `pending`
  handler in that same branch.
- The document calls the home renderer `renderHome()`; the function is `showHome`.
- `.deleted-section` only sets the background. The dashed border and left accent come from the
  existing `.wishlist-section--deleted` rule.
- A repeated failure rebuilds the error block with a new retry button instead of keeping and
  unlocking the old one. The behaviour is the same except that keyboard focus is lost.
- The retry handler clears the global status and skips detached sections; the architecture
  does not describe either.
- The `:disabled` styles required by the architecture were missing after Step 4 and were added
  in Step 7.

The three missing functions are accepted: their logic is small and has one caller.

## Missing Tests

- No test covers a stale render, such as navigating away while a retry is in flight. Neither
  the `homeRenderToken` guard nor the `isConnected` guard is exercised.
- The load-failure browser test checks that the owned section stays intact, but does not seed
  or check collaborating and favorite lists.
- No test covers keyboard focus or screen-reader behaviour of `role="alert"`.
- Wide-screen layout of the new styles is not verified automatically. `miniapp.css` has no dark
  theme, so the "light and dark" wording of the requirements could not be checked.
- Covered during Step 7: repeated retry failure, cleared status after retry (success, empty,
  failure), rendered `retrying` and `restoring` texts, and the disabled button colours.
- All browser tests carry `pytest.mark.timeout(45)`, so there is no timeout-marker debt.

## Performance Concerns

- None significant. Retry issues one extra GET per click and is disabled while pending.
  Deleted items are rendered without pagination, which is acceptable for expected volumes.

## Follow-up Tasks

- Backend deleted-list refactoring is tracked separately in `WISHENKA-204`.
- Invalidate stale home renders in `showList`/`showHistory`, and add browser tests for
  navigating away during a retry and for collaborating and favorite lists staying visible when
  the deleted list fails to load (Low). Jira: [WISHENKA-387](https://pypost.atlassian.net/browse/WISHENKA-387)
- Keep keyboard focus on a sensible element after a retry or restore (Medium).
  Jira: [WISHENKA-386](https://pypost.atlassian.net/browse/WISHENKA-386)
- Move the deleted-section code out of `miniapp.js` into a module (Low). Jira: [WISHENKA-389](https://pypost.atlassian.net/browse/WISHENKA-389)
- Refactor the base button styles so section buttons do not need `#app` specificity or copied
  disabled colours; fix the `.deleted-wishlist-card` border colour, which
  `#app .wishlist-card` overrides (Low). Jira: [WISHENKA-388](https://pypost.atlassian.net/browse/WISHENKA-388)
- Add an app-wide dark theme. The dark half of the "light and dark" criterion is not verified;
  this is an accepted limitation (Low). Jira: [WISHENKA-390](https://pypost.atlassian.net/browse/WISHENKA-390)
- Accepted, no follow-up: generic error text for all HTTP statuses, the global status
  clearing noted above, and the inlined architecture functions.
- `make test` shows 2 failures that predate this task, tracked as `WISHENKA-372`
  (`NON-BLOCKER — pre-existing`):
  - `tests/test_wishenka_60_repro.py::test_purge_finished_cleans_terminal_reminder_outbox_rows`
  - `tests/test_wishenka_181_observability.py::test_retention_purge_and_cleanup_cycle_structured_logging`
- The Step 7 review found 5 tests in `tests/test_home_overview_ui.py` and
  `tests/test_wishlist_delete_ui.py` broken by this task (the harness has no `classList` or
  `childNodes`). They were fixed in `miniapp.js`; the tests were not changed.
