# WISHENKA-360: Technical Debt Analysis

## Shortcuts Taken

No shortcuts or temporary workarounds were introduced in `WISHENKA-360`.

- Instead of expanding the brittle regex in `tests/test_browser_prerequisites.py`, the implementation uses Python's standard library `html.parser.HTMLParser` (`_HttpsScriptParser` and `_extract_https_script_srcs`), which handles arbitrary attribute ordering, whitespace/newlines, quote styles, and HTML comments without adding external dependencies.
- All changes are scoped to `tests/test_browser_prerequisites.py`, leaving production code (`wishenka/`), `wishenka/web/templates/base.html`, and `tests/browser_cdp.py` untouched as required.

## Code Quality Issues

No blocking or material code quality issues were found in the `WISHENKA-360` changes:

- **Test-suite hygiene (timeout markers)**: `tests/test_browser_prerequisites.py` declares module-level `pytestmark = pytest.mark.timeout(30)` (line 34). Both `test_browser_cdp_urls_match_base_template` and the newly added `test_extract_https_script_srcs_handles_attributes_before_src` inherit this explicit timeout marker. No unbounded waits or network calls exist.
- **Minor observation (non-blocking, pre-existing)**: `test_browser_cdp_urls_match_base_template` resolves `base.html` via `Path(__file__).resolve().parent.parent / ...` rather than reusing the module-level `ROOT` constant (`tests/test_browser_prerequisites.py:50`). This is pre-existing from `WISHENKA-145` and harmless.
- **Template assumption (non-blocking)**: `_extract_https_script_srcs` parses `base.html` as static HTML without evaluating Jinja2 control-flow blocks (`{% if ... %}`). This matches the current `base.html` structure where external `<script>` tags are unconditional, and is intentional for a lightweight offline test helper.

## Missing Tests

Core behavior and edge cases are covered:

- `test_extract_https_script_srcs_handles_attributes_before_src` verifies attributes before `src` (`defer`, `async crossorigin="anonymous"`), multiline `<script>` tags, single-quoted `src`, and negative cases (local `/static/app.js`, inline `<script>`, and HTML comments).
- `test_browser_cdp_urls_match_base_template` verifies the actual `wishenka/web/templates/base.html` against `tests/browser_cdp.py`.
- Minor uncovered cases (low risk, non-blocking): uppercase tag/attribute names (`<SCRIPT SRC=...>`, handled by `HTMLParser` lowercasing) and `http://` vs `https://` scheme filtering beyond `/static/...`.

## Performance Concerns

None. Parsing `base.html` and small HTML test strings with `html.parser.HTMLParser` runs in sub-millisecond time in-memory with no I/O beyond reading `base.html`.

## Follow-up Tasks

No follow-up tasks or Jira Debt issues are required for `WISHENKA-360`.
