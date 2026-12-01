# WISHENKA-410: Observability Implementation

## Logging Implementation

The items subsystem logs through module loggers (`wishenka.items.*`) with a human message plus an
`extra={"event": ...}` dict. No metrics library exists in `wishenka/items`; the new behavior
follows the same log-event convention and adds no metrics.

### Already adequate (existing events, no change)

- **DEBUG** `marketplaces.py` `marketplace_rule_matched` (`store_name`, `url_domain`): now also fires
  for `AmazonEsRule`, since built-in rules go through `MarketplaceRegistry.get_rule`.
- **INFO** `marketplaces.py` `AmazonEsRule.clean_url` `marketplace_url_cleaned` (`url_domain=amazon.es`,
  `removed_params_count`, `removed_keys`): parameter names only, never values, same shape as the base rule.
  Emitted only when something was removed.
- **WARNING/INFO** `service.py` `item_preview_anti_bot` and `anti_bot_challenge_detected`
  (`status_code`, `url_domain`, `fallback_reason`, `duration_ms`): both the HTTP-error path and the
  200-OK captcha path use the new Amazon `CHALLENGE_SIGNATURES`, so Amazon challenges are already
  reported. Only the domain is logged, not the URL or the body.
- **WARNING** `parser.py` `amazon_fallback_skipped` (with traceback): fallback extraction crash, already present.
- **INFO** `parser.py` `metadata_extraction_completed` (`has_title`, `has_price`, `currency`, ...): already
  covers the result of the extraction, including EUR defaulting.
- `currency_fallback_default` (DEBUG) now reports the effective default currency (EUR for Amazon.es).

### Added logs

- **DEBUG** `parser.py` `amazon_fallback_applied` (`url_domain`, `filled_fields`): the Amazon.es fallback
  layer ran; names which fields (`title`/`price`/`image`) it filled. Field names only, no values (this event logs no price).
- **DEBUG** `parser.py` `amazon_price_ambiguous` (`candidates_count`, `is_range`): the main price was
  dropped because it was a range or had several candidates. No price text is logged by this event. DEBUG because it
  is expected for variant products and would be noise at INFO.

### Log Structure

- Structured logs: yes (`extra` with `event`)
- Includes context: yes (domain, counts, field names)
- Log levels: DEBUG, INFO, WARNING
- Never logged by the NEW events (`amazon_fallback_applied`, `amazon_price_ambiguous`) and by the Amazon
  URL-cleaning / anti-bot events (`marketplace_url_cleaned`, `item_preview_anti_bot`,
  `anti_bot_challenge_detected`): URLs with query values, parameter values, page content, titles, prices.
- Known pre-existing item (not changed by this task, to be listed in Step 7 tech debt): the INFO event
  `metadata_extraction_completed` (`parser.py`) logs the parsed price (`price=%s` in the message and
  `extra["price"]`), so every Amazon.es extraction logs a price at INFO.

## Metrics Implementation

Not applicable: no metrics infrastructure in `wishenka/items`; events above are aggregable from logs
(`anti_bot_challenge_detected` by `url_domain`, `marketplace_url_cleaned`).

## Monitoring Integration

- [ ] Prometheus metrics (N/A)
- [ ] Grafana dashboards (N/A)
- [ ] Alerting rules (N/A)
- [x] Log aggregation: structured `event` fields

## Validation Results

- [x] Logs are correctly formatted
- [x] Metrics are collected correctly (N/A)
- [x] Logging works in error scenarios (antibot cassette, `amazon_fallback_skipped` already present)
- [x] Large data structures are not logged
- [x] Metrics are available for monitoring (N/A)

Tests (`tests/test_amazon_es_support.py`, section 12, caplog-based, offline, bounded by the module
15 s timeout): fallback event (message and extra values) lists field names and no price; ambiguous price event
(message and extra values) without price text (assertions are scoped to these records, not to the
pre-existing `metadata_extraction_completed` price log); no Amazon events for non-Amazon hosts; `marketplace_url_cleaned` has param names, not values
(`secret-21` absent); anti-bot event carries domain and reason only.

## Notes

- `removed_keys` is attacker-controlled (parameter names) but bounded by the URL length limit
  enforced earlier in validation; same behavior as the base rule, so left unchanged.
- Behavior is unchanged: only DEBUG log calls were added in `parser.py`.
