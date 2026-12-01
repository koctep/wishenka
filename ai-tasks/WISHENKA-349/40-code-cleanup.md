# WISHENKA-349: Code Cleanup Report

Base commit: `cd17aa2`. Scope: `tests/test_miniapp_space_parity.py` and
`ai-tasks/WISHENKA-349/`.

## Linter Fixes

None needed. `make analyze` reported no issues:

- Ruff lint: all checks passed.
- Ruff format check: 333 files already formatted.
- Mypy: no issues in 333 source files.

## Code Formatting

No formatting changes were needed. `make format` was not run.

- [x] Automatic code formatting (verified by the Ruff format check)
- [x] Indentation and alignment (no fixes needed)
- [x] Line length of the new test within 100 characters

## Code Cleanup

The new test needed no edits.

- Removed unused imports: 0
- Removed unused variables: 0
- Removed commented-out code: none found
- Removed debug prints: none found

## Validation Results

- [ ] All tests passed (4 failures in the full run, see below)
- [x] The new test has an explicit timeout marker (`pytestmark`, 30 s)
- [x] No merge conflict markers in the files in scope
- [x] Syntax is valid
- [x] Types are correct (Mypy)

### Full run

`td-log run test --task WISHENKA-349 -- make test`: 3165 passed, 2 skipped, 4 failed in
208 s (exit code 2). The new test passed.

Known pre-existing failures (WISHENKA-372):

- `tests/test_wishenka_60_repro.py::test_purge_finished_cleans_terminal_reminder_outbox_rows`
- `tests/test_wishenka_181_observability.py::test_retention_purge_and_cleanup_cycle_structured_logging`

Other failures, not among the node ids found for WISHENKA-391, 395 and 396 in
`ai-tasks/WISHENKA-286/60-tech-debt.md`:

- `tests/test_wishlist_touch_reorder_browser.py::test_next_tap_after_suppression_window_toggles[drop]`:
  `AssertionError`, card 2 expected expanded but stayed collapsed.
- `tests/test_wishlists_htmx_observability.py::test_uvicorn_access_log_redacts_public_view_token`:
  `TimeoutError` on an HTTP request. `ai-tasks/WISHENKA-329/40-code-cleanup.md` records that
  this test passed on an immediate re-run there.

### Serial re-run

`td-log run test --task WISHENKA-349 -- make test-serial PYTEST_ARGS=...` with
`--timeout=120`, the new test and the two other failures: 3 passed in 6 s.

## Notes

- The two other failures look intermittent under the parallel run. This is an inference from
  one passing serial re-run (see the base-commit check below). The only change
  outside `ai-tasks/` in the files in scope is the new test file.
- The full suite was not repeated.
- `make analyze` and `make test` were run one after the other. Both run `make deps` first.

Дополнение оркестратора: оба непостоянных теста затем прошли 3 раза из 3 на экспорте базового коммита `cd17aa2`;
заведены WISHENKA-407 (перемещение касанием) и WISHENKA-408 (access log).
