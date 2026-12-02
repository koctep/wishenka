# WISHENKA-425: Developer Documentation Summary

## Updated Files

- [doc/dev/items.md](file:///home/src/doc/dev/items.md)
  - **Overview (Marketplace Recognition)**: Added **Carrefour** (`WISHENKA-425`) describing `carrefour.es` / `www.carrefour.es`, `.../<id>/p` path matching, `R-...` / `VC4A...` / SKU IDs, 1P/3P variant allowlist, `store_name_overrides_page=True`, `strict_pricing=True`, and excluded subdomains/regions.
  - **Single-pass `_identify` -> `clean_url` pattern**: Added `CarrefourRule` and `_CARREFOUR_HOSTS` alongside the other built-in rules sharing `_parse_safe_path_url`, `_parse_allowed_url`, `_filter_variant_params`, and `_log_url_cleaned`.
  - **Marketplace Rule Reference (`CarrefourRule`)**: Documented hosts (`carrefour.es`, `www.carrefour.es`), `_CARREFOUR_NON_PRODUCT_PREFIXES`, `_CARREFOUR_SLUG_RE`, `_CARREFOUR_R_ID_RE` / `_CARREFOUR_VC4A_ID_RE` / `_CARREFOUR_NUM_ID_RE`, `_CARREFOUR_VARIANT_KEYS` & `_CARREFOUR_VARIANT_VAL_RE`, URL canonicalization to `https://www.carrefour.es/.../p`, `store_name="Carrefour"` override for 3P sellers, `strict_pricing=True`, anti-bot fallback, `product_identity`, generic fallback, `marketplace_url_cleaned` logging, and idempotence.
  - **Always-on built-in rules (`_BUILTIN_RULES`)**: Added `CarrefourRule()` and Carrefour to the list of always-on rules.
  - **Reference Marketplace Cassette Catalog (`tests/cassettes/marketplaces/`)**: Verified `39` `.yaml` files on disk (`10` sanitized + `29` synthetic across `19` stores) and added `carrefour_product_1p.yaml`, `carrefour_product_3p.yaml`, and `carrefour_antibot.yaml`.
  - **Troubleshooting — Section 5o (`Known limitations of Carrefour support`)**: Documented unverified live `carrefour.es` 1P/3P responses, short-link redirects, HTML/JSON-LD markup, and offer/variant query keys ([WISHENKA-491](https://pypost.atlassian.net/browse/WISHENKA-491)), lack of Carrefour-specific `CHALLENGE_SIGNATURES` (`WISHENKA-444`/`445`/`455`/`456`), shared marketplace debt (`WISHENKA-457`/`458`/`459`/`462`), and `tests/test_carrefour_support.py`.
  - **Troubleshooting — Section 6 (`Unresolved Product Pricing`)**: Added **Carrefour** (`WISHENKA-425`) strict pricing note.
- [ai-tasks/WISHENKA-425/00-roadmap.md](file:///home/src/ai-tasks/WISHENKA-425/00-roadmap.md)
  - Marked Step 7 `[x]` and Step 8 `[/]` with sub-items for `doc/dev/items.md` and `70-dev-docs.md`.
