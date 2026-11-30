# WISHENKA-297: Enable reproducible Chromium browser tests in non-root environments

## Goals

Ensure that the full browser UI test suite can be set up and executed reliably and reproducibly in unprivileged (non-root) environments—such as developer workstations, isolated sandboxes, and automated task-runner containers—without requiring administrator (`sudo`/root) credentials.

Currently, running the test suite in a non-root environment without a preinstalled browser fails with 115 browser setup errors (as observed in `ai-tasks/WISHENKA-95/41-baseline-test-evidence.md`), and the existing browser dependency setup fails when system-level package installation requires unavailable `sudo` credentials. Resolving this removes a recurring blocker to verifying UI behavior, eliminates false-negative test runs, and ensures every contributor and automated workflow can validate browser-level regressions consistently.

## User Stories

- **As a developer or automated agent working in a non-root environment**, I want a single, reproducible way to provision a working Chromium browser for UI tests without needing `sudo` or root access, so that I can run the complete test suite locally and verify UI changes.
- **As a maintainer / reviewer**, I want browser UI test setup to produce consistent, predictable results across different non-root Linux environments (whether or not a system browser is preinstalled), so that test failures reflect real regressions rather than missing environment prerequisites.
- **As a new contributor**, I want clear, accurate documentation on how to prepare and verify the browser test environment without root privileges, so that I can get a green browser test run on the first attempt.

## Definition of Done

1. **Non-root browser provisioning**: A non-root user without `sudo` credentials can set up a usable Chromium browser for the UI test suite using a documented, reproducible project workflow.
2. **Existing environments preserved**: Environments that already have a valid, explicitly configured or system-provided Chromium/Chrome browser continue to work without unnecessary re-installation or breakage.
3. **Browser UI test verification**: After running the non-root browser setup in an environment lacking a system browser, the browser UI test suite executes without missing-browser setup errors (eliminating the 115 baseline browser setup errors).
4. **Clear diagnostics**: If browser setup or discovery cannot succeed (for example, unsupported platform, broken binary, or missing network/prerequisites), the user receives a clear, actionable error message rather than a silent skip or an opaque privilege failure.
5. **Documentation updated**: Project documentation accurately describes the non-root browser setup workflow, prerequisites, and troubleshooting steps.
6. **Implementation language**: Python (with project build/automation integration).

## Task Description

### Problem Statement

In `ai-tasks/WISHENKA-95/41-baseline-test-evidence.md`, running the project test suite (`make test PYTEST_JOBS=4`) in a non-root environment without Chromium installed resulted in 115 browser test setup errors (`Chromium is required for browser UI tests: no usable browser found on PATH`). Attempting to use the existing `make deps-browser` workflow failed because it relies on system-level `apt-get` installation via `sudo`, which is unavailable when passwordless `sudo` or root access is not granted. A previous ticket (`WISHENKA-124`) addressed browser discovery and diagnostics, but non-root provisioning remains unsupported, causing the issue to recur (`WISHENKA-297`).

### Scope and Boundaries

**In Scope:**
- Reproducible, non-root provisioning of a Chromium browser usable by the project's browser UI test suite.
- Compatibility with both unprivileged environments (no `sudo`/root) and existing environments (preinstalled browser or explicit browser override).
- Deterministic, repeatable setup behavior (idempotent re-runs when the browser is already provisioned).
- Verification that the browser UI tests run and pass using the provisioned browser.
- Updating developer documentation to reflect the non-root setup workflow.

**Out of Scope:**
- Weakening test guarantees by silently skipping browser tests when a browser is missing.
- Modifying unrelated application business logic or fixing unrelated non-browser test failures documented in the baseline evidence.
- Requiring root/administrator privileges or manual OS-level package installation as the primary path for developers/agents.

### Functional Requirements

1. **Unprivileged Browser Setup**: The project must provide a way to obtain and prepare a working Chromium binary inside a user-writable location without requiring root or `sudo` privileges.
2. **Automatic Discovery Integration**: Once provisioned through the project's setup workflow, the test suite must automatically discover and use the provisioned browser without requiring manual path configuration on every test run.
3. **Explicit Override Precedence**: If the user explicitly specifies a browser location, that explicit choice must take precedence over automatic provisioning or discovery.
4. **Idempotency**: Running the browser setup workflow multiple times when a usable browser is already available must succeed quickly without redundant work or errors.
5. **Verification**: The browser UI tests must be executed and verified to run cleanly against the provisioned browser in a non-root environment.
6. **Documentation**: Developer-facing documentation must explain how to set up, use, and troubleshoot the non-root browser test environment.

### Non-Functional Requirements

- **Reproducibility**: Repeated setups on the same supported platform produce a consistent, working browser environment.
- **Isolation**: Browser provisioning must not require modifying system-wide directories or global OS state when running as a non-root user.
- **Usability & Diagnostics**: Failure modes (such as missing runtime dependencies, unsupported OS/architecture, or unusable binaries) must surface clear, human-readable guidance.
- **Maintainability**: The setup and discovery mechanism must remain simple, self-contained, and aligned with the project's existing Python-based tooling.

### Constraints and Assumptions

- **Programming Language**: Python (project standard).
- **Execution Environment**: Linux non-root user environments where `sudo` is unavailable or prompts for a password.
- **Browser Test Policy**: Missing browsers must continue to fail loudly during test setup (unless explicitly opted out locally), never silently skipped in standard test runs or CI.

### Main Entities (Conceptual)

- **Browser Setup Workflow**: The user-facing entry point that ensures a usable Chromium browser is ready for testing without requiring root privileges.
- **Browser Provisioner**: The capability responsible for obtaining and storing a usable Chromium browser in a user-accessible location when no suitable browser is already present.
- **Browser Locator / Probe**: The capability responsible for finding candidate browsers (explicit override, system `PATH`, or locally provisioned browser) and verifying they can actually start.
- **Browser UI Test Suite**: The automated browser-based tests that depend on a verified Chromium executable.

## Q&A

1. **Why is a non-root browser setup needed instead of relying on `sudo apt-get install`?**
   - Many developer, sandbox, and autonomous runner environments execute as unprivileged users without `sudo` credentials. Requiring `sudo` causes browser setup to fail immediately and blocks running the 115 browser UI tests.
2. **Why not just skip browser tests when Chromium is missing?**
   - Silently skipping 115 browser UI tests creates a blind spot where UI regressions go undetected. The project policy requires browser tests to run by default and fail loudly if no usable browser is available.
3. **What is the scope of verification for this task?**
   - Provisioning Chromium in a non-root environment and verifying that the browser UI tests execute without missing-browser setup errors (distinct from unrelated pre-existing non-browser test failures).
