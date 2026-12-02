# WISHENKA-465: Technical Debt Analysis

## Shortcuts Taken

1. **Preserved rule-specific query/validation differences via `_filter_variant_params` flags (`wishenka/items/marketplaces.py`, lines 177-222)**:
   - `AmazonEsRule` does not log duplicate `th`/`psc` keys as removed (`dedup_as_removed=False`) and applies no value regex, whereas `AliExpressRule` (`_ALIEXPRESS_VARIANT_VALUE_RE.match`) and `TemuRule` (`_TEMU_VARIANT_VALUE_RE.fullmatch`) log duplicate or invalid `sku_id`/`skuid` keys as removed.
   - Supporting both modes via `canonical_key`, `dedup_as_removed`, and `skip_once` was an intentional trade-off to guarantee 100% behavioral and log parity without altering input-validation semantics (which are tracked separately in `WISHENKA-462`).
2. **Kept `MiraviaRule`-specific parsing and policy boundaries (`wishenka/items/marketplaces.py`, lines 555-626)**:
   - `MiraviaRule` now shares `exact_domain_match`, `allowed_hosts`, and `_log_url_cleaned`, and performs single-pass `urlsplit` via `_identify`. However, `MiraviaRule.accepts_url` and `MiraviaRule._identify` still call `urlsplit` directly rather than `_parse_allowed_url` because Miravia's ASCII/length/scheme/denylist rules differ from the other three rules and were intentionally kept out of scope.

## Code Quality Issues

1. **Cross-rule naming of `_temu_slug_is_safe` (`Low` priority)**:
   - `wishenka/items/marketplaces.py` (line 448): `_temu_slug_is_safe` is a module-level helper used by both `TemuRule._identify` (line 498) and `MiraviaRule._identify` (line 586), but its name still suggests it is Temu-only. Renaming it to a store-agnostic name (e.g. `_slug_is_safe`) would better reflect its shared role.
2. **Dual-mode branching in `BaseMarketplaceRule._filter_variant_params` (`Low` priority)**:
   - `wishenka/items/marketplaces.py` (lines 177-222): The helper handles both multi-key allowlisting (`canonical_key is None`) and single-canonical-key selection (`canonical_key is not None`) in one method. If future marketplace rules introduce additional variant-filtering patterns, splitting into two smaller helpers would keep complexity low.

## Missing Tests

- **Timeout markers**: No BLOCKER. `tests/test_wishenka_465_shared_helpers_repro.py` defines `pytestmark = pytest.mark.timeout(15)`, and all 6 marketplace test files (`954 passed` in Step 5) include explicit timeout markers.
- **Coverage gaps (`Low` priority)**: `BaseMarketplaceRule._parse_allowed_url` and `_filter_variant_params` are thoroughly exercised through `AmazonEsRule`, `AliExpressRule`, `TemuRule`, and `MiraviaRule` (14 tests in `tests/test_wishenka_465_shared_helpers_repro.py` plus 940 existing marketplace tests), though direct unit tests for `BaseMarketplaceRule._parse_allowed_url` with `allowed_hosts=None` do not exist.

## Performance Concerns

- None. Refactoring `AliExpressRule`, `TemuRule`, and `MiraviaRule` to return parsed URL/query data from `_identify` eliminated redundant `urlsplit`/`urlparse` and `parse_qsl` calls during `clean_url`.
- Cross-layer `MarketplaceRegistry` call-count orchestration across `service.py` and `parser.py` remains out of scope and is tracked separately in `WISHENKA-451`.

## Follow-up Tasks

- **`Low` — Rename `_temu_slug_is_safe` to a store-agnostic helper**: Rename `_temu_slug_is_safe` in `wishenka/items/marketplaces.py` (and update callers in `TemuRule._identify` and `MiraviaRule._identify`) to clarify that it is shared with `MiraviaRule` (Jira: [WISHENKA-471](https://pypost.atlassian.net/browse/WISHENKA-471)).
- **Step 8 (current task) — Update `doc/dev/items.md`**: Document `BaseMarketplaceRule`'s declarative flags (`exact_domain_match`, `allowed_hosts`) and protected helpers (`_parse_allowed_url`, `_filter_variant_params`, `_log_url_cleaned`) in `doc/dev/items.md` during Step 8 of `WISHENKA-465`.
- **Tracked separately (no new ticket needed)**:
  - Input-validation alignment (`match` vs `fullmatch`, Amazon `th`/`psc` validation) — `WISHENKA-462`.
  - Cross-layer `MarketplaceRegistry` call-count orchestration — `WISHENKA-451`.
  - Externalizing hard-coded store allowlists/patterns — `WISHENKA-452`.
