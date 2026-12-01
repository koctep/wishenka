# WISHENKA-104: Technical Debt Analysis

## Shortcuts Taken

- **Duplicated Telegram `HapticFeedback` helper in client-side JS**: `wishenka/web/static/app.js` introduces `triggerHaptic(kind)` (`Telegram.WebApp.HapticFeedback` with `isVersionAtLeast('6.1')` guard and `try/catch`), which duplicates the existing `haptic(kind)` helper in `wishenka/web/static/wishlist.js` (lines 188–202). Because both files are standalone IIFEs without a shared JS utility module, the logic was copied into `app.js` rather than extracted into a shared module.
- **Static-only verification for JS/CSS client behavior**: `tests/test_wishenka_104_csp_oob_repro.py` verifies `triggerHaptic`, `trackQuickAddViewport`, and `--quick-add-keyboard-offset` via substring checks on `app.js` and `miniapp.css` rather than executing the JS in a browser or DOM harness.
- **Remaining OOB wrapper literals outside WISHENKA-104 scope**: `wishenka/web/routes/items_ui.py` (`Markup('<div hx-swap-oob="innerHTML:#items-list">{}</div>')`) and `wishenka/web/routes/receipts_ui.py` (`Markup('<div hx-swap-oob="innerHTML:#items-list">{}</div>')`) still build list-refresh OOB wrappers inline in Python; these were outside the `quick`/`edit`/`archive`/`restore` reset scope of WISHENKA-104.

## Code Quality Issues

- **Unthrottled `:root` style write on `visualViewport` `scroll` (`wishenka/web/static/app.js`)**: `trackQuickAddViewport()` calls `root.style.setProperty('--quick-add-keyboard-offset', ...)` on every `visualViewport` `resize` and `scroll` event without comparing against the last written value (`offset !== lastOffset`).
- **Two separate `DOMContentLoaded` listeners for `#quick-add-bar` (`wishenka/web/static/app.js`)**: `trackQuickAddClearance` and `trackQuickAddViewport` are registered separately and each independently queries `document.getElementById('quick-add-bar')`.

## Missing Tests

- **No runtime JS/DOM tests for `triggerHaptic` and `trackQuickAddViewport`**:
  - No automated test simulates `[data-qty-step]` / `[data-clear-target]` clicks with mocked `window.Telegram.WebApp.HapticFeedback` (version `< 6.1`, `>= 6.1`, and absent) to verify runtime behavior and graceful degradation.
  - No automated test simulates `window.visualViewport` `resize` / `scroll` events to verify `--quick-add-keyboard-offset` calculation and reset to `0px`.
- Note: All Python tests in `tests/test_wishenka_104_csp_oob_repro.py` declare `pytestmark = pytest.mark.timeout(30)` (compliant with `do-testing`).

## Performance Concerns

- **Redundant style invalidation on mobile scroll**: In `trackQuickAddViewport()` (`wishenka/web/static/app.js`), `visualViewport` `scroll` events can fire at 60–120 Hz while scrolling. Writing `--quick-add-keyboard-offset` to `document.documentElement.style` when the computed pixel value has not changed (e.g., `0px` during normal page scroll) triggers unnecessary CSS custom property updates on `:root`. Guarding with a `lastOffset` check eliminates redundant writes.

## Follow-up Tasks

- **Consolidate Telegram `HapticFeedback` helper**: Extract `triggerHaptic` (`wishenka/web/static/app.js`) and `haptic` (`wishenka/web/static/wishlist.js`) into a shared client-side utility so SDK version checks and error handling live in one place — Jira: [WISHENKA-383](https://pypost.atlassian.net/browse/WISHENKA-383).
- **Add runtime JS/DOM tests for `app.js` WebApp and viewport helpers**: Cover `triggerHaptic` (including `< 6.1` and missing `Telegram.WebApp`) and `trackQuickAddViewport` (`visualViewport` `resize`/`scroll` offset math) in a JS/DOM or browser test suite — Jira: [WISHENKA-385](https://pypost.atlassian.net/browse/WISHENKA-385).
- **Deduplicate `setProperty` writes in `trackQuickAddViewport()`**: Cache `lastOffset` in `wishenka/web/static/app.js` and only update `--quick-add-keyboard-offset` when the integer pixel value changes — Jira: [WISHENKA-384](https://pypost.atlassian.net/browse/WISHENKA-384).
- **Pre-existing test failures (`NON-BLOCKER — pre-existing`, tracked in `WISHENKA-372`)**:
  - `tests/test_wishenka_60_repro.py::test_purge_finished_cleans_terminal_reminder_outbox_rows`
  - `tests/test_wishenka_181_observability.py::test_retention_purge_and_cleanup_cycle_structured_logging`
