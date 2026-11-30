# WISHENKA-169: Technical Debt Analysis

## Shortcuts Taken

- **Hook-level unit stubs instead of subprocess integration (`tests/test_conftest_run_cleanup.py`)**: `pytest_unconfigure` and `pytest_terminal_summary` are tested directly with `_FakeConfig` (backed by a real `pytest.Stash`) and `_FakeTerminalReporter`, plus `cast(pytest.Config, config)` and direct imports of private stash keys (`_EXIT_STATUS`, `_RUN_DIRS`). This keeps the tests fast and isolated, matching existing `tests/test_conftest_*.py` conventions, at the trade-off of not exercising pytest's end-to-end hook dispatch order in a subprocess.

## Code Quality Issues

- **No new issues introduced in `tests/conftest.py` or `tests/test_conftest_run_cleanup.py`**:
  - `_NON_FAILURE_EXIT_STATUSES` (`frozenset[int]` of `pytest.ExitCode.OK` and `pytest.ExitCode.NO_TESTS_COLLECTED`) is shared cleanly between `pytest_unconfigure` and `pytest_terminal_summary`, avoiding duplicated exit-status logic or magic numbers.
  - `tests/test_conftest_run_cleanup.py` declares `pytestmark = pytest.mark.timeout(10)` at module scope (compliant with `do-testing` — no timeout-marker blocker).
  - Pre-existing minor note in `tests/conftest.py`: `pytest_terminal_summary` types `terminalreporter: Any` rather than `_pytest.terminal.TerminalReporter` to avoid depending on pytest's private module API; no change needed.

## Missing Tests

- **No blocking test gaps**: `tests/test_conftest_run_cleanup.py` covers `OK` (`0`), `NO_TESTS_COLLECTED` (`5`), `TESTS_FAILED` (`1`), missing `_EXIT_STATUS` in stash, and empty `_RUN_DIRS` for both hooks.
- **Minor non-blocking gaps**:
  - No subprocess end-to-end test invoking `pytest -k <unmatched>` to verify real `pytest_configure` → `pytest_sessionfinish` → `pytest_terminal_summary` → `pytest_unconfigure` hook ordering.
  - Other failure exit codes (`INTERRUPTED` = `2`, `INTERNAL_ERROR` = `3`, `USAGE_ERROR` = `4`) are not explicitly parametrized, though they follow the same `not in _NON_FAILURE_EXIT_STATUSES` branch as `TESTS_FAILED` (`1`).

## Performance Concerns

- None. `_NON_FAILURE_EXIT_STATUSES` is a 2-element `frozenset[int]` with O(1) membership checks, and cleaning up fast-storage run directories on `NO_TESTS_COLLECTED` reclaims shared memory immediately instead of leaking it until the next run.

## Follow-up Tasks

- None required. No blocking technical debt or pre-existing test failures were introduced or observed in the WISHENKA-169 scope.
