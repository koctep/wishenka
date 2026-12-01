# WISHENKA-206: Code Cleanup Report

## Linter Fixes

No linter errors or warnings were found, so no code was changed in this step.

- `make analyze`: Ruff lint passed, Ruff format check passed (327 files), Mypy passed
  (327 files). It covers `wishenka` and `tests` Python code only.
- JavaScript: the repository has no configured JS linter or formatter. `node --check` passed
  for `app.js`, `receipt.js` and `wishlist.js`. The system ESLint 6.4.0 was not run: there is
  no project configuration, and this release predates the `??` operator the scripts now use.

## Code Formatting

Checked, no changes needed:

- [x] Automatic code formatting (Python: format check clean; JavaScript: no formatter)
- [x] Indentation and alignment (reviewed in the diff)
- [x] Line length: no added line in the diff exceeds 100 characters

## Code Cleanup

- Unused imports: none found (Ruff).
- Unused variables and constants: none left. Step 4 already removed
  `DEFAULT_GENERIC_FAILURE`, `DEFAULT_SUMMARY_TEMPLATE` and the `genericFailure` temporary.
- Commented-out code: none in the diff.
- Debug output: none added. The two `console.warn` calls in `wishlist.js` are outside the diff.
- Trailing whitespace: none in the changed files or in `ai-tasks/WISHENKA-206/`.

## Validation Results

- [ ] All tests passed
- [x] All tests have explicit timeout markers (module `pytestmark`: 45 s browser, 30 s static)
- [x] No merge conflicts
- [x] Syntax is valid
- [x] Types are correct (Mypy, Python only)

Test run (`td-log run test --task WISHENKA-206 -- make test`, one run): 2864 passed,
2 skipped, 2 failed. "All tests passed" stays unchecked because of these two:

- `tests/test_wishenka_60_repro.py::test_purge_finished_cleans_terminal_reminder_outbox_rows`
- `tests/test_wishenka_181_observability.py::test_retention_purge_and_cleanup_cycle_structured_logging`

Their count matches the known baseline of two `reminder_outbox` failures (WISHENKA-372). They
were not re-run against HEAD in this step. The flaky locale test (WISHENKA-391) did not fail in
this run. `make analyze` was run the same way, through `td-log run test`.

## Notes

- `_stale_reorder` in `tests/test_receipt_modal_browser.py` repeats the setup written inline in
  `test_stale_reorder_keeps_list_and_shows_notice`. Left as is: reusing it means editing an
  existing test, which the approved architecture avoids. Candidate for Step 7.
- Lines 143 and 200 of `wishlist.js` are 110 characters long. Both predate this task and were
  not changed.
- `settings.js` still passes fallback texts to its `getI18n` helper. It is explicitly out of
  scope in `10-requirements.md`.
