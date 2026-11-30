# WISHENKA-358: Technical Debt Analysis

## Shortcuts Taken

No temporary workaround was added. The preview route uses the established read-only repository
and retains the existing authorization and response paths. Its request-scoped read transaction
still spans the remote preview fetch, as specified in the architecture.

## Code Quality Issues

No new code-quality follow-up was identified. The route changes only its repository dependency;
the concurrency test uses the existing offline origin fixture.

## Missing Tests

The changed tests cover concurrent origin arrival, cookie isolation, missing and denied access,
archived lists, and absence of item creation. The concurrency test uses a two-second bounded
rendezvous and a 15-second future timeout; the module has an explicit 30-second pytest timeout.
Real-world network latency and sustained concurrency are not measured by this offline regression.

## Performance Concerns

The read transaction remains open while metadata is fetched. Under SQLite WAL, a long-lived
reader can delay checkpoints, even though it no longer reserves the writer slot. This change
does not measure that impact; shortening the snapshot lifetime would require a separate boundary
and should be considered if production measurements show checkpoint pressure. The bounded test
rendezvous may be sensitive to exceptionally overloaded test hosts.

## Follow-up Tasks

- **NON-BLOCKER — pre-existing:** Two retention cleanup tests failed in the full suite and were
  reproduced at the WISHENKA-346 base commit
  `1cf8e3ac5891bf3e5be6690ac67128e188db71f1`:
  - `tests/test_wishenka_60_repro.py::test_purge_finished_cleans_terminal_reminder_outbox_rows`
  - `tests/test_wishenka_181_observability.py::test_retention_purge_and_cleanup_cycle_structured_logging`
  - Jira: [WISHENKA-372](https://pypost.atlassian.net/browse/WISHENKA-372)

No additional actionable follow-up was identified from this change.
