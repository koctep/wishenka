# WISHENKA-352: Resolve pre-existing failure of concurrent preview cookie-isolation check

## Goals

- Keep the automated quality gate reliable and free of pre-existing failures so developers and CI can trust test results without manual triage.
- Ensure that product link preview requests never leak origin cookies between concurrent or subsequent callers targeting the same host.
- Confirm whether the pre-existing failure recorded against an earlier baseline is still present on the current codebase or has already been resolved, so the backlog reflects reality.

## User Stories

- As a developer running the test suite, I want the preview cookie-isolation check to pass reliably so that unrelated tasks do not see false-negative failures.
- As a user adding items via link preview, I want my preview fetches to remain isolated from origin cookies set during other preview requests so that private session state is never shared across requests.
- As a team member maintaining the backlog, I want resolved pre-existing technical debt items to be verified and documented so that the task can be closed accurately.

## Definition of Done

- The preview cookie-isolation check and its surrounding preview resource-reuse test suite pass consistently without intermittent failures.
- Both concurrent/subsequent preview requests to the same origin host are confirmed to reach the origin independently without forwarding origin cookies.
- If the issue is already resolved on the current codebase, the verification evidence is documented across the Top-Down task artifacts without introducing unnecessary production changes.

## Task Description

- **Programming language**: Python.
- **Problem**: During `WISHENKA-323`, the automated check `tests/test_preview_resource_reuse.py::test_concurrent_responses_do_not_share_cookies` was recorded in `ai-tasks/WISHENKA-323/60-tech-debt.md` as a pre-existing failure on baseline commit `b004048` (recording one origin request instead of the expected two).
- **Current state on `HEAD`**: Verification on `HEAD` (`376b70b`) shows that `tests/test_preview_resource_reuse.py` passes in full (47/47) and `test_concurrent_responses_do_not_share_cookies` passes repeatedly (5/5 consecutive runs). Git history confirms that commit `5df3877` already updated the test in `tests/test_preview_resource_reuse.py` after `b004048`, resolving the failure.
- **Scope**:
  - Verify the preview cookie-isolation behavior and test stability on `HEAD`.
  - Record verification results and complete the Top-Down workflow artifacts so `WISHENKA-352` can be closed cleanly (or fix any remaining gap if one were discovered).
- **Constraints**:
  - Do not alter unrelated preview functionality or weaken cookie-isolation guarantees.
  - Follow the project's Top-Down workflow and quality gates.

## Q&A

- **Q**: Does `test_concurrent_responses_do_not_share_cookies` still fail on `HEAD`?
  - **A**: No. On `HEAD` (`376b70b`), all 47 tests in `tests/test_preview_resource_reuse.py` pass, and `test_concurrent_responses_do_not_share_cookies` passed 5/5 consecutive runs. Commit `5df3877` resolved the baseline failure from `b004048`.
- **Q**: Why is this task needed from a business perspective?
  - **A**: A green, trustworthy test suite prevents developers from ignoring CI failures or spending time re-triaging known baseline issues, while preserving the security guarantee that origin cookies are never shared across preview requests.
