# WISHENKA-349: Observability Implementation

## Logging Implementation

N/A. The change is one test, `tests/test_miniapp_space_parity.py`. No production code
changed, so no logs or log levels were added.

## Metrics Implementation

N/A. There is no new runtime path to measure, and no monitoring integration.

## Test Failure Diagnostics

The test's failure output is the only diagnostic this task adds.

- **`node` not on `PATH`**: `node is required for this check and was not found on PATH`.
- **Node exits non-zero**: `cannot read the Mini App set:` and Node's stderr.
- **`stripEdgeSpaces` not found**: as above; stderr says
  `stripEdgeSpaces is not a function in miniapp.js`.
- **A code point neither stripped from both edges nor kept**:
  `stripped on one edge only:` and the code points.
- **Nothing stripped**: `Mini App edge-space set is empty`.
- **Sets differ**: Python and Unicode versions, both directions of the difference, the file to
  fix and the reference.
- **Node runs longer than 20 s**: `subprocess.TimeoutExpired` with the command, which embeds
  the whole harness; there is no explanatory message.

Details:

- Code points are printed sorted, as `U+XXXX NAME`. A character without a Unicode name is
  shown as `<unnamed>`, and an empty direction as `none`.
- The "one edge" message also covers any other unexpected result of `stripEdgeSpaces`. It
  does not show the returned value, the versions or the file to fix.
- Loading the script has its own 5 s limit inside `vm`. Its expiry is a non-zero Node exit.
  The limit does not cover the probe loop, which falls under the 20 s process limit.
- No case calls `pytest.skip`.

## Validation Results

Checked on Python 3.13.5 and Node 20.19.2. A throwaway script in the scratch directory
called `_assert_edge_space_parity` with altered copies of the source held in memory.

- The unchanged source passed.
- Observed with the messages above: missing `node` (simulated by replacing
  `shutil.which`), missing function, syntax error, load timeout, an exception from
  `stripEdgeSpaces`, one-edge stripping, empty result, an added `U+FEFF`, and a probe that
  never returns.
- The "only in Python" direction was not rerun here. The roadmap records it under Step 4
  (`U+3000` removed from the set).
- Python 3.12 was not checked.

Logging and metrics checks from the template do not apply.

## Notes

A missing source file is not handled by the test: by reading the code,
`Path.read_text` would raise `FileNotFoundError`. This case was not run.
