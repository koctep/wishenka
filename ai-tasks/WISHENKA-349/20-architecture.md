# WISHENKA-349: Lock the Mini App edge-space set to Python `str.isspace()`

## Research

Checked at `cd17aa2`.

### Mini App side

- `wishenka/web/static/miniapp.js` declares `const PYTHON_SPACES = new Set([...])`.
  `isPythonSpace(character)` reads it, and `stripEdgeSpaces(value)` uses that predicate on
  both edges. The name decision and `optionalDetail` trim through `stripEdgeSpaces`.
- The file is a classic script with no exports. It touches the DOM at top level and ends
  with `start();`.
- In a `node:vm` context, top-level function declarations such as `stripEdgeSpaces` become
  properties of the context object. `const` bindings such as `PYTHON_SPACES` do not.

### How tests run

- CI (`.github/workflows/ci.yml`) sets up Python 3.12, runs `make deps` and
  `make deps-browser`, then `make check`. `make test` collects everything under `tests/`.
- CI has **no step that installs or pins Node**. Neither `make deps` nor `pyproject.toml`
  brings it. Node on CI is whatever the runner image ships. The published
  [Ubuntu 24.04 image readme][runner] lists Node 22 as the default. Which image
  `ubuntu-latest` resolves to, and the actual CI run, were not verified.
- Locally, `node` is `/usr/bin/node` v20.19.2 and Python is 3.13.5.
- Existing Node tests either fall back to `/usr/bin/node` and assert, or call
  `pytest.skip`. The new test must not skip.

### Python side

`str.isspace()` is derived from the interpreter's Unicode database, so it can change with a
Python upgrade. The wording of its documented definition has been corrected before
([bpo-36502][bpo]). The test therefore asks the running interpreter and does not
reimplement the definition from `unicodedata`.

### Prototype

A throwaway script outside the repository ran the design below against the shipped file
(Node 20.19.2, Python 3.13.5).

| Source given to the probe     | Result                                       |
| ----------------------------- | -------------------------------------------- |
| Unchanged                     | 29 and 29 code points, no difference, 0.44 s |
| `0xFEFF` added to the set     | `U+FEFF` only in the Mini App                |
| `0x3000` removed from the set | `U+3000` only in Python                      |
| Set emptied                   | Mini App side is empty                       |
| `PYTHON_SPACES` renamed       | Node exits non-zero                          |
| `stripEdgeSpaces` renamed     | Node exits non-zero                          |

## Implementation Plan

1. Add `tests/test_miniapp_space_parity.py`. No other file under `tests/`, no production
   file, no CI file, and no dependency changes.
2. Run it with `make test PYTEST_ARGS=tests/test_miniapp_space_parity.py`.
3. Prove that the guard can fail (below) and record the results in the roadmap.
4. Run `make check`.

### Proving that the guard can fail

This is a one-off check in Step 4. It does not edit `miniapp.js` and adds no permanent
test code.

- A script in the scratch directory imports the test module and calls
  `_assert_edge_space_parity` with mutated copies of the source text, held in memory.
- Each mutation first asserts that its search string occurs exactly once, so a mutation
  that changes nothing cannot look like a result.
- Each of these must raise `AssertionError` with the expected text:

| Mutation                      | Expected in the message             |
| ----------------------------- | ----------------------------------- |
| Add `0xFEFF` to the set       | only in the Mini App, `U+FEFF`      |
| Remove `0x3000` from the set  | only in Python, `U+3000`            |
| Empty the set                 | Mini App edge-space set is empty               |
| Rename `PYTHON_SPACES` once   | harness failure, `ReferenceError`   |
| Rename `stripEdgeSpaces`      | harness failure, function not found |

- Missing Node: run the test with a `PATH` that has no `node`, calling `.venv/bin/pytest`
  by path. It must be reported as FAILED, not SKIPPED and not passed.

A difference that comes from the Python side reaches the same comparison as the first two
rows, so it needs no second interpreter.

### Failing Repro (Step 3)

**N/A — no behavioral change.**

- The task adds one test. Production code and product behavior do not change
  (Definition of Done 10).
- There is no defect: the two sets are equal on the current code, so a correct test of the
  desired behavior is green at once (Definition of Done 8).
- A red test could only be produced by asserting something false or by damaging
  production code. `td-25-failing-repro` forbids production changes in Step 3, and neither
  would demonstrate a real problem.
- The missing item is the guard itself. Its ability to fail is shown by the mutation proof
  above, in Step 4.

Per `td-25-failing-repro`, Step 3 records the roadmap sub-item
`N/A — no behavioral change`, writes no test, and still gets a brief review of this
rationale before the normal gate.

## Architecture

### Module diagram

```mermaid
flowchart LR
    JS[miniapp.js<br/>shipped source] -->|text on stdin| N[Node harness<br/>node:vm]
    N -->|JSON: stripped, partial| T[test_miniapp_space_parity.py]
    P[running interpreter<br/>str.isspace] --> T
    T -->|pass or fail with U+XXXX| G[make test / make check]
```

### Modules and responsibilities

| Module                     | Responsibility                                             |
| -------------------------- | ---------------------------------------------------------- |
| `miniapp.js` (unchanged)   | Subject of the check                                       |
| Node harness (string)      | Load the shipped script and probe its real trimming        |
| Test module (Python)       | Build the Python set, compare, and explain a failure       |

The test depends on the source file, a `node` executable, and the standard library plus
`pytest`. It imports nothing from `wishenka` and does not reuse the private DOM harness of
other test modules.

### Obtaining the Mini App set

The harness runs the whole shipped file in a `vm` context, then calls the real
`stripEdgeSpaces` once for every code point `c` in `U+0000..U+10FFFF` with `c + 'a' + c`.

| Result of the call  | Meaning                                    |
| ------------------- | ------------------------------------------ |
| `'a'`               | `c` is in the Mini App edge-space set      |
| The input unchanged | `c` is not in the set                      |
| Anything else       | `c` is treated differently on the two edges |

The harness writes `{"stripped": [...], "partial": [...]}` as JSON and exits non-zero with
a clear error if `stripEdgeSpaces` is not a function.

Loading needs only these stubs, which let the top level and the synchronous part of
`start()` run and then leave it suspended:

```javascript
{
  window: {},
  document: {getElementById: () => null, createElement: () => ({}), head: {append() {}}},
  setTimeout: () => 0,
}
```

Alternatives rejected:

| Alternative                       | Why not                                          |
| --------------------------------- | ------------------------------------------------ |
| Regular expression over the text  | Reads a literal, not what the app really does    |
| Evaluate only the set declaration | Also text slicing; misses later changes and use  |
| Read `PYTHON_SPACES` in the `vm`  | Passes even if trimming stops using the set      |
| Move the set to a shared JSON     | Changes production code; out of scope            |

### Main interfaces

```python
pytestmark = pytest.mark.timeout(30)

_SOURCE = Path(__file__).resolve().parents[1] / "wishenka/web/static/miniapp.js"


def _mini_app_edge_spaces(source: str) -> set[int]:
    """Return the code points the given Mini App source strips from text edges."""


def _assert_edge_space_parity(source: str) -> None:
    """Fail unless the source strips exactly the ``str.isspace()`` code points."""


def test_miniapp_edge_spaces_match_str_isspace() -> None:
    _assert_edge_space_parity(_SOURCE.read_text(encoding="utf-8"))
```

- The source path is resolved from the test file, so it does not depend on the working
  directory.
- The Python set is
  `{code for code in range(sys.maxunicode + 1) if chr(code).isspace()}`.
- The source goes to Node on stdin. The process has `timeout=20`, and loading the script
  inside `vm` has its own shorter limit. Both are bounded under the 30 s test limit.

### Failure behaviour and messages

Every case below fails the test. None of them skips.

| Case                      | Message                                                     |
| ------------------------- | ----------------------------------------------------------- |
| `shutil.which` finds none | `node is required for this check and was not found on PATH` |
| Source file missing       | `FileNotFoundError` naming the path                         |
| Harness exits non-zero    | `cannot read the Mini App set:` plus the full Node stderr   |
| Node exceeds the limit    | `subprocess.TimeoutExpired`                                 |
| `partial` is not empty    | `stripped on one edge only: U+....`                         |
| Stripped set is empty     | `Mini App edge-space set is empty`                          |
| Sets differ               | Both directions in one message, as shown below              |

```text
Mini App edge spaces differ from str.isspace() (Python 3.x.y, Unicode a.b.c)
only in the Mini App: U+FEFF ZERO WIDTH NO-BREAK SPACE
only in Python: U+3000 IDEOGRAPHIC SPACE
Fix PYTHON_SPACES in wishenka/web/static/miniapp.js; str.isspace() is the reference.
```

Code points are sorted. `unicodedata.name(char, "<unnamed>")` supplies names, because
control characters have none. An empty direction is printed as `none`.

### Patterns and justification

- **Characterization by probing:** the test observes the shipped function, so it keeps no
  second copy and survives a change in how the set is written.
- **Fail closed:** a missing tool, function, or set is a failure, so the gate cannot report
  parity that it did not check.
- **Smallest change:** one test file and one test, with no exception list.

### Limits

- The guard covers `stripEdgeSpaces`. It does not check that each form still calls it.
- A rename of `stripEdgeSpaces`, or a new top-level DOM call in `miniapp.js`, makes the
  test fail until the harness is updated. This is intended to be loud.
- Each run covers only its own Python version: 3.12 in CI, 3.13 locally.

## Q&A

- **Why does a missing Node fail instead of skip?** A skipped guard looks green and checks
  nothing. A developer without Node will see this one test fail with the reason.
- **Does CI need `actions/setup-node`?** Not in this design. The task is test-only, and a
  runner without Node would turn the gate red rather than hide the gap.
- **Does Node's Unicode version matter?** The set is an explicit list and the probe covers
  every code point, so the result does not rely on Node's own whitespace rules unless the
  app starts to use them. In that case the test checks what that Node version does.
- **Why not add permanent mutation tests?** Definition of Done asks for one test. The
  one-off proof covers the guard's failure paths without more code to maintain.

### Open questions

None blocks Step 3. Each has a proposed default, used above.

1. Should CI pin Node explicitly with `actions/setup-node`? Proposed: no, not in this task.
2. Python 3.12 parity remains unverified until CI runs. Proposed: accept; a difference
   there is a new finding to report.

### Links

- [GitHub runner image, Ubuntu 24.04][runner]
- [CPython correction of the `str.isspace()` documentation][bpo]

[runner]: https://github.com/actions/runner-images/blob/main/images/ubuntu/Ubuntu2404-Readme.md
[bpo]: https://bugs.python.org/issue36502
