# WISHENKA-349: Technical Debt Analysis

Base commit: `cd17aa2`. Scope: `tests/test_miniapp_space_parity.py`. No production file
changed. Checked on Python 3.13.5 and Node 20.19.2.

**Verdict: no blockers.** One small follow-up (lowest priority). The test has an explicit
timeout marker (`pytestmark`, 30 s). No deviation from `20-architecture.md` was found.

## Shortcuts Taken

- **Python 3.12 is not verified.** The Dockerfile and CI use 3.12; no 3.12 interpreter was
  available locally and, per the task context, nothing has been pushed. Parity and the test
  itself are known only on 3.13.5. This is a pending verification, not a code defect: the
  first CI run covers it. A difference there is a new finding.
- **CI does not install or pin Node.** `.github/workflows/ci.yml` has no Node step, so the
  test runs on whatever the `ubuntu-latest` image ships. Other Mini App tests already call
  `node`, so this task did not introduce the dependency. A missing `node` fails this test
  rather than skipping it. Accepted, no ticket (as proposed in `20-architecture.md`).
- **Hardcoded values:** the 30 s test limit, 20 s process limit, 5 s script load limit and
  the path to `miniapp.js`. All are local to the test and need no configuration. The
  unchanged source was checked in about 0.45 s.

## Code Quality Issues

Both affect only how a failure reads. The test still fails in each case.

1. **Process timeout has no explanation.** A probe that never returns raised
   `subprocess.TimeoutExpired` after 20 s. Its message (910 characters) is the command with
   the embedded harness; it does not say what was being checked or what to look at.
2. **The "one edge" message is thin and unbounded.** `stripped on one edge only:` also covers
   any other unexpected return value. It omits the returned value, the Python and Unicode
   versions and the file to fix. With `stripEdgeSpaces` redefined to return `''`, the message
   was 23,615,594 characters, because it names every code point.

## Missing Tests

- **One character per edge.** The probe puts one character on each side, so changing both
  `while` loops in `stripEdgeSpaces` to `if` still passes this test. That is outside its
  purpose (set parity). On a scratch copy with that change, the test files that mention
  `miniapp.js` gave 8 failed, 251 passed; the failures are in
  `tests/test_wishlist_create_form_ui.py` and
  `tests/test_wishlist_settings_name_contract_ui.py`. Accepted, no ticket.
- **Callers.** The test does not check that each form calls `stripEdgeSpaces`. This is a
  stated limit of the design.
- The failure paths have no permanent tests; they were checked once with in-memory
  mutations (Steps 4 and 6). A missing source file was not run.

- `INVISIBLE_MARKS` in `miniapp.js` is also a hand copy of `_INVISIBLE_MARKS` in
  `wishlists/name_contract.py`, with behavioral tests but no set-parity test. Accepted: out of scope
  by the requirements; the sets match today.

## Performance Concerns

None for a passing run (about 0.45 s). The oversized message in item 2 above appears only on
an already failing run.

## Follow-up Tasks

1. **Priority: Lowest** (2 SP, one test file).
   Jira: [WISHENKA-409](https://pypost.atlassian.net/browse/WISHENKA-409). Make the failure messages of
   `tests/test_miniapp_space_parity.py` usable:
   - catch `subprocess.TimeoutExpired` and fail with a short message that names the check,
     the limit and `miniapp.js`, without the harness text;
   - in the "one edge" failure, list only the first few code points and the total count, and
     add a sample returned value, the Python and Unicode versions and the file to inspect.

Not a ticket: confirm that the first CI run passes this test on Python 3.12.

Pre-existing and intermittent failures seen during this task, already filed:

- `NON-BLOCKER — pre-existing`
  ([WISHENKA-372](https://pypost.atlassian.net/browse/WISHENKA-372)):
  - `tests/test_wishenka_60_repro.py::test_purge_finished_cleans_terminal_reminder_outbox_rows`
  - `tests/test_wishenka_181_observability.py::test_retention_purge_and_cleanup_cycle_structured_logging`
- `NON-BLOCKER — flaky`
  ([WISHENKA-407](https://pypost.atlassian.net/browse/WISHENKA-407)):
  `tests/test_wishlist_touch_reorder_browser.py::test_next_tap_after_suppression_window_toggles[drop]`
- `NON-BLOCKER — flaky`
  ([WISHENKA-408](https://pypost.atlassian.net/browse/WISHENKA-408)):
  `tests/test_wishlists_htmx_observability.py::test_uvicorn_access_log_redacts_public_view_token`

The last two passed 3 of 3 times on an export of `cd17aa2` (see `40-code-cleanup.md`), so
their failure was not reproduced on the base commit. WISHENKA-391, 395 and 396 are also
already filed and are not repeated here.

No user documentation in `doc/` needs an update for this step; developer documentation is
Step 8.
