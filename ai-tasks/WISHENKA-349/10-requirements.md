# WISHENKA-349: Lock the Mini App edge-space set to Python `str.isspace()`

## Goals

A wishlist name must be judged the same way in the Mini App and on the server. Both remove
spaces from the edges of the name before they check that it is present and no longer than
255 code points. The server decides what a space is with Python `str.isspace()`. The Mini App
keeps its own handwritten copy of that list.

The two agree today, but nothing reports it if they stop agreeing. The goal is that such a
difference is found by the project's automated checks before users meet it. A difference
could make the Mini App:

- refuse a name that the server would accept, or send one that the server refuses;
- send a name, description, or event title that differs from what the server would keep.

This is technical debt (Jira type Debt, priority Low, 2 SP). It is not a product ceiling and
not a blocker. Source: follow-up 1 of `ai-tasks/WISHENKA-320/60-tech-debt.md`.

## Programming Language

Python, for the new automated test. The Mini App list is written in JavaScript. It is read by
the check and is not expected to change.

## User Stories

- As a wishlist owner or administrator, I want the Mini App and the server to treat edge
  spaces alike, so that a name I save is accepted and kept the same way on create and edit.
- As a developer, I want an automated check to fail when the two space lists differ, so that
  a Python upgrade or a Mini App edit cannot split them unnoticed.

## Definition of Done

1. One automated test compares the Mini App edge-space set with the characters for which
   Python `str.isspace()` is true.
2. Both sides are taken over the same code-point range. The range misses no character that
   either side treats as a space.
3. The Mini App side comes from the set that the shipped Mini App really uses. A second
   handwritten copy inside the test does not count.
4. The Python side comes from the interpreter that runs the test, not from a stored list.
5. The test fails for a difference in either direction: a character only in the Mini App set,
   or only in the Python set.
6. A failure identifies the differing code points.
7. The test fails, and does not pass or skip silently, if the Mini App set cannot be found or
   is empty.
8. The test passes on the current code and runs as part of the normal quality gate.
9. The test has an explicit time limit, as the project's testing rules require.
10. Product behavior does not change.

## Task Description

### Current state

Checked against commit `cd17aa2`:

- The Mini App set is `PYTHON_SPACES` in `wishenka/web/static/miniapp.js`. It is used for the
  name on create and edit, and for the description and event title.
- The recent frontend split (`WISHENKA-300`) concerned `settings.js`. The set and the
  trimming that uses it are still in `miniapp.js`.
- The server rule is in `wishenka/wishlists/name_contract.py`.
- No existing test compares the whole set with Python.
- On Python 3.13.5 (Unicode 15.1.0), over `U+0000..U+10FFFF`, the set and `str.isspace()`
  each hold 29 code points with no difference. The characters removed by the server's
  trimming are the same 29.
- The invisible marks are the same on both sides. `U+FEFF` is a space on neither side.

The ticket's premise therefore holds. This task adds a guard; it does not fix a defect.

### Scope

In scope:

- one automated test for parity of the edge-space set.

Out of scope:

- any change to the name rule, the length limit, or what users see;
- a ceiling for description or event title;
- parity of the invisible-mark lists;
- replacing the handwritten set with a shared or generated source;
- changing the Python version used locally, in the Dockerfile, or in CI.

### Non-functional requirements

- The test is deterministic and needs no network, browser, or database content.
- It stays quick enough not to affect the quality gate noticeably.

### Constraints and assumptions

- Local development runs Python 3.13.5. The Dockerfile and CI use Python 3.12. The test must
  be valid on both, so it must not depend on the results of one version.
- Parity on Python 3.12 is assumed, not verified: no 3.12 interpreter was available locally.
- The test guards the Python version it runs on. The CI run covers 3.12, the version used in
  production. A local run covers 3.13.
- If the two lists are found to differ on a supported version, that is a new finding to
  report, not something this test may hide with an exception list.
- The current code already satisfies parity, so a new test is expected to pass at once.
  Whether Step 3 is `N/A` is decided at that step.

### Main entities

| Entity                | Business meaning                                                  |
| --------------------- | ----------------------------------------------------------------- |
| Wishlist name         | Required text, 1 to 255 code points after edge spaces are removed |
| Optional details      | Description and event title; blank means unset                    |
| Mini App space set    | The characters the Mini App removes from text edges               |
| Server space rule     | The characters Python treats as spaces; the reference             |

### Use cases

1. **Lists agree.** A developer or CI runs the quality gate and the test passes.
2. **Python changes.** An upgraded interpreter treats a different set of characters as spaces.
   The test fails and names them.
3. **Mini App changes.** Someone adds a character to the set or removes one. The test fails
   and names it.

## Q&A

- **Why is this needed?** Create and edit share one name rule (`WISHENKA-320`), but the Mini
  App repeats it by hand. Without a check, the copy can drift from the server unnoticed.
- **How does the ticket suggest comparing them?** By building a string from the JavaScript set
  and one from `str.isspace()` over the same code-point range. The exact technique belongs to
  the later steps.
- **Which side is correct if they differ?** The server rule, `str.isspace()`.

### Open questions

None of these blocks Step 2. Each has a proposed default, used above.

1. Which code-point range? Proposed: all of Unicode, `U+0000..U+10FFFF`.
2. Should the invisible-mark lists get the same guard? Proposed: no, the ticket asks only for
   the space set. They match today.
3. Is CI coverage enough for Python 3.12? Proposed: yes, no local 3.12 run is required.
