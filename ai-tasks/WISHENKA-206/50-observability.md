# WISHENKA-206: Observability Implementation

## Decision

No code change: no new logs or metrics.

The task removes duplicate English literals from `app.js`, `receipt.js` and `wishlist.js`. It adds
no operation, request, server path or error branch. The one behaviour change is that a missing
`data-i18n-*` attribute on `<body>` now yields empty text instead of an English sentence.

### Why a missing attribute does not need a log

- `wishenka/web/templates/base.html` renders all seven attributes unconditionally, and it is the
  only template that loads the three scripts. A missing attribute is a template defect, not a
  runtime condition that depends on data or environment.
- A missing catalog key does not produce an empty attribute. `t()` falls back to English, or to the
  key itself, and already logs a `WARNING` (see below).
- The web scripts have no channel that delivers browser logs to the server. A `console.warn` would
  stay in the user's webview and would not reach production monitoring.
- `tests/test_receipt_static_script.py` forbids `console.` in `receipt.js`.
- The four `test_missing_*` browser tests assert a clean console, so a warning would change the
  behaviour fixed at Step 3.
- A client log endpoint would be a new subsystem, outside the scope of this task.

## Logging Implementation

### Added Logs

None at any level.

### Existing Logs Relied On

- **WARNING**: `wishenka/i18n/catalog.py`, `t()`, logger `wishenka.i18n`, event
  `i18n_missing_translation_key` with `i18n_key`, `locale` and `fallback_locale`. It covers the
  server-side rendering of the `<body>` attributes.

### Log Structure

Unchanged.

## Metrics Implementation (if applicable)

Not applicable. The change has no performance, business or system health dimension.

## Monitoring Integration

Not applicable: no new Prometheus metrics, dashboards, alerting rules or log aggregation.

## Validation Results

- Targeted run of `tests/test_i18n_unit.py`, `tests/test_receipt_modal_browser.py`,
  `tests/test_receipt_static_script.py` and `tests/test_ssr_i18n_repro.py`: 79 passed.
- The run includes the missing-key logging test (`test_t_fallbacks_and_missing_key_logging`), the
  RU/EN catalog parity test and the `test_missing_*` browser tests with their clean-console checks.
- The full suite was not rerun, because this step changes no code or tests.

## Notes

- Accepted trade-off: if a template defect drops an attribute, the message slot stays empty and
  nothing records it. Detection relies on tests, not on production logs.
- The guard against such a defect is the test suite: `en`/`ru` browser tests for the receipt and
  stale-state texts, `tests/test_cross_screen_comfort_browser.py` for the request failure text, and
  `tests/test_ssr_i18n_repro.py` for the presence of the prepare and busy attributes.
