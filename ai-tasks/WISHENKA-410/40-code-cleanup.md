# WISHENKA-410: Code Cleanup Report

## Linter Fixes

- `make analyze` (ruff lint, ruff format check, mypy) was clean on the Step 4 diff before any edit.
- One transient E501 (comment over 100 chars) was introduced by a new comment and fixed immediately.

## Code Formatting

- [x] Automatic formatting: ruff format check reports all 334 files formatted
- [x] Indentation and alignment: no changes needed
- [x] Line length: within 100 characters

## Code Cleanup

Reviewed `wishenka/items/marketplaces.py`, `parser.py`, `service.py`,
`tests/test_amazon_es_support.py` and the two cassettes. Behavior unchanged.

- Removed unused imports: 0 (none found)
- Removed unused variables: 0
- Removed commented-out code / debug prints: none present
- Naming/comments (no behavior change):
  - `marketplaces.py`: comment on `_ = parts.port` (raises ValueError on malformed port, handled by
    the generic fallback); comment on `_BUILTIN_RULES` (always-on, consulted before snapshot rules).
  - `parser.py`: comments on the two lazy `marketplaces` imports (circular dependency).
- Test file:
  - `AMAZON_URL` was a duplicate literal of `CANON`; now `AMAZON_URL = CANON`.
  - `test_amazon_ambiguous_price_is_none` had an awkward `if not extra` branch; the HTML is now
    parametrized directly (same two cases, same assertion, ids kept).

## Validation Results

- [x] Targeted tests: `tests/test_amazon_es_support.py`, `tests/test_marketplace_cassettes.py`,
  `tests/test_international_currency_parsing.py` -> 537 passed
- [x] Full `make test`: 3211 passed, 2 skipped
- [x] All tests have explicit timeout markers (`pytestmark = pytest.mark.timeout(15)`)
- [x] No merge conflicts
- [x] Syntax valid; mypy: no issues in 334 source files

## Notes

- The two near-identical lazy-import try/except blocks in `parser.py` (`derive_store_name`,
  `_is_amazon_es`) were left as is: merging them would be a structural change beyond cleanup.
- No tests were weakened or removed.
