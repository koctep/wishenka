# WISHENKA-212: Technical Debt Analysis

## Shortcuts Taken

None. `WISHENKA-212` required no production or test code changes because both historical issues from `WISHENKA-102` (the `900s` full-suite timeout at 51% and the `9` test failures) were already resolved on `HEAD` (`5edc0b1` / `1cac60a`), as verified in `ai-tasks/WISHENKA-212/20-architecture.md` and `ai-tasks/WISHENKA-212/40-code-cleanup.md`.

- **Historical `WISHENKA-102` failure `nodeid`s**: The exact `nodeid`s of the `9` failures observed during `WISHENKA-102` were not preserved in `ai-tasks/WISHENKA-102/` artifacts when that run timed out. They are confirmed resolved by the full `HEAD` run (`make test PYTEST_JOBS=4` at `5edc0b1`: `2701 passed, 2 skipped, 0 failed in 201.25s`).

## Code Quality Issues

None introduced by `WISHENKA-212` (no source or test files were modified).

- Static analysis (`make analyze`) passed on `HEAD` with zero issues (`ruff check`, `ruff format --check` across 309 files, `mypy` across 309 source files).
- Test-suite hygiene check (per `do-testing` rules): all `181` test modules (`tests/test_*.py`) declare explicit `pytest.mark.timeout` markers, and `pytest-timeout>=2.3.1` is configured in `pyproject.toml`.

## Missing Tests

None introduced by `WISHENKA-212`.

- Targeted regression suites (`tests/test_wish_lifecycle_stress.py`, `tests/test_parallel_run_contract.py`) passed (`23 passed in 6.74s` in Step 5).
- Full suite at `HEAD` (`5edc0b1`) passed `2701 passed, 2 skipped` (`0 failed`). The `2` skipped tests are opt-in live Telegram Bot API checks (`@pytest.mark.telegram_smoke` in `tests/test_telegram_notice_smoke.py`) requiring `WISHENKA_TELEGRAM_SMOKE_*` environment variables, which is expected behavior.

## Performance Concerns

No regressions or new bottlenecks were introduced, but three existing test-infrastructure characteristics are worth noting (`NON-BLOCKER`):

1. **Tight `/dev/shm` headroom (`64M` total vs `MIN_FREE_MB = 48` in `tests/xdist_support.py`)**:
   - In the container environment, `/dev/shm` is `64M` (`tmpfs`), leaving ~`16 MiB` of margin before `pick_fast_basetemp` falls back to slow disk storage (`1` worker). `remove_stale` mitigates this by cleaning dead-PID `wishenka-pytest-*` directories, but concurrent test runs or unrelated files in `/dev/shm` can still trigger single-worker fallback.
2. **Slow-storage fallback duration (~`960 s`) vs `Makefile` `TEST_WALL_LIMIT ?= 600`**:
   - When fast storage is unavailable (or `WISHENKA_TEST_TMPDIR=disk` is set), `tests/xdist_support.py` (`SLOW_STORAGE_WARNING`) warns of an expected ~16-minute (`~960 s`) run on 1 worker, which exceeds `TEST_WALL_LIMIT ?= 600` in `Makefile` and would still hit `exit 124` unless `TEST_WALL_LIMIT` is overridden or `make test-serial` is used.
3. **`make test-bench` `--budget 120` vs observed `201.25s` full-suite runtime**:
   - `Makefile` configures `test-bench` with `--budget 120`, whereas `make test PYTEST_JOBS=4` on `5edc0b1` completed in `201.25s` (comfortably within `TEST_WALL_LIMIT=600`, though above the `120s` bench budget).

## Follow-up Tasks

- `NON-BLOCKER — informational`: No blocking technical debt or pre-existing test failures remain on `HEAD` (`0` failed in the full `2701`-test suite).
- `NON-BLOCKER — optional test-infra improvement`: If slow-storage (`WISHENKA_TEST_TMPDIR=disk`) fallback runs or `make test-bench --budget 120` enforcement are used regularly in CI/containers, consider aligning `TEST_WALL_LIMIT` / `test-bench` budget or documenting the `/dev/shm` (`64M`) sizing requirement in `doc/dev/testing.md` (covered in Step 8 if applicable).
