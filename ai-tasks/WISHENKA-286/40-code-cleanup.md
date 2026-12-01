# WISHENKA-286: Code Cleanup Report

## Linter Fixes

- No linter, format or type errors were found. `make analyze` passed before and after the cleanup
  edit: Ruff lint passed, 328 files already formatted, Mypy found no issues in 328 source files.

## Code Formatting

Checked, no formatting changes needed (`make format` was not run):

- [x] Automatic code formatting (`ruff format --check` clean)
- [x] Indentation and alignment
- [x] Line length: no added line in tracked files and no line in the new test file exceeds
  100 characters

## Code Cleanup

- Replaced two `getattr(result, "url_truncated", ...)` calls with `result.url_truncated` in
  `tests/test_url_credentials_domain.py`. They were needed only while the attribute did not exist
  (red test, Step 3).
- Removed unused imports: 0 (Ruff reports none)
- Removed unused variables: 0
- Removed commented-out code: none found in the diff
- Removed debug prints: none found in the diff or the new test file
- No production code was changed in this step.

## Validation Results

- [ ] All tests passed (2 known failures, see below)
- [x] All tests have explicit timeout markers (module `pytestmark`, 30 s, in both changed test
  files)
- [x] No merge conflicts (no conflict markers in changed or new files)
- [x] Syntax is valid
- [x] Types are correct (Mypy)

Test run (`td-log run test --task WISHENKA-286 -- make test`, one run): 2930 passed, 2 skipped,
2 failed. The failures are the known `reminder_outbox` ones (WISHENKA-372):

- `tests/test_wishenka_60_repro.py::test_purge_finished_cleans_terminal_reminder_outbox_rows`
- `tests/test_wishenka_181_observability.py::test_retention_purge_and_cleanup_cycle_structured_logging`

They were not re-run against HEAD in this step. The known flaky tests (WISHENKA-391, 395, 396)
did not fail in this run.

## Notes

- Lines longer than 100 characters remain in table rows of `10-requirements.md` and in test
  node ids in `00-roadmap.md` and this report. Left unchanged.
- No trailing whitespace in changed or untracked files.
