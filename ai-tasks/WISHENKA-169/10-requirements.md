# WISHENKA-169: Pytest со статусом 5 (ничего не выбрано) оставляет каталог и печатает ложное «kept for diagnosis»

## Goals

Developers and automated checks frequently run the test suite with selection filters (such as keyword filters, marker expressions, or specific test identifiers) that match zero tests — for example, during pre-commit checks, marker audits, or when a test identifier is mistyped. Currently, the test runner treats an empty selection (no tests executed, no failures) as a failed run: it preserves temporary run directories in fast memory storage and prints a diagnostic message claiming that test files were kept for investigation.

The business goal of this task is to ensure that non-failing empty test runs behave cleanly and accurately:
- Avoid misleading developers and CI/audit logs with false failure-diagnosis messages when no test actually failed.
- Avoid leaving behind orphaned temporary directories in shared memory after a non-failing run that selected zero tests.
- Maintain diagnostic preservation strictly for runs where tests actually failed or errored.

**Programming language:** Python.

## User Stories

1. **As a developer running filtered tests**, when my filter or marker expression matches zero tests, I want the test runner to clean up its temporary run directories automatically so that shared memory is not cluttered with empty leftover directories.
2. **As a developer or CI operator**, when a test run selects zero tests without any test failures, I want the terminal output to refrain from printing a misleading "test files kept for diagnosis" notice so that I am not tricked into investigating a nonexistent failure.
3. **As a developer debugging a broken test**, when one or more tests actually fail or error, I want the test runner to continue preserving the temporary test directories and reporting their location for diagnosis.

## Task Description

### Problem Statement
When the test suite is invoked with a filter or target that selects no tests (resulting in the test runner's "no tests collected / nothing selected" outcome), the post-run cleanup and summary reporting currently treat every non-zero exit outcome identically to a test failure. As a result:
- Temporary run directories created for fast test execution are left behind instead of being removed.
- The terminal summary prints a message stating that test files were kept for diagnosis, even though no tests ran and nothing failed.

### Scope
**In scope:**
- Treating the "nothing selected / no tests collected" outcome identically to a passing run for temporary directory cleanup and terminal diagnosis messaging.
- Automated verification covering both empty-selection runs (ensuring cleanup and absence of the diagnosis message) and failing runs (ensuring preservation and diagnosis message remain intact).

**Out of scope:**
- Changing the test runner's own exit code for empty selections (the standard "nothing selected" exit status must remain unchanged).
- Changing how temporary directories are allocated, named, or cleaned up for stale/crashed runs.
- Changing diagnostic behavior for actual test failures, collection errors, internal errors, or interrupted runs.
- Product application code.

### Main Entities (Business Domain)
- **Test Run Outcome**: The final status of a test suite invocation — passing (all selected tests passed), empty selection (zero tests selected, no failures), or failed/errored (at least one test failure, collection error, or runtime error).
- **Temporary Run Directories**: Ephemeral per-run directories created in fast storage to isolate test artifacts and temporary files during execution.
- **Diagnostic Summary Notice**: The terminal message informing the user where temporary test files were preserved after a failed run.

### Constraints and Assumptions
- Actual test failures and errors (any outcome other than "all passed" or "nothing selected") must continue to keep temporary run directories and display the diagnostic summary notice.
- The test runner's standard exit code semantics for empty test selection must not be altered.

## Definition of Done

1. Running the test suite with a filter or target that selects zero tests (e.g., unmatched keyword filter, unmatched marker expression, or nonexistent test identifier) does **not** print the "test files kept for diagnosis" message.
2. Running the test suite with zero selected tests removes the temporary run directories created for that run before the command exits.
3. Running the test suite with at least one failing test still preserves the temporary run directories and prints the diagnostic location notice.
4. Automated tests verify the cleanup and summary behavior for empty-selection runs, passing runs, and failing runs, and the full test suite passes.

## Q&A

- **Is the bug still present on HEAD?** Yes. Inspection of the test harness teardown and summary hooks confirms that cleanup only runs when exit status is `0`, and the diagnosis notice is printed for any exit status `!= 0` (including status `5` for zero selected tests).
- **Source reference:** `ai-tasks/WISHENKA-166/60-tech-debt.md` (item D-6) and `WISHENKA-169`.
