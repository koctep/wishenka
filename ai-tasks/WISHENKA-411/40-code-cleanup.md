# WISHENKA-411: Code Cleanup Report

## Linter Fixes

- None needed: `ruff check`, `ruff format --check` and `mypy` were clean before and after.
- Removed two `# type: ignore[attr-defined]` in `wishenka/items/service.py`. `product_rule` is now
  narrowed with `isinstance(rule, BaseMarketplaceRule) and rule.requires_product_url`, so mypy
  sees `product_identity` directly. The `MarketplaceRule` Protocol is not extended, as the
  reviewer asked. Behavior is unchanged for the built-in rules: `AliExpressRule` is a
  `BaseMarketplaceRule` with `requires_product_url=True`, and other rules keep it `False`. The
  import of `BaseMarketplaceRule` was added to `service.py`.
- The remaining `type: ignore[union-attr]` (`self.cache.entries.pop`) predates this task and was left.

## Code Formatting

- [x] `make format` produced no diff (335 files already formatted)
- [x] Indentation and alignment: no issues
- [x] Line length (100): no issues

## Code Cleanup

- Removed unused imports: 0
- Removed unused variables: 0
- Removed commented-out code: none found
- Removed debug prints: none found
- Dead code: none found in the diff
- Duplication, naming and type hints reviewed: nothing changed. Moving `_host_accepted` and
  `_offers_price_is_ambiguous` was not needed.

## Docstrings and comments

- `extract_currency` docstring: it now says the `allow_ambiguous_symbols=False` mode is
  strict-mode only, and that `US $` is treated as USD there. In the default mode `$` already
  maps to USD, so `US $` resolves to the same value.
- `explicit_currency` docstring: documents the strict-mode purpose, the `US $` handling and the
  candidate order.
- `_lookup_rule` (`parser.py`): catches only `ImportError`. Added a one-line comment saying why
  that is enough, with no behavior change. Only the lazy import can fail, and `get_rule` does
  not raise.

## Validation Results

- [x] `make analyze`: ruff, ruff format and mypy all clean (335 files)
- [x] Targeted tests (aliexpress, amazon_es, marketplace_cassettes, international_currency_parsing, preview_supported_routes): 780 passed
- [x] Full `make test`: 3437 passed, 2 skipped, 7 warnings (216.9 s), exit 0
- [x] Tests untouched (all have the module-level timeout marker from Step 3)
- [x] No merge conflicts; syntax valid; types correct

## Notes

- `_host_accepted` uses `getattr(rule, "matches_host", None)` because externally loaded snapshot
  rules do not implement the hook. Keep it, for the same reason the Protocol was not extended.
