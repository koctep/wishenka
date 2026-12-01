# WISHENKA-206: Technical Debt Analysis

**Blocker assessment**: no blockers found. Both changed test modules have module-level timeout
markers (`pytestmark`: 45 s browser, 30 s static). The code changes follow the approved
architecture: the eight JS literals are gone, no helper was introduced, and no application Python,
template, catalog or CSS file changed.

## Shortcuts Taken

1. **A missing attribute now gives a silent empty message (accepted).** The eight reads (seven
   attributes) in `app.js`, `receipt.js` and `wishlist.js` use `?? ''`. If `base.html` drops a `data-i18n-*`
   attribute, the user gets no explanation: the shared `#feedback` region stays hidden, the busy
   slots show empty paragraphs, the stale card becomes an empty `.item-card-unavailable`, and the
   receipt summary and list notice are blank. Nothing logs it (see `50-observability.md`).
   Accepted in `20-architecture.md`: one template renders all seven attributes unconditionally.
2. **The `i18nAttr` helper was not introduced (tracked).** Each place reads
   `document.body.getAttribute(...) ?? ''` directly, and `data-i18n-busy-error` is still read in
   two handlers of `app.js`. This belongs to
   [WISHENKA-207](https://pypost.atlassian.net/browse/WISHENKA-207). The wording recorded for that
   ticket in `ai-tasks/WISHENKA-89/60-tech-debt.md` is out of date: the reads are in `app.js`, not
   `base.html`, and the helper no longer needs a fallback parameter (`i18nAttr(name)`).

## Code Quality Issues

1. **Duplicated stale-order setup in tests (low).** `_stale_reorder` in
   `tests/test_receipt_modal_browser.py` repeats the inline setup of
   `test_stale_reorder_keeps_list_and_shows_notice`. The existing test was left unedited, as the
   architecture required.
2. **Two identical catalog keys (low).** `web.receipt.summary_many` (server-rendered initial
   summary in `partials/item_receipt_modal.html`) and `web.receipt.summary_template` (script
   rebuild, through `base.html`) have the same text in both `en` and `ru`. Editing only one would
   change the sentence the user sees after the quantity changes. This is the remaining exception to
   "one wording, one place" for these messages.
3. **Fallback texts remain in `settings.js` (low, out of scope).** `getI18n(page, key, fallback)`
   is still called with literal fallback texts (32 `text(...)` lines), so the same drift risk
   exists on the settings page. `10-requirements.md` excludes this file.
4. **The single-source guard is narrow (accepted).**
   `test_scripts_keep_no_copy_of_catalog_messages` checks only the exact `CATALOG["en"]` text of
   seven listed keys in three scripts. It would not catch a reworded or split literal, a new
   script, or a new `data-i18n-*` attribute not added to the hand-written `BODY_MESSAGE_KEYS`. It
   covers the defect fixed here; a general scanner is not worth its false positives now.

### Hardcoded Values

- `LOCALIZED_MESSAGES` in `tests/receipt_ui_support.py` repeats catalog texts on purpose, so that
  an English text in the `ru` dictionary fails the test. A wording change must update these
  expectations too. Accepted.
- No hardcoded values were added to production code.

## Missing Tests

1. **Prepare and busy texts are not verified in the browser (low).** For
   `data-i18n-prepare-error` and `data-i18n-busy-error`, no browser test asserts the visible `en`
   or `ru` text. Existing checks cover attribute presence (`tests/test_ssr_i18n_repro.py`), that
   the prepare slot becomes visible (`tests/test_giver_csrf_repro_browser.py`) and a static check
   of the `503` branch (`tests/test_reservations_cabinet_ui.py`). `10-requirements.md` did not
   require new browser checks for `app.js` messages.
2. **No missing-attribute tests for the three `app.js` messages (accepted).** The four
   `test_missing_*` tests cover `receipt.js` and `wishlist.js`. For `app.js`, only the static
   no-copy test guards the change. Its reads are the same one-line expression.

The request-failure text is already checked in both languages by
`tests/test_cross_screen_comfort_browser.py::test_htmx_network_failure_is_announced`.

## Performance Concerns

None. The change removes string literals and adds no requests, listeners or DOM queries on a hot
path. The new browser tests (12 cases) add to the suite run time; this was not measured separately.

## Follow-up Tasks

| Priority | Blocker | Item | Ticket |
| -------- | ------- | ---- | ------ |
| Low | No | Remove the literal fallback texts from `settings.js` | [WISHENKA-392][t392] |
| Low | No | Merge `summary_many` and `summary_template`, or test that they stay equal | [WISHENKA-393][t393] |
| Low | No | Add `en`/`ru` browser checks for the prepare and busy texts | [WISHENKA-394][t394] |
| Low | No | Reuse `_stale_reorder` in the older stale-reorder test | Noted in [WISHENKA-394][t394] |
| Low | No | `i18nAttr(name)` helper in `app.js`, see Shortcuts Taken, item 2 | [WISHENKA-207][t207] |
| Accepted | No | Silent empty message when an attribute is missing | Not needed |
| Accepted | No | Narrow single-source static guard | Not needed |
| Accepted | No | No missing-attribute tests for `app.js` messages | Not needed |

[t207]: https://pypost.atlassian.net/browse/WISHENKA-207
[t392]: https://pypost.atlassian.net/browse/WISHENKA-392
[t393]: https://pypost.atlassian.net/browse/WISHENKA-393
[t394]: https://pypost.atlassian.net/browse/WISHENKA-394

### Test Failures Seen During the Run

- `NON-BLOCKER — pre-existing`
  ([WISHENKA-372](https://pypost.atlassian.net/browse/WISHENKA-372)):
  - `tests/test_wishenka_60_repro.py::test_purge_finished_cleans_terminal_reminder_outbox_rows`
  - `tests/test_wishenka_181_observability.py::test_retention_purge_and_cleanup_cycle_structured_logging`
- `NON-BLOCKER — flaky`, already filed
  ([WISHENKA-391](https://pypost.atlassian.net/browse/WISHENKA-391)):
  - `tests/test_personal_settings_browser.py::test_locale_selection_persists_after_reload`
    (failed once in the first Step 4 run; did not fail in the later runs recorded in the roadmap)

### Documentation (Step 8 of This Task)

Not a separate follow-up; it is already planned for Step 8:

- Remove the mentions of an English fallback in `doc/dev/miniapp.md`, `doc/dev/gift-receipt.md`
  and `doc/dev/reservations.md`.
- State the "no fallback copies in JS" rule in `doc/dev/i18n.md`.

No user documentation change applies: with the attributes rendered, users see the same messages.
