# WISHENKA-285: Reliable completion of the full test suite

## Research

### 1. Problem Context (`WISHENKA-114`)
In `ai-tasks/WISHENKA-114/60-tech-debt.md` (recorded on `ccfdae1`), running `make test PYTEST_JOBS=4` hit the `TEST_WALL_LIMIT=600` seconds wall-clock limit at 45% progress, leaving the full suite outcome unverified for that task. Three intermittent i18n failures were also observed before tracebacks and are tracked separately in `WISHENKA-283` (with `d95297c` later recording stable parallel i18n checks).

### 2. Current Quality Gate & Parallel Execution Setup (`HEAD = 5edc0b1`)
- **`Makefile`**:
  - `PYTEST_JOBS ?= auto`
  - `TEST_WALL_LIMIT ?= 600` with `TEST_TIMEOUT := timeout -k 30 $(TEST_WALL_LIMIT)`
  - `test` runs `$(TEST_TIMEOUT) $(PYTEST) -n $(PYTEST_JOBS) --dist loadfile $(PYTEST_ARGS)` and prints a diagnostic reproduction hint on exit codes `124`/`137` without masking failures.
  - `test-serial` runs `$(PYTEST) -n 0 $(PYTEST_ARGS)` for serial debugging.
  - `test-bench` runs `$(PYTHON) -m tests.bench_suite --budget 120`.
  - `check` runs `analyze test` (Ruff check + Ruff format check + Mypy + Pytest).
- **`tests/xdist_support.py` & `tests/conftest.py`** (introduced in `33acaa0`, `WISHENKA-166`, already an ancestor of `ccfdae1`):
  - `plan_storage` selects `/dev/shm` (`tmpfs`, 64 MiB total / 63 MiB free in the current environment) for `basetemp` and `TMPDIR` so SQLite/Alembic per-test migrations avoid slow `virtiofs` `/tmp` `fsync` overhead, while `disk_mkdtemp("chromium")` keeps Chromium profiles on disk (`ENV_DISK_TMPDIR`) to avoid exhausting `/dev/shm`.
  - `plan_workers` caps `-n auto` by CPU affinity (`nproc = 6`), available memory (`MemAvailable = 4845 MiB`), storage speed, and CI runner (`RUNNER_WORKER_CAP = 2` on GitLab/GitHub Actions).
  - `pytest_sessionfinish` arms `faulthandler.dump_traceback_later(SESSION_END_DUMP_SECONDS, exit=False)` to surface teardown/shutdown hangs.
- **Changes between `ccfdae1` (`WISHENKA-114`) and `HEAD` (`5edc0b1`)**:
  - 64 commits landed on `master`, including test/CI stabilization fixes (`d95297c` WISHENKA-283, `34144f0` WISHENKA-311, `9f482ab` runner worker cap, `2169ee3` history nav / slow worker spawn waits, `181ddbb` home refresh wait, `11db2a9` structured log extras, `5edc0b1` WISHENKA-297 non-root Chromium provisioning fallback).

### 3. Reproduction & Verification on `HEAD` (`5edc0b1`)
Environment: `nproc = 6`, `MemAvailable = 4845 MiB`, `/tmp` on `virtiofs` (500G), `/dev/shm` on `tmpfs` (64M, 63M available).

1. **Full parallel test suite (`PYTEST_JOBS=4`)**:
   - Command: `td-log run test --task WISHENKA-285 -- make test PYTEST_JOBS=4`
   - Exit code: `0`
   - Duration & summary: `2701 passed, 2 skipped, 6 warnings in 201.25s (0:03:21)` (33.5% of the 600s `TEST_WALL_LIMIT`).
   - Skipped tests: the 2 opt-in live Telegram Bot API smoke tests in `tests/test_telegram_notice_smoke.py` (`test_telegram_smoke_delivers_plain_text_with_special_chars_and_truncation`, `test_telegram_smoke_rejects_invalid_chat`), which require `WISHENKA_TELEGRAM_SMOKE_*` environment variables.
   - No hangs, no timeouts, and no i18n failures occurred.

2. **Static analysis (`make analyze`)**:
   - Command: `make analyze`
   - Exit code: `0`
   - Output:
     - `ruff check wishenka tests`: `All checks passed!`
     - `ruff format --check wishenka tests`: `309 files already formatted`
     - `mypy wishenka tests`: `Success: no issues found in 309 source files`

## Implementation Plan

Because `make test PYTEST_JOBS=4` already completes reliably and cleanly on `HEAD` (`5edc0b1`) in `201.25s` (well within the 600s `TEST_WALL_LIMIT`) with `2701 passed, 2 skipped` and `make analyze` passes with zero issues across 309 files, no production code, test code, or `Makefile` changes are required. The hang guard (`TEST_WALL_LIMIT=600` in `Makefile`) and `faulthandler` teardown guard in `tests/conftest.py` remain active and unmodified.

**Mandatory — Failing Repro (next Step 3):** `N/A — no behavioral change` — `make test PYTEST_JOBS=4` and `make analyze` already pass reliably on `HEAD` within bounded limits without removing hang guards or masking failures; there is no runtime or test-runner defect left to reproduce on `HEAD`.

## Architecture

No architectural changes are proposed. The existing quality-gate architecture satisfies all requirements in `ai-tasks/WISHENKA-285/10-requirements.md`:

- **Orchestration (`Makefile`)**: `check` composes `analyze` (`ruff check`, `ruff format --check`, `mypy`) and `test` (`timeout -k 30 $(TEST_WALL_LIMIT) pytest -n $(PYTEST_JOBS) --dist loadfile`).
- **Storage & Worker Planning (`tests/xdist_support.py`, `tests/conftest.py`)**: Isolates fast tmpfs (`basetemp`/`TMPDIR` on `/dev/shm`) from disk-backed Chromium temp directories (`ENV_DISK_TMPDIR`), bounds worker count to available CPU/memory, and falls back to 1 worker with an explicit warning on slow storage.
- **Hang & Failure Transparency**: `TEST_WALL_LIMIT=600` (`Makefile`) and `faulthandler.dump_traceback_later` (`tests/conftest.py`) fail loudly with stack/diagnostic output on genuine hangs rather than hiding errors.

## Q&A

- **Why did `make test PYTEST_JOBS=4` time out at 45% in `WISHENKA-114` while passing in 201.25s on `HEAD`?**
  `WISHENKA-114` (`ccfdae1`) ran before 64 subsequent commits on `master` that stabilized load-sensitive browser waits, worker spawn/nav waits, and CI/test behavior (`34144f0`, `2169ee3`, `181ddbb`, `5edc0b1`, etc.). On `HEAD`, the full suite with `PYTEST_JOBS=4` completes in ~201s with 0 failures.
- **Are the 2 skipped tests expected?**
  Yes. Both skipped tests are `@pytest.mark.telegram_smoke` tests in `tests/test_telegram_notice_smoke.py`, which are opt-in live Telegram Bot API tests gated by `WISHENKA_TELEGRAM_SMOKE_*` environment variables.
