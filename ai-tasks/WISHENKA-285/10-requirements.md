# WISHENKA-285: Reliable completion of the full test suite

## Goals

Ensure that the project's full automated verification suite (quality gate) completes reliably and reproducibly within bounded execution limits in the current environment, without removing hang-protection timeouts or masking real failures.

From a business and delivery perspective, every change to the wishlist service must be backed by a verified, complete regression check before acceptance or release. When the full verification suite stops partway through due to execution-time limits, the team cannot confirm that all product flows remain intact, which creates release risk, hides potential regressions, and slows down feature and maintenance delivery.

Implementation language: Python, consistent with the existing application and test suite.

## User Stories

- As a maintainer, I want the full automated verification suite to run to completion reproducibly within bounded time limits, so that I can trust the overall quality gate before accepting or releasing changes.
- As a developer, I want to know the root cause of the verification slowdown and have a clear, repeatable way to execute the full quality gate, so that I do not have to rely on partial runs or unverified assumptions.
- As a release reviewer, I want exact execution commands, durations, and outputs recorded without suppressing failures or disabling hang guards, so that verification evidence is auditable and trustworthy.

## Definition of Done

1. The cause(s) of the full test suite reaching the 600-second wall-clock limit before completion (observed at 45% during `make test PYTEST_JOBS=4` in WISHENKA-114) are investigated and documented.
2. A reproducible full quality gate execution completes end-to-end within bounded wait limits without removing hang-protection timeouts or hiding, skipping, or masking test failures.
3. Exact commands, measured durations, and verification outputs from the investigation and the passing full quality gate run are preserved and documented.
4. Existing hang-guard behavior (failing loudly when an individual check or full run stalls) remains intact so genuine hangs are still caught.
5. Known intermittent i18n test instability tracked separately in WISHENKA-283 remains outside the scope of this task and is neither silently hidden nor duplicated here.

## Task Description

### Problem Context

During the WISHENKA-114 technical debt review (`ai-tasks/WISHENKA-114/60-tech-debt.md`), running the parallel test suite (`make test PYTEST_JOBS=4`) hit the 600-second wall-clock limit at 45% progress in the current environment. As a result, the complete test suite outcome could not be confirmed for that task.

### Scope

- **In scope**:
  - Investigating why the full test suite stalls or runs too slowly to finish within the 600-second wall-clock budget in the current environment.
  - Restoring a reliable, reproducible full quality gate that completes within bounded wait limits.
  - Preserving exact command invocations, execution durations, and command outputs as verification evidence.
- **Out of scope**:
  - Removing or disabling bounded wait / hang-protection limits.
  - Suppressing, ignoring, or masking genuine test failures or regressions.
  - Fixing the intermittent i18n test flakiness already tracked in WISHENKA-283.
  - Modifying unrelated application business features.

### Main Entities and Interactions

- **Maintainer / Developer**: Triggers the full quality gate before accepting changes and relies on a complete, deterministic pass/fail signal.
- **Full Quality Gate**: The end-to-end verification workflow (static analysis and full automated test suite) that validates repository health.
- **Execution Environment**: The local/CI runtime resources and constraints under which the quality gate executes.
- **Verification Evidence**: Recorded commands, durations, and outputs demonstrating both the reproduced bottleneck and the restored full-suite completion.

### Functional and Non-Functional Requirements

- **Completeness**: Running the full quality gate must execute all intended checks and tests to completion rather than terminating partway through.
- **Bounded Execution (Non-Functional)**: The full quality gate must finish within bounded wall-clock time limits; hang protection must remain active to catch real deadlocks or infinite waits.
- **Transparency**: Errors, timeouts, and failures must be surfaced clearly and never masked.
- **Reproducibility & Auditability**: The resulting quality gate procedure must be repeatable in the target environment, with exact commands, durations, and outputs preserved.

## Constraints and Assumptions

- The 600-second wall-clock hang guard and bounded per-test waits exist to detect real hangs; removing or bypassing them is not an acceptable solution.
- Test failures must never be hidden, skipped, or weakened to make the suite pass faster.
- Three intermittent i18n tests are already tracked in WISHENKA-283; if encountered during reproduction, they should be noted accurately without conflating them with the slowdown investigation.
- No production code or test implementation details are prescribed at this stage; specific diagnostic findings and remediation design belong to Step 2 (Architecture).

## Q&A

- **Why is this task needed from a business perspective?** (Derived from `WISHENKA-114/60-tech-debt.md` and Jira description): A partial test run (stopping at 45%) leaves the majority of the test suite unverified, preventing confident validation of changes and creating risk of undetected regressions in the wishlist service.
- **Are the intermittent i18n failures part of this task?** No; they are tracked separately in WISHENKA-283 and must remain distinct.
