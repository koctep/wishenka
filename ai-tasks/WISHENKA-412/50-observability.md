# WISHENKA-412: Observability Implementation

## Logging Implementation

The items subsystem logs through module loggers (`wishenka.items.*`) with a human message plus an
`extra={"event": ...}` dict. `TemuRule` reuses the generic infrastructure. Every claim below was verified in
the code. Result of the gap analysis: **no Temu-specific gap exists, so no production code was added or
changed in Step 6** (`git diff` of production code is unchanged since Step 5). The work of this step is
verification, documentation and caplog tests.

### Already present (verified, covered by new tests)

Line numbers (~L) are approximate as of this commit; the function/event name is authoritative.

- **INFO** `TemuRule.clean_url` (marketplaces.py ~L462-473), event `marketplace_url_cleaned`. Extra: `url_domain="temu"`
  (a literal, not the host; neither `temu.com` nor `www.temu.com` is reported), `removed_params_count`,
  `removed_keys`. Trigger: only when `removed` is non-empty. `removed` collects the parameter KEYS only
  (`removed.append(key)` in `TemuRule.clean_url`, ~L451); values are never read into the log call. The kept `sku_id` and, in the `goods.html` form, the kept `goods_id` keys are not in `removed` (the `goods_id` key is KEPT, not folded; a duplicate or conflicting `goods_id` is listed). Kept values never reach the log, and the product id appears only in the returned URL. The
  message is `Cleaned %d parameter(s) from Temu URL` (a count). Non-product links go to
  `super().clean_url` (generic rule, outside this task).
- **INFO** event `item_preview_non_product_link` in `ItemPreviewService` (service.py ~L182-192). Extra: `url_domain`, `input_type`,
  `fallback_reason=not_a_product_link`. Trigger: `rule.requires_product_url` (True for Temu) and
  `product_identity(...) is None` (`product_identity` call ~L181, trigger `if` ~L182); network is skipped. No URL, path or query is logged.
  `url_domain` is `temu.com` for both hosts.
- **WARNING** event `item_preview_redirect_rejected` in `ItemPreviewService` (service.py ~L464-474). Extra: `url_domain`, `response_domain`,
  `input_type`, `fallback_reason=redirected_off_product`. Trigger: the final response URL has a different
  `product_identity` than the source (other host, other product, non-product page). Only domains are logged.
- **WARNING** `item_preview_anti_bot` and **INFO** `anti_bot_challenge_detected` (service.py ~L382, ~L395, ~L491, ~L503): the generic anti-bot path. Temu adds no signatures (`CHALLENGE_SIGNATURES` unchanged,
  asserted in section 21), so nothing new fires. Not re-tested here (covered by section 21 behavior tests and the
  AliExpress section 25 for the shared code).
- **DEBUG** event `marketplace_rule_matched` in `MarketplaceRegistry.get_rule` (marketplaces.py ~L575-583) (`store_name`, `url_domain`): fires for `TemuRule`
  through `MarketplaceRegistry.get_rule` (generic, values are the store name and the domain).
- **DEBUG** `_log_strict_price_event` (parser.py ~L547-554) is called for every rule with `strict_pricing`, which
  `TemuRule` sets to True. Extra: `event`, `url_domain` (`temu.com`), `reason`. No prices, currencies or page
  content.
  - `strict_price_dropped`, `reason=ambiguous_price` (parser.py ~L701-703): several distinct actual prices.
  - `strict_list_price_ignored`, `reason=list_price_ignored` (parser.py ~L708-710): list/strikethrough price pruned.
  - `strict_price_dropped`, `reason=ambiguous_currency` (parser.py ~L852-854): price found, no explicit currency;
    not emitted when there was no price.
- **INFO** event `metadata_extraction_completed` (parser.py ~L873) (pre-existing, see Notes).

### Added logs

None. The generic events cover every Temu decision point (non-product link, off-product redirect, anti-bot,
ambiguous price/currency, list price, URL cleaning). A Temu-only event would duplicate them as noise.

### Log Structure

- Structured logs: yes (`extra` with `event`)
- Includes context: yes (domain, reason enum, counts, key names)
- Log levels: DEBUG, INFO, WARNING
- Scope of the "no values" statement: the events `marketplace_url_cleaned`, `item_preview_non_product_link`,
  `item_preview_redirect_rejected`, `strict_price_dropped`, `strict_list_price_ignored` never carry URLs with
  query, parameter values, product/sku/goods ids, prices or page content (asserted by tests). This does NOT
  extend to `metadata_extraction_completed` (see Notes).

## Metrics Implementation

Not applicable: `grep -rniE "prometheus|statsd|opentelemetry|Counter\(" wishenka/items` finds no metrics
infrastructure in the items package (verified, no output). The events can be aggregated from logs
(`fallback_reason` by `url_domain`, `strict_price_dropped` by `reason`).

## Monitoring Integration

- [ ] Prometheus metrics (N/A)
- [ ] Grafana dashboards (N/A)
- [ ] Alerting rules (N/A)
- [x] Log aggregation: structured `event` fields

## Validation Results

- [x] Logs are correctly formatted
- [x] Metrics are collected correctly (N/A)
- [x] Logging works in error scenarios (non-product link, off-product redirect, strict price cases)
- [x] Large data structures are not logged
- [x] Metrics are available for monitoring (N/A)

Tests: `tests/test_temu_support.py` section 28 (14 new tests, caplog, offline, module timeout 15 s). Assertions
are scoped to the specific records (event name, level, extra keys/values, absence of secret-looking values in
`_record_text(record)`), not to `caplog.text`. Secret-looking inputs: `secret-spm-val`, `secret-sess-val`,
`secret-refer-val`, sku `98765432109876`, goods id, `secret-q-val`, `secret-r-val`, prices `5.55`, `9.99`,
`12.34`, `77.77`, `20.20`, `12.12`.

- URL cleaning, both hosts x both link forms (slug+`sku_id`, `goods.html?goods_id`+`skuId`): `url_domain=temu`,
  count 3, keys `["spm", "_x_sessn_id", "refer_page_name"]`, no values, no sku/goods id, no host; nothing logged
  when nothing is removed (4 + 1 tests). Blocker fix TD-1: one more test checks that `goods_id` is not in `removed_keys` for the `goods.html` form and that no value (spm, id, sku) is logged.
- Non-product link, both hosts: INFO, `not_a_product_link`, `url_domain=temu.com`, no query/path (2).
- Redirect off product (to `m.temu.com`, other product), both hosts: WARNING, `url_domain=temu.com`,
  `response_domain=m.temu.com`, no ids or query values (2).
- Strict price events: ambiguous price, ambiguous currency (two inputs), list price ignored, each DEBUG with
  `url_domain=temu.com` and no values (4).
- Negative controls: clean Temu extraction (12.34 USD) and Ozon extractions emit no `strict_*` events (1).

Runs:
- `make analyze`: ruff, format, mypy clean (336 files).
- Targeted (temu, aliexpress, amazon_es, marketplace_cassettes, international_currency_parsing,
  preview_supported_routes): 1064 passed (was 1050 in Step 5; +14).
- Full `make test`: 3721 passed, 2 skipped, 7 warnings in 223 s (Step 5 run: 3707 passed; +14 = section 28 tests).

## Notes

- Pre-existing, not changed (tracked as WISHENKA-448): INFO `metadata_extraction_completed` logs the parsed
  price and currency (`price=%s` in the message and `extra["price"]`) for every store, so every Temu extraction
  that yields a price logs it at INFO. The strict-price events above deliberately avoid values; tests assert on
  those records only and make no claim about this one.
- `removed_keys` holds attacker-controlled parameter names, bounded by the URL length limit enforced earlier;
  same as the base, Amazon.es and AliExpress rules, left unchanged.
