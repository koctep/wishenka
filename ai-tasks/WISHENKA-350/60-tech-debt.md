# WISHENKA-350: Technical Debt Analysis

## Shortcuts Taken

No temporary workaround or production behavior change was introduced. The test cases use
missing identifiers for operations that require existing records, allowing the real repository
operation and expected domain exception to be observed without constructing unrelated data.
The controlled stub replacement is limited to the test and is restored by the pytest fixture.

## Code Quality Issues

The explicit case inventory duplicates the names in `_SHARED_REPOSITORY_METHODS`. This is an
intentional maintenance trade-off: the equality assertion fails when the inventory changes,
requiring a matching test case. No additional code-quality follow-up was identified.

## Missing Tests

Each current shared action is checked for real repository entry and no-store failure, but most
individual cases exercise missing-record paths rather than a successful business operation.
Those checks establish delegation, not comprehensive domain behavior; existing domain tests
remain responsible for the individual business rules. The module declares a 30-second timeout.
No new missing test blocks this task's acceptance criteria.

## Performance Concerns

The parameterized tests use separate local databases for isolation and may add test-suite time.
They do not alter runtime behavior. No measured performance problem warrants a follow-up.

## Follow-up Tasks

- **NON-BLOCKER — pre-existing:** Two retention cleanup tests failed in the full suite and were
  reproduced at the WISHENKA-346 base commit
  `1cf8e3ac5891bf3e5be6690ac67128e188db71f1`:
  Jira: [WISHENKA-372](https://pypost.atlassian.net/browse/WISHENKA-372). The node IDs are:

```text
tests/test_wishenka_60_repro.py::test_purge_finished_cleans_terminal_reminder_outbox_rows
tests/test_wishenka_181_observability.py::test_retention_purge_and_cleanup_cycle_structured_logging
```

No other follow-up task was identified for this change.
