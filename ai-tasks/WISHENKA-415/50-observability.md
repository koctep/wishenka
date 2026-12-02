# WISHENKA-415: Observability Implementation

## Logging Implementation

Audit of `PcComponentesRule` (`wishenka/items/marketplaces.py`), `MarketplaceRegistry.get_rule` (`wishenka/items/marketplaces.py`), and `ItemPreviewService` (`wishenka/items/service.py`) for PcComponentes flows confirmed that structured production logging is already in place on logger `wishenka.items` with no sensitive data leaks; no additional code changes were required.

### Added Logs

Existing structured logs covering PcComponentes flows (verified in code):

- **EMERG**: N/A — not used in `wishenka.items`.
- **ALERT**: N/A — not used in `wishenka.items`.
- **CRIT**: N/A — not used in `wishenka.items`.
- **ERR**:
  - `ItemPreviewService.fetch_preview` (`wishenka/items/service.py`): `event="item_metadata_parsing_error"` when `HtmlMetadataExtractor.extract` raises (`url_domain`, `input_type`, `duration_ms`, `fallback_reason="http_error"`).
- **WARNING**:
  - `ItemPreviewService.fetch_preview` (`wishenka/items/service.py`):
    - `event="item_preview_invalid_url"` when URL is truncated or fails `sanitize_link` (`input_type`, `duration_ms`, `fallback_reason="invalid_url"`).
    - `event="item_preview_route_rejected"` / `event="item_preview_ssrf_blocked"` / `event="item_preview_invalid_scheme"` / `event="item_preview_response_too_large"` / `event="item_preview_timeout"` on transport/SSRF/size/timeout failures (`url_domain`, `duration_ms`, `fallback_reason`).
    - `event="item_preview_anti_bot"` on HTTP 403/429/503 or HTML challenge signature (`status_code`, `url_domain`, `input_type`, `duration_ms`, `fallback_reason`).
    - `event="item_preview_http_error"` / `event="item_preview_network_error"` on other HTTP/network errors (`url_domain`, `duration_ms`, `fallback_reason="http_error"`).
    - `event="item_preview_redirect_rejected"` when `PcComponentesRule.product_identity(response_url) != source_id` (`url_domain`, `response_domain`, `input_type`, `fallback_reason="redirected_off_product"`).
- **NOTICE**: N/A — Python stdlib `logging` is used without custom `NOTICE` level.
- **INFO**:
  - `PcComponentesRule.clean_url` -> `BaseMarketplaceRule._log_url_cleaned` (`wishenka/items/marketplaces.py`): `event="marketplace_url_cleaned"` when query parameters are stripped (`url_domain="pccomponentes"`, `removed_params_count`, `removed_keys`). Falls back to module-level `clean_url()` (`event="marketplace_url_cleaned"`) when `_identify()` returns `None`.
  - `ItemPreviewService.fetch_preview` (`wishenka/items/service.py`):
    - `event="item_preview_non_product_link"` when `PcComponentesRule.product_identity(target_url)` is `None` (`url_domain`, `input_type`, `fallback_reason="not_a_product_link"`).
    - `event="anti_bot_challenge_detected"` alongside `item_preview_anti_bot` (`status_code`, `url_domain`, `input_type`, `duration_ms`, `fallback_reason`).
    - `event="item_preview_success"` on successful preview extraction (`url_domain`, `input_type`, `duration_ms`, `price`, `currency`, `is_fallback=False`).
- **DEBUG**:
  - `MarketplaceRegistry.get_rule` (`wishenka/items/marketplaces.py`): `event="marketplace_rule_matched"` when `PcComponentesRule` matches (`store_name="PcComponentes"`, `url_domain`).
  - `ItemPreviewService.fetch_preview` (`wishenka/items/service.py`): `event="preview_cache_lookup"` (`cache_outcome="hit"|"miss"`) and `event="preview_cache_revalidation_evicted"` (`url_domain`, `destination_count`).

### Log Structure

Log format used:
- Structured logs: yes (`extra={"event": ..., ...}` on `logging.getLogger("wishenka.items")`)
- Includes context: yes (`url_domain`, `store_name`, `removed_params_count`, `removed_keys`, `duration_ms`, `status_code`, `fallback_reason`, `input_type`)
- Log levels: `ERROR`, `WARNING`, `INFO`, `DEBUG`

## Metrics Implementation (if applicable)

### Performance Metrics

Added performance metrics:
- **Response time**: `duration_ms` field emitted in `ItemPreviewService.fetch_preview` structured logs (`item_preview_success`, `item_preview_anti_bot`, `item_preview_timeout`, `item_preview_http_error`, `item_preview_network_error`, `item_metadata_parsing_error`). No separate Prometheus/StatsD histogram exists in `wishenka/`.
- **Throughput**: N/A — no metrics backend in `wishenka/`; derivable from `event="item_preview_*"` log counts.
- **Error rate**: N/A — no metrics backend in `wishenka/`; derivable from `fallback_reason` / `ERROR` / `WARNING` structured logs.

### Business Metrics

Business metrics:
- N/A — derivable from `event="marketplace_rule_matched"` (`store_name="PcComponentes"`), `event="marketplace_url_cleaned"` (`url_domain="pccomponentes"`), `event="item_preview_non_product_link"`, and `event="item_preview_success"` logs.

### System Health Metrics

System health metrics:
- **Resource usage**: N/A — no Prometheus/system metrics collector in `wishenka/`.
- **Component status**: N/A — no dedicated health metrics added for this marketplace rule.

## Monitoring Integration

Integration with monitoring systems:
- [ ] Prometheus metrics (N/A — project does not use Prometheus)
- [ ] Grafana dashboards (N/A)
- [ ] Alerting rules (N/A)
- [ ] Log aggregation (ELK, Loki, etc.) (Structured `extra` fields on `wishenka.items` logger are ready for log aggregation)

## Validation Results

Validation results:
- [x] Logs are correctly formatted (verified `PcComponentesRule`, `MarketplaceRegistry.get_rule`, and `ItemPreviewService` emit structured `extra` dicts with `event` keys).
- [x] Metrics are collected correctly (`duration_ms` recorded in `ItemPreviewService` logs; no separate metrics backend in repo).
- [x] Logging works in error scenarios (verified `ItemPreviewService` emits structured `WARNING`/`INFO`/`ERROR` logs for `not_a_product_link`, `anti_bot_challenge`, `redirected_off_product`, `timeout`, `http_error`, `ssrf_blocked`, and parsing errors).
- [x] Large data structures and sensitive data are not logged (verified `PcComponentesRule._log_url_cleaned` logs only parameter key names `removed_keys` and `url_domain="pccomponentes"`, never query values, HTML bodies, or credentials; `MarketplaceRegistry.get_rule` logs only `store_name` and `url_domain`; `ItemPreviewService` fails closed on invalid/credentialed URLs before logging/fetching; covered by `test_clean_url_logs_removed_keys_with_pccomponentes_domain` in `tests/test_pccomponentes_support.py`).
- [ ] Metrics are available for monitoring (N/A — no Prometheus/metrics backend in `wishenka/`).

## Notes

- No production code or test files were modified in Step 6 because existing observability in `PcComponentesRule`, `MarketplaceRegistry.get_rule`, and `ItemPreviewService` already satisfies all structured logging, error-context, and data-sanitization requirements.
