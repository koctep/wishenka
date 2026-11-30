# WISHENKA-169: Pytest со статусом 5 (ничего не выбрано) оставляет каталог и печатает ложное «kept for diagnosis»

## Research

Inspection of [`tests/conftest.py`](../../tests/conftest.py#L59-L122) and [`tests/test_conftest_open_page.py`](../../tests/test_conftest_open_page.py) on `HEAD` shows:

1. **Run directory lifecycle (`tests/conftest.py`):**
   - `_RUN_DIRS: pytest.StashKey[list[Path]]` stores `[plan.basetemp, plan.tmpdir]` on `config.stash` in `pytest_configure` (controller only, when `xdist_support.plan_storage` selects fast storage and `--basetemp` is not explicitly set).
   - `_EXIT_STATUS: pytest.StashKey[int]` stores `int(exitstatus)` on `session.config.stash` in `pytest_sessionfinish`.
   - `pytest_unconfigure(config)` checks `config.stash.get(_EXIT_STATUS, 1) == 0`; only when the exit status is strictly `0` does it delete `directories` via `shutil.rmtree(directory, ignore_errors=True)`.
   - `pytest_terminal_summary(terminalreporter, exitstatus, config)` checks `if directories and exitstatus != 0:` and emits `"test files kept for diagnosis: <dir> (the next run removes it once this process is gone)"`.
2. **Pytest exit codes:**
   - `pytest.ExitCode` (`IntEnum`) defines `OK = 0`, `TESTS_FAILED = 1`, `INTERRUPTED = 2`, `INTERNAL_ERROR = 3`, `USAGE_ERROR = 4`, `NO_TESTS_COLLECTED = 5`.
   - When pytest is invoked with a filter or target that matches zero tests (`-k nonexistent`, unmatched `-m`, etc.), pytest finishes with exit code `5` (`NO_TESTS_COLLECTED`) without any test failures.
3. **Existing test conventions:**
   - Unit tests for `tests/conftest.py` helpers live in `tests/test_conftest_*.py` (see `tests/test_conftest_open_page.py`), declare `pytestmark = pytest.mark.timeout(10)` per `do-testing`, and use lightweight in-memory stubs rather than spawning subprocesses when testing hook logic directly.

## Implementation Plan

1. **Single source of truth for non-failure exit statuses (`tests/conftest.py`):**
   - Define `_NON_FAILURE_EXIT_STATUSES: frozenset[int] = frozenset({int(pytest.ExitCode.OK), int(pytest.ExitCode.NO_TESTS_COLLECTED)})`.
   - Update `pytest_unconfigure` to clean up `directories` when `config.stash.get(_EXIT_STATUS, int(pytest.ExitCode.TESTS_FAILED)) in _NON_FAILURE_EXIT_STATUSES`.
   - Update `pytest_terminal_summary` to emit the `"test files kept for diagnosis: ..."` notice only when `directories and int(exitstatus) not in _NON_FAILURE_EXIT_STATUSES`.
2. **Automated unit tests (`tests/test_conftest_run_cleanup.py`):**
   - Test `pytest_unconfigure` and `pytest_terminal_summary` across exit statuses `0` (`OK`), `5` (`NO_TESTS_COLLECTED`), and `1` (`TESTS_FAILED`), plus edge cases (missing `_EXIT_STATUS` in stash defaults to preserving dirs; empty `_RUN_DIRS` is a no-op).

**Mandatory — Failing Repro (next Step 3):**
- **Where:** `tests/test_conftest_run_cleanup.py` (with `pytestmark = pytest.mark.timeout(10)`).
- **What it asserts:**
  - For `exitstatus = pytest.ExitCode.NO_TESTS_COLLECTED` (`5`): `pytest_unconfigure` removes all directories in `config.stash[_RUN_DIRS]`, and `pytest_terminal_summary` does not write `"test files kept for diagnosis"`.
  - For `exitstatus = pytest.ExitCode.OK` (`0`): directories are removed and no diagnosis message is written.
  - For `exitstatus = pytest.ExitCode.TESTS_FAILED` (`1`): directories are preserved and `"test files kept for diagnosis: ..."` is written.
- **How to force failure without external deps:** Call `pytest_unconfigure(fake_config)` and `pytest_terminal_summary(fake_reporter, exitstatus, fake_config)` directly using `tmp_path` directories and a real `pytest.Stash()` on `fake_config` (plus a `SimpleNamespace` / stub `TerminalReporter` capturing `write_line`). On current `HEAD`, the `NO_TESTS_COLLECTED` (`5`) cases fail immediately because `pytest_unconfigure` leaves the temp directories intact and `pytest_terminal_summary` prints the diagnosis line.
- **Sequencing:** research (Step 2) → write red test in `tests/test_conftest_run_cleanup.py` and verify `NO_TESTS_COLLECTED` fails (Step 3) → apply `_NON_FAILURE_EXIT_STATUSES` in `tests/conftest.py` and run tests until green (Step 4).

## Architecture

### Module Diagram

```
pytest_configure(config)
   │  stores [basetemp, tmpdir] in config.stash[_RUN_DIRS]
   ▼
pytest_sessionfinish(session, exitstatus)
   │  stores int(exitstatus) in session.config.stash[_EXIT_STATUS]
   ▼
┌──────────────────────────────────────────────────────────────────────┐
│  _NON_FAILURE_EXIT_STATUSES = {OK (0), NO_TESTS_COLLECTED (5)}       │
├──────────────────────────────────┬───────────────────────────────────┤
│ pytest_terminal_summary(...)     │ pytest_unconfigure(config)        │
│ if dirs and int(exitstatus)      │ if stash.get(_EXIT_STATUS, 1)     │
│   not in _NON_FAILURE_EXIT_STATUSES: │   in _NON_FAILURE_EXIT_STATUSES:  │
│   write "kept for diagnosis"     │   rmtree(dirs)                    │
└──────────────────────────────────┴───────────────────────────────────┘
```

### Components & Responsibilities

- **`tests/conftest.py` (`_NON_FAILURE_EXIT_STATUSES`, `pytest_unconfigure`, `pytest_terminal_summary`):**
  - `_NON_FAILURE_EXIT_STATUSES`: `frozenset[int]` containing `int(pytest.ExitCode.OK)` (`0`) and `int(pytest.ExitCode.NO_TESTS_COLLECTED)` (`5`).
  - `pytest_unconfigure(config)`: cancels the session-end faulthandler dump timer and removes `_RUN_DIRS` when the recorded `_EXIT_STATUS` is in `_NON_FAILURE_EXIT_STATUSES`. If `_EXIT_STATUS` is absent from `config.stash` (e.g., abnormal early abort before `pytest_sessionfinish`), defaults to `int(pytest.ExitCode.TESTS_FAILED)` (`1`) so directories are preserved.
  - `pytest_terminal_summary(terminalreporter, exitstatus, config)`: prints the `"test files kept for diagnosis"` line only when `_RUN_DIRS` is non-empty and `int(exitstatus)` is not in `_NON_FAILURE_EXIT_STATUSES`.
- **`tests/test_conftest_run_cleanup.py`:**
  - Bounded (`pytest.mark.timeout(10)`) unit test suite verifying both hooks for `OK (0)`, `NO_TESTS_COLLECTED (5)`, `TESTS_FAILED (1)`, missing `_EXIT_STATUS`, and empty `_RUN_DIRS`.

### Architectural Pattern & Justification

- **Shared Classification Constant:** Using a single `_NON_FAILURE_EXIT_STATUSES` `frozenset[int]` in both `pytest_unconfigure` and `pytest_terminal_summary` eliminates duplicated `== 0` / `!= 0` checks and guarantees that directory retention and the diagnostic notice can never disagree.
- **No Change to Pytest Exit Code or Storage Planning:** `xdist_support.plan_storage` and pytest's own exit code `5` remain untouched, honoring all scope constraints.

### Interfaces

- `pytest_unconfigure(config: pytest.Config) -> None` — standard pytest hook; reads `config.stash[_RUN_DIRS]` and `config.stash[_EXIT_STATUS]`.
- `pytest_terminal_summary(terminalreporter: Any, exitstatus: int, config: pytest.Config) -> None` — standard pytest hook; reads `config.stash[_RUN_DIRS]` and inspects `int(exitstatus)`.

## Q&A

- **Why use `pytest.ExitCode` instead of bare `0` and `5`?** `int(pytest.ExitCode.OK)` and `int(pytest.ExitCode.NO_TESTS_COLLECTED)` are self-documenting and resolve to `0` and `5` in `pytest`. Wrapping with `int(...)` ensures consistent `int` comparison whether `exitstatus` is passed as `int` or `pytest.ExitCode`.
- **What if `pytest_sessionfinish` never ran (no `_EXIT_STATUS` in stash)?** `config.stash.get(_EXIT_STATUS, int(pytest.ExitCode.TESTS_FAILED))` falls back to `1`, preserving directories for diagnosis just as before.
