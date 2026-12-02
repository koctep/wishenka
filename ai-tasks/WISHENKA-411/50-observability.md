# WISHENKA-411: Observability Implementation

## Logging Implementation

The items subsystem logs through module loggers (`wishenka.items.*`) with a human message plus an
`extra={"event": ...}` dict. The new AliExpress behavior follows the same convention. Behavior is
unchanged: only log calls were added in `parser.py` (Step 6); the service events listed below
were already emitted by Step 4 and are verified and covered by tests here.

### Already present (verified, covered by new tests)

- **INFO** `marketplaces.py` `AliExpressRule.clean_url` `marketplace_url_cleaned` (`url_domain=aliexpress`,
  `removed_params_count`, `removed_keys`): parameter names only, never values; emitted only when something was
  removed (the allowlisted `sku_id` is kept and not counted).
- **INFO** `service.py` `item_preview_non_product_link` (`url_domain`, `input_type`,
  `fallback_reason=not_a_product_link`): in-scope host, link is not a product page, network is skipped.
  No URL, path or query is logged.
- **WARNING** `service.py` `item_preview_redirect_rejected` (`url_domain`, `response_domain`, `input_type`,
  `fallback_reason=redirected_off_product`): redirect left the source product (other host, other product or
  non-product page). Only domains are logged, no product ids or URLs. A hop count is not logged: the fetcher follows
  redirects internally and the service sees only the final response, so there is no hop counter to report.
- **WARNING** `item_preview_anti_bot` and **INFO** `anti_bot_challenge_detected` (`status_code`, `url_domain`,
  `input_type`, `duration_ms`, `fallback_reason`): the 200-OK captcha path uses `CHALLENGE_SIGNATURES`, which now
  holds `_____tmd_____`, `x5secdata`, `baxia-dialog`; verified that all three fire the existing events. The HTTP-error
  path (403/503) is the same code as before. No new anti-bot event was needed.
- **DEBUG** `marketplace_rule_matched` (`store_name`, `url_domain`): fires for the built-in `AliExpressRule` through
  `MarketplaceRegistry.get_rule`.
- **INFO** `parser.py` `metadata_extraction_completed` (pre-existing, see Notes).

### Added logs

All DEBUG in `parser.py` (`_log_strict_price_event`), only for strict-pricing hosts (AliExpress). Extra: `event`,
`url_domain`, `reason`. No prices, currencies, query values or page content. DEBUG because these are per-extraction
decisions that are common for variant products and would be noise at INFO.

- **DEBUG** `strict_price_dropped`, `reason=ambiguous_price`: the JSON-LD offers carried several distinct actual
  prices (range / list of offers); both price and currency are emptied.
- **DEBUG** `strict_price_dropped`, `reason=ambiguous_currency`: a price was found but no explicit currency (bare
  `$`, `¥`, no code); both fields are emptied. Not emitted when there was no price at all.
- **DEBUG** `strict_list_price_ignored`, `reason=list_price_ignored`: a list / strikethrough price specification
  was pruned from the offers before the price was chosen (the price is still reported).

### Log Structure

- Structured logs: yes (`extra` with `event`)
- Includes context: yes (domain, reason enum, counts, key names)
- Log levels: DEBUG, INFO, WARNING
- Never logged by the NEW events and the AliExpress URL-cleaning / non-product / redirect / anti-bot events: URLs
  with query values, parameter values, product ids, page content, titles, prices.

## Metrics Implementation

Not applicable: `grep -rniE "prometheus|statsd|opentelemetry|Counter\(" wishenka/items` finds no metrics
infrastructure in the items package. The events above can be aggregated from logs (`fallback_reason` by `url_domain`,
`strict_price_dropped` by `reason`).

## Monitoring Integration

- [ ] Prometheus metrics (N/A)
- [ ] Grafana dashboards (N/A)
- [ ] Alerting rules (N/A)
- [x] Log aggregation: structured `event` fields

## Validation Results

- [x] Logs are correctly formatted
- [x] Metrics are collected correctly (N/A)
- [x] Logging works in error scenarios (non-product link, off-product redirect, anti-bot 200 with each signature)
- [x] Large data structures are not logged
- [x] Metrics are available for monitoring (N/A)

Tests: `tests/test_aliexpress_support.py` section 25 (caplog, offline, module timeout 15 s). Assertions are scoped
to the specific records (event name, level, extra keys/values, and absence of price / query / product-id values in
`_record_text(record)`), not to `caplog.text`: ambiguous price, ambiguous currency (two inputs), list price ignored,
no strict events for clean extraction or other stores, URL cleaning (names, not values, sku not logged),
non-product link, redirect off product, anti-bot for each of the three signatures (both events).

Runs:
- `make analyze`: ruff, format, mypy clean (335 files).
- Targeted (aliexpress, amazon_es, marketplace_cassettes, international_currency_parsing, preview_supported_routes):
  791 passed.
- Full `make test`: 3448 passed, 2 skipped, 7 warnings in 202 s (previous Step 5 run: 3437 passed; +11 = new section 25 tests).

## Notes

- Pre-existing, not changed (already tracked as WISHENKA-448): INFO `metadata_extraction_completed` logs the parsed
  price and currency (`price=%s` in the message and `extra["price"]`), so every AliExpress extraction that yields a
  price logs it at INFO. The new events deliberately avoid this; tests assert on the new records only.
- `removed_keys` holds attacker-controlled parameter names, bounded by the URL length limit enforced earlier; same as the
  base rule and the Amazon.es rule, left unchanged.
