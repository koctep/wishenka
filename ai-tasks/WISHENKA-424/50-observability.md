# WISHENKA-424: Observability Implementation

## Logging Implementation

### Added Logs

`AppleRule` in `wishenka/items/marketplaces.py` reuses the standard marketplace structured logging pipeline (matching sibling rules `ZaraRule`, `ZalandoRule`, and `LegoRule`) without emitting PII, credentials, raw URLs, or parameter values:

- **INFO**: `wishenka/items/marketplaces.py` (`BaseMarketplaceRule._log_url_cleaned`, called from `AppleRule.clean_url`) — emits `event="marketplace_url_cleaned"` with `url_domain="apple"`, `removed_params_count`, and `removed_keys` whenever tracking or duplicate/invalid query parameters are stripped from an in-scope `apple.com/es/shop/...` URL. Parameter values and raw URLs are never logged.
- **DEBUG**: `wishenka/items/marketplaces.py` (`MarketplaceRegistry.get_rule`) — emits `event="marketplace_rule_matched"` with `store_name="Apple"` and `url_domain="apple.com"` when `AppleRule` matches a URL or domain.
- **DEBUG (parser integration)**: `wishenka/items/parser.py` (`_log_strict_price_event`) — because `AppleRule.strict_pricing = True`, ambiguous prices (`ambiguous_price`), ambiguous currencies (`ambiguous_currency`), and ignored list prices (`list_price_ignored`) emit `strict_price_dropped` / `strict_list_price_ignored` structured events with `url_domain` and `reason` only.

### Log Structure

Log format used:
- Structured logs: yes (`extra={...}` fields on standard Python `logging` records)
- Includes context: yes (`event`, `url_domain`, `store_name`, `removed_params_count`, `removed_keys`, `reason`)
- Log levels: `INFO`, `DEBUG` (and `strict_price_dropped` / `strict_list_price_ignored` integration in `wishenka/items/parser.py`)

## Metrics Implementation (if applicable)

Not applicable — the project does not expose Prometheus/StatsD metrics for individual marketplace rules; observability is provided via structured logs.

## Monitoring Integration

Integration with monitoring systems:
- [ ] Prometheus metrics (N/A for marketplace rules)
- [ ] Grafana dashboards (N/A)
- [ ] Alerting rules (N/A)
- [x] Structured log aggregation (standard `wishenka.items` logger with `event` field)

## Validation Results

Validation results:
- [x] Logs are correctly formatted (`event="marketplace_url_cleaned"`, `url_domain="apple"`, `removed_params_count`, `removed_keys`)
- [x] Metrics are collected correctly (N/A)
- [x] Logging works in error / non-product / strict-pricing scenarios (`strict_price_dropped` via `AppleRule.strict_pricing = True`; `MarketplaceRegistry.get_rule` emits `marketplace_rule_matched`)
- [x] Large data structures and secrets/values are not logged (verified by `test_clean_url_logs_removed_keys_with_apple_domain` in `tests/test_apple_support.py`: `"secret" not in caplog.text`)
- [x] `.venv/bin/pytest tests/test_apple_support.py -q` passed (92 passed in 0.22s)

## Notes

- No production code or test changes were required in Step 6 because `AppleRule` already implemented `self._log_url_cleaned(removed, url_domain="apple")`, `strict_pricing = True`, and `_BUILTIN_RULES` registration, and `tests/test_apple_support.py` already verified `marketplace_url_cleaned` and secret redaction.
