# WISHENKA-285: Technical Debt Analysis

## Shortcuts Taken

None. No production code (`wishenka/`), test code (`tests/`), or build configuration (`Makefile`) was modified in `WISHENKA-285` because the existing quality gate already completes reliably on `HEAD` (`5edc0b1`) within `TEST_WALL_LIMIT=600` without disabling hang guards or masking failures.

## Code Quality Issues

No blocking code quality issues were introduced or found in the quality-gate implementation (`Makefile`, `tests/xdist_support.py`, `tests/conftest.py`):

- **Timeout marker hygiene**: An AST audit across all `181` test files under `tests/test_*.py` confirmed `181/181` files (`0` uncovered test items) declare explicit `pytest.mark.timeout` markers (no `do-testing` blocker).
- **Static analysis**: `make analyze` (`ruff check wishenka tests`, `ruff format --check wishenka tests`, `mypy wishenka tests`) passes with `0` issues across `309` source files.
- **Hang-guard integrity**: `Makefile` preserves `TEST_WALL_LIMIT ?= 600` (`timeout -k 30 $(TEST_WALL_LIMIT)`) on `make test` and `make check`, and `tests/conftest.py` preserves `faulthandler.dump_traceback_later(SESSION_END_DUMP_SECONDS, exit=False)` (`120s`) in `pytest_sessionfinish`. `make test-serial` omits the outer `TEST_TIMEOUT` wrapper intentionally for targeted single-test debugging (`PYTEST_ARGS="tests/x.py::t"`), while per-test `pytest.mark.timeout` markers still bound individual tests.

## Missing Tests

None for `WISHENKA-285`:

- `tests/test_parallel_run_contract.py` and `tests/test_browser_prerequisites.py` (`65 passed in 10.39s`) cover `tests/xdist_support.py` worker/storage planning and browser prerequisite checks.
- The full parallel suite (`make test PYTEST_JOBS=4`) executed `2701 passed, 2 skipped, 6 warnings in 201.25s`. The `2` skipped tests are the opt-in `@pytest.mark.telegram_smoke` tests in `tests/test_telegram_notice_smoke.py` gated on `WISHENKA_TELEGRAM_SMOKE_*` environment variables, which is expected.

## Performance Concerns

- **`make test-bench` 120s budget vs. current 201.25s wall time (non-blocking)**: `Makefile` defines `test-bench` with `--budget 120` (`tests/bench_suite.py`, originally calibrated when the suite was smaller in `WISHENKA-166`). With `2701` tests and `PYTEST_JOBS=4` in the current environment (`nproc = 6`, `MemAvailable = 4845 MiB`, `/dev/shm` `tmpfs` 64 MiB), `make test PYTEST_JOBS=4` completes in `201.25s` (33.5% of `TEST_WALL_LIMIT=600`), which exceeds the `120s` benchmark budget but remains well within the `600s` quality-gate wall limit.
- **Small `/dev/shm` capacity (64 MiB)**: In the current container environment, `/dev/shm` is `64 MiB` (`MIN_FREE_MB = 48` in `tests/xdist_support.py`). `tests/conftest.py` already mitigates this by placing Chromium profiles on `ENV_DISK_TMPDIR` via `disk_mkdtemp("chromium")`, keeping `basetemp`/`TMPDIR` on `/dev/shm`.

## Follow-up Tasks

- **None required for `WISHENKA-285`** (no blocking technical debt, no missing timeout markers, and no new or pre-existing test failures observed on `HEAD` `5edc0b1`).
- **Separate tracked scope (out of scope for `WISHENKA-285`)**: Intermittent i18n flakiness previously noted in `WISHENKA-114` is already tracked in `WISHENKA-283` and did not reproduce during `WISHENKA-285` verification.
