# WISHENKA-412: Code Cleanup Report

## Linter Fixes

- None needed: `ruff check`, `ruff format --check` and `mypy` were clean before and after.

## Code Formatting

- [x] `make format` produced no diff (336 files already formatted)
- [x] Indentation and alignment: no issues
- [x] Line length (100): no issues

## Code Cleanup

- Removed unused imports: 0
- Removed unused variables: 0
- Removed commented-out code: none found
- Removed debug prints: none found
- Dead code: none found. All `_TEMU_*` constants are used; `_identify` is used by both
  `product_identity` and `clean_url`.
- Naming and constant grouping: `_TEMU_HOSTS`, `_TEMU_*_PATH_RE`, `_TEMU_VARIANT_KEYS` and
  `_TEMU_VARIANT_VALUE_RE` follow the `_ALIEXPRESS_*` scheme. `_TEMU_LOCALE` and
  `_TEMU_GOODS_ID_RE` are Temu-specific and kept. `__all__` order is alphabetical (`TemuRule`
  between `OzonRule` and `WildberriesRule`). `_BUILTIN_RULES` is registered last.
- Imports (blocker fix TD-1): `unquote_to_bytes` and `urlparse` were added to the existing `urllib.parse` import (slug escape validation; `;params` are split off the path). New helper `_temu_slug_is_safe` and constants `_TEMU_SLUG_RE`, `_TEMU_BAD_PCT_RE`, `_TEMU_UNRESERVED_BYTES`, `_TEMU_SLUG_MAX_LEN` follow the same naming scheme; all are used.

## Docstrings and comments (comments only, no behavior change)

- Added comments above the `_TEMU_*` constants. They explain `[0-9]` instead of `\d` (non-ASCII
  digits), `\Z` instead of `$` (a trailing newline such as `%0A`), the two accepted path forms,
  the optional locale segment, and that `fullmatch` makes anchors unnecessary.
- `TemuRule` docstring: now lists the accepted forms (`/<slug>-g-<id>.html`,
  `/goods.html?goods_id=<id>`), the hosts, the locale prefix (`fr/`, `pt-br/`) and the 8-20 ASCII
  digit id.
- `_identify` docstring: documents the second tuple element (the safe user slug, possibly empty,
  for the slug form, or None for the `goods.html?goods_id=` form; unsafe slugs return None).
- `clean_url` docstring: documents the `sku_id`/`skuId` rule (1-20 ASCII digits, first one wins),
  that the user's path form and slug are kept (locale dropped, `goods_id` kept in the query form),
  dropping of other parameters (key names only in the log) and the generic fallback for non-product
  links and unsafe slugs.

## Validation Results

- [x] `make analyze`: ruff, ruff format and mypy clean (336 files)
- [x] Targeted tests (temu, aliexpress, amazon_es, marketplace_cassettes,
  international_currency_parsing, preview_supported_routes): 1050 passed
- [x] Full `make test`: 3707 passed, 2 skipped, 7 warnings (245.7 s), exit 0; no leftover test
  processes
- [x] Tests and cassettes untouched (module-level `pytest.mark.timeout(15)` from Step 3)
- [x] No merge conflicts; syntax valid; types correct

## Notes (observations for Step 7, no code changed)

- The `matches`/`matches_host` bodies, the `marketplace_url_cleaned` log block and the
  `urlsplit` plus `parse_qsl` preamble are now copied across three rules (AmazonEs, AliExpress,
  Temu). A shared helper on `BaseMarketplaceRule` (`_log_cleaned(domain, removed)` and an
  exact-host `matches`) would remove about 25 lines per rule.
- `AliExpressRule` uses `\d` with `$` and `re.match`. `TemuRule` is stricter (ASCII digits,
  `\Z`, `fullmatch`). Consider aligning AliExpress and Amazon.es in a separate task.
- `clean_url` parses the query twice, once in `_identify` and once itself. This is negligible
  and was left to avoid changing the structure.
