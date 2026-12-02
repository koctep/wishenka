# WISHENKA-416: Observability Implementation

## Logging Implementation

Audit of `MediaMarktRule` (`wishenka/items/marketplaces.py`), `MarketplaceRegistry.get_rule` (`wishenka/items/marketplaces.py`), and `ItemPreviewService` (`wishenka/items/service.py`) for MediaMarkt flows shows that structured logging is already in place via the `wishenka.items` logger (`JsonFormatter` / `TextFormatter` in `wishenka/logging.py`), with no additional code changes required.

### Audited Logs

- **ERR** (`logger.error`):
  - `wishenka/items/service.py` (`ItemPreviewService.fetch_preview`): `item_metadata_parsing_error` — emitted when `HtmlMetadataExtractor.extract` raises an exception; includes `url_domain`, `input_type`, `duration_ms`, and `fallback_reason="http_error"`.
- **WARNING** (`logger.warning`):
  - `wishenka/items/service.py` (`ItemPreviewService.fetch_preview`):
    - `item_preview_invalid_url` — rejected/truncated or unsafe URL before cleaning/fetch (includes `input_type`, `duration_ms`, `fallback_reason="invalid_url"`; never logs raw URL or credentials).
    - `item_preview_route_rejected`, `item_preview_ssrf_blocked`, `item_preview_invalid_scheme`, `item_preview_response_too_large` — SSRF/transport/size guardrails (includes `url_domain`, `reason`, `duration_ms`, `fallback_reason`; uses `safe_target_url`).
    - `item_preview_timeout`, `item_preview_network_error`, `item_preview_http_error` — network/HTTP failures (includes `url_domain` / `response_domain`, `duration_ms`, `fallback_reason`).
    - `item_preview_anti_bot` — HTTP 403/429/503 or challenge signature in HTML body (includes `status_code`, `url_domain`, `input_type`, `duration_ms`, `fallback_reason`).
    - `item_preview_redirect_rejected` — redirect left the MediaMarkt product page (`product_rule.product_identity(response_url) != source_id`; includes `url_domain`, `response_domain`, `input_type`, `fallback_reason="redirected_off_product"`).
- **INFO** (`logger.info`):
  - `wishenka/items/marketplaces.py` (`MediaMarktRule.clean_url` -> `BaseMarketplaceRule._log_url_cleaned`): `marketplace_url_cleaned` — emitted when tracking/noise query parameters are stripped from an in-scope MediaMarkt product URL; includes `url_domain="mediamarkt"`, `removed_params_count`, and `removed_keys` (parameter names only, never parameter values).
  - `wishenka/items/service.py` (`ItemPreviewService.fetch_preview`):
    - `item_preview_non_product_link` — non-product MediaMarkt URL (`source_id is None` with `requires_product_url=True`); skips network fetch and logs `url_domain`, `input_type`, `fallback_reason="not_a_product_link"`.
    - `anti_bot_challenge_detected` — companion operational event on anti-bot/restricted responses (`status_code`, `url_domain`, `input_type`, `duration_ms`, `fallback_reason`).
    - `item_preview_success` — successful preview generation (`url_domain`, `input_type`, `duration_ms`, `price`, `currency`, `is_fallback=False`).
- **DEBUG** (`logger.debug`):
  - `wishenka/items/marketplaces.py` (`MarketplaceRegistry.get_rule`): `marketplace_rule_matched` — emitted when a rule matches a domain (`store_name="MediaMarkt"`, `url_domain="mediamarkt.es"`), without logging full URLs, query parameters, or credentials.
  - `wishenka/items/service.py` (`ItemPreviewService.fetch_preview`): `preview_cache_lookup` (`cache_outcome` `"hit"` / `"miss"`) and `preview_cache_revalidation_evicted` (`url_domain`, `destination_count`).

### Log Structure

- Structured logs: yes (`extra` dictionary rendered by `JsonFormatter` / `TextFormatter` in `wishenka/logging.py`)
- Includes context: yes (`event`, `url_domain`, `store_name`, `duration_ms`, `fallback_reason`, `removed_keys`, `removed_params_count`, `status_code`)
- Log levels: `ERROR`, `WARNING`, `INFO`, `DEBUG`

## Metrics Implementation (if applicable)

No separate metrics backend (e.g., Prometheus) is configured in this repository. Timing and outcome fields (`duration_ms`, `is_fallback`, `fallback_reason`, `removed_params_count`, `status_code`) are emitted in structured logs for log-based aggregation.

## Monitoring Integration

Integration with monitoring systems:
- [ ] Prometheus metrics (not applicable — repository uses structured JSON logging)
- [ ] Grafana dashboards (not applicable)
- [ ] Alerting rules (not applicable)
- [x] Log aggregation (`JsonFormatter` in `wishenka/logging.py` formats `extra` fields as JSON)

## Validation Results

- [x] Logs are correctly formatted (structured `extra` fields on `wishenka.items` logger)
- [x] Metrics are collected correctly (`duration_ms` and outcome fields present in `ItemPreviewService` events)
- [x] Logging works in error scenarios (`ItemPreviewService` logs `item_preview_invalid_url`, `item_preview_anti_bot`, `item_preview_redirect_rejected`, `item_preview_timeout`, `item_preview_http_error`, `item_metadata_parsing_error`)
- [x] Large data structures are not logged (HTML bodies, headers, cookies, and query parameter values are excluded; verified by `test_clean_url_logs_removed_keys_with_mediamarkt_domain` in `tests/test_mediamarkt_support.py`)
- [x] Metrics are available for monitoring (structured JSON fields via `JsonFormatter`)

## Notes

- No production code or test files were modified during Step 6; existing observability in `MediaMarktRule`, `MarketplaceRegistry.get_rule`, and `ItemPreviewService` satisfies production monitoring and privacy requirements for MediaMarkt flows.
