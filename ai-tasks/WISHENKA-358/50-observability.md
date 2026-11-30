# WISHENKA-358: Observability Implementation

## Logging Implementation

### Added Logs

No new logs were added. The change selects the existing read-only repository for authorization;
preview processing and error handling retain their existing instrumentation.

- `wishenka.web.items_ui` logs `ui_item_quick_add_preview` at INFO for plain text and URL
  previews. Structured fields include the wishlist and actor IDs, input type, domain, fallback
  status, store name, and elapsed milliseconds. The event does not include raw input or cookies.
- `wishenka.items` logs warnings for blocked routes, invalid schemes, and other preview
  failures; the route's fallback field identifies degraded preview results.
- `RequestLoggingMiddleware` records the sanitized request path, method, HTTP status, and total
  request duration at INFO, and unhandled exceptions at ERROR. Thus it includes time spent in
  access checks as well as the remote fetch. Authorization failures return 404 or 409 and appear
  as completed HTTP requests, not as `ui_item_quick_add_preview` events.

### Log Structure

The existing logs attach structured context through `extra`; their formatting depends on the
configured logging handler. Levels relevant to this path include DEBUG, INFO, WARNING, and ERROR.
The route's `duration_ms` starts after authorization, so it measures preview processing rather
than the whole request. The middleware duration covers the entire request. Existing logging
policies for identifiers and domains remain in force.

## Metrics Implementation

No new metrics were added. Existing structured HTTP status and duration fields support analysis
by the configured log pipeline; preview event counts and fallback fields can also be aggregated
where such a pipeline exists. These are log fields, not new counters or histograms. This change
does not add a metrics exporter, concurrency gauge, dashboard, or alert.

## Monitoring Integration

No monitoring integration was changed. Availability of aggregation and alerting depends on the
existing deployment configuration; this task does not verify any external monitoring system.

## Validation Results

- The Step 4 focused preview and UI suite passed, including the bounded concurrent-request test.
  Existing event and privacy checks are in `tests/test_wish_items_tma_ui.py`.
- `tests/test_preview_resource_reuse.py` checks concurrency, access denial, cookie isolation,
  and that preview does not create an item. The existing preview logging checks cover event
  fields and privacy. No logging code changed in this step, and no tests were rerun here.
- No new log fields, large payloads, or metrics were introduced. The route does not log the raw
  preview input or cookies in the `ui_item_quick_add_preview` event.

## Notes

A single request's logs do not prove that two requests overlapped. The bounded rendezvous test
provides that verification; production request timing can show latency but is not a concurrency
metric.
