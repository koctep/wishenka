# WISHENKA-418: Observability Implementation

## Logging Implementation

### Added Logs

No new logging code was required; `IkeaRule` in `wishenka/items/marketplaces.py` reuses the existing marketplace observability hooks and matches sibling rules (`MediaMarktRule`, `DecathlonRule`):

- **INFO**: `IkeaRule.clean_url` → `BaseMarketplaceRule._log_url_cleaned` (`wishenka/items/marketplaces.py`) — emits `marketplace_url_cleaned` when non-empty tracking/noise query parameters are stripped (`url_domain="ikea"`, `removed_params_count`, `removed_keys`). Only parameter keys are logged; raw URLs, parameter values, and PII are excluded.
- **DEBUG**: `MarketplaceRegistry.get_rule` (`wishenka/items/marketplaces.py`) — emits `marketplace_rule_matched` when an `ikea.com` / `www.ikea.com` URL matches `IkeaRule` (`store_name="IKEA"`, `url_domain="ikea.com"`).
- **DEBUG**: `wishenka/items/parser.py` (`_log_strict_price_event`) — with `IkeaRule.strict_pricing = True`, emits `strict_price_dropped` (`url_domain`, `reason` enum such as `"ambiguous_price"` or `"ambiguous_currency"`) and `strict_list_price_ignored` (`url_domain`, `reason="list_price_ignored"`) without logging raw price values.

### Log Structure

- Structured logs: yes (`extra={...}` fields on `wishenka.items` logger records)
- Includes context: yes (`event`, `url_domain`, `store_name`, `removed_params_count`, `removed_keys`, `reason`)
- Log levels: `INFO`, `DEBUG`

## Metrics Implementation (if applicable)

### Performance Metrics

No new metrics were added; existing HTML metadata extraction timing (`metadata_extraction_completed` with `duration_ms` in `wishenka/items/parser.py`) covers IKEA pages.

### Business Metrics

- Not applicable (no separate metrics backend configured for marketplace rules).

### System Health Metrics

- Not applicable.

## Monitoring Integration

Integration with monitoring systems:
- [ ] Prometheus metrics
- [ ] Grafana dashboards
- [ ] Alerting rules
- [ ] Log aggregation (ELK, Loki, etc.)

## Validation Results

Validation results:
- [x] Logs are correctly formatted — verified by `test_clean_url_logs_removed_keys_with_ikea_domain` in `tests/test_ikea_support.py` (`marketplace_url_cleaned`, `url_domain == "ikea"`, `removed_keys == {"utm_source", "q"}`)
- [x] Metrics are collected correctly — N/A (no new metrics added)
- [x] Logging works in error scenarios — strict pricing drop events (`strict_price_dropped`) are handled by `_log_strict_price_event` when `strict_pricing=True`
- [x] Large data structures are not logged — `test_clean_url_logs_removed_keys_with_ikea_domain` asserts parameter values (`"secret"`) are absent from `caplog.text`; raw URLs and offer objects are never logged
- [ ] Metrics are available for monitoring — N/A
- `.venv/bin/pytest tests/test_ikea_support.py -q`: 68 passed in 0.20s.

## Notes

- No production code or test files were modified during Step 6 because `IkeaRule` already integrated `BaseMarketplaceRule._log_url_cleaned` and `strict_pricing = True` in Step 4.
