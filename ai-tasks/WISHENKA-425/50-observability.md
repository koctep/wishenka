# WISHENKA-425: Observability Implementation

## Logging Implementation

### Added Logs

`CarrefourRule` in `wishenka/items/marketplaces.py` (lines 1502–1565) reuses the standard marketplace structured logging pipeline without emitting PII, credentials, raw URLs, or parameter values:

- **INFO**: `wishenka/items/marketplaces.py` (`BaseMarketplaceRule._log_url_cleaned` at lines 224–245, called from `CarrefourRule.clean_url` at line 1564) — emits `event="marketplace_url_cleaned"` with `url_domain="carrefour"`, `removed_params_count`, and `removed_keys` whenever tracking or duplicate/invalid query parameters are stripped from an in-scope `carrefour.es` product URL. Parameter values and raw URLs are never logged.
- **DEBUG**: `wishenka/items/marketplaces.py` (`MarketplaceRegistry.get_rule` at lines 1680–1689) — emits `event="marketplace_rule_matched"` with `store_name="Carrefour"` and `url_domain="carrefour.es"` when `CarrefourRule` matches a URL or domain.
- **DEBUG (parser integration)**: `wishenka/items/parser.py` (`_log_strict_price_event` at lines 547–554) — because `CarrefourRule.strict_pricing = True` (line 1509), strict-pricing decisions emit `DEBUG` logs (`logger.debug`) for `strict_price_dropped` (`ambiguous_price`, `ambiguous_currency`), `strict_list_price_ignored` (`list_price_ignored`), and `bound_offer_price_dropped` with `url_domain` and `reason` only.
- **Pipeline logging (shared)**: `wishenka/items/fetcher.py` and `wishenka/items/service.py` already emit standard `DEBUG`/`INFO`/`WARNING`/`ERROR` logs for fetch retries, anti-bot/HTTP errors, and item parsing lifecycle; no Carrefour-specific additions are needed.

### Log Structure

Log format used:
- Structured logs: yes (`extra={...}` fields on standard Python `logging` records)
- Includes context: yes (`event`, `url_domain`, `store_name`, `removed_params_count`, `removed_keys`, `reason`)
- Log levels: `INFO`, `DEBUG` (and shared `WARNING`/`ERROR` in `fetcher.py` / `service.py`)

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
- [x] Logs are correctly formatted (`event="marketplace_url_cleaned"`, `url_domain="carrefour"`, `removed_params_count`, `removed_keys`)
- [x] Metrics are collected correctly (N/A)
- [x] Logging works in error / non-product / strict-pricing scenarios (`_log_strict_price_event` at `DEBUG` via `CarrefourRule.strict_pricing = True`; `MarketplaceRegistry.get_rule` emits `marketplace_rule_matched` at `DEBUG`)
- [x] Large data structures and secrets/values are not logged (verified by `test_clean_url_logs_removed_keys_with_carrefour_domain` in `tests/test_carrefour_support.py` lines 224–236: `"secret" not in caplog.text`)
- [x] `.venv/bin/pytest tests/test_carrefour_support.py -q` passed (`84 passed in 0.22s`)

## Notes

- No new production code or test changes were required in Step 6 because `CarrefourRule` already calls `self._log_url_cleaned(removed, url_domain="carrefour")`, sets `strict_pricing = True`, is registered in `_BUILTIN_RULES` (line 1583), and `tests/test_carrefour_support.py` already verifies `marketplace_url_cleaned` and secret redaction.
