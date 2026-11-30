# WISHENKA-346: Observability Implementation

## Logging

No new logs were added. The change filters ordinary access-controlled reads and recipient
selection; recording each filtered favorite would require extra queries and could disclose
sensitive access relationships. A missing result is an expected outcome, not an error.

Existing structured events cover the surrounding operations:

- `reminder_scan_completed` (DEBUG, `wishenka.notices.scheduler`) records aggregate list and
  birthday scan counts and created intents after the transaction commits.
- `service_notice_skipped` (DEBUG, `wishenka.wishlists.notices`) records a claim-time skip with
  the outbox ID, kind, and generic `ineligible` reason; it does not identify the particular
  failed access predicate. A refresh-time denial returns no reminder and does not emit this event.
- `reminder_scheduler_error` (ERROR, `wishenka.wishlists.notices`) reports scheduler failures
  through the existing worker error handling.
- Existing `notification_wishlist_updated` (INFO) records successful preference updates. A
  rejected access lookup produces no update event.

These events do not log share tokens or wishlist content. The generic skip reason deliberately
cannot distinguish a stale favorite from other eligibility failures.

## Metrics and Monitoring

No new metric or integration was added: the access predicate runs inside existing queries, and
there is no separate operation or outcome to measure without additional database work. Existing
scan counts, skip events, and worker error logs remain available to the configured log pipeline.
No Prometheus, Grafana, or alert configuration was changed by this task.

## Validation

The following targeted test run passed: 17 tests, including the access regression tests and
existing tests of scan aggregation, safe skip events, scheduler errors, recovery, and default
logging formatting:

```sh
td-log run test --task WISHENKA-346 -- make test PYTEST_JOBS=0 \
  PYTEST_ARGS='tests/test_service_notice_observability.py '\
' tests/test_wishenka_60_observability.py tests/test_wishenka_346_repro.py'
```

The scan and skip events do not separately count rejected favorites; investigating individual
stale records still requires authorized database inspection.
