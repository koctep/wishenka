# WISHENKA-413: Observability Implementation

## Logging Implementation

### Added Logs

Existing WISHENKA-413 structured logging verified and gaps filled:

- **ERR**:
  - `wishenka/items/service.py` (`ItemPreviewService.preview`): `item_metadata_parsing_error` — logs metadata parsing failures with `url_domain`, `input_type`, `duration_ms`, and `fallback_reason`.
- **WARNING**:
  - `wishenka/items/service.py` (`ItemPreviewService.preview`): `item_preview_invalid_url` (unsafe/truncated links), `redirected_off_product` (when `requires_product_url` detects off-product redirect), `anti_bot_challenge_detected` (HTTP 403/429/503).
  - `wishenka/web/routes/items.py` (`execute` / `update_item`): `item_validation_error` on `ValueError` (including missing currency when price is supplied).
  - `wishenka/web/routes/items_ui.py` (`quick_add_item`, `submit_new_item`, `submit_edit_item`): `ui_item_create_validation_error` / `ui_item_edit_validation_error` / quick-add parse validation warning when price is supplied without currency.
  - `wishenka/wishlists/alembic/versions/allow_missing_currency.py` (`downgrade`): `wishlist_migration_downgrade_refused` — warns when one-way downgrade is refused.
- **INFO**:
  - `wishenka/items/marketplaces.py` (`MiraviaRule.clean_url`): `marketplace_url_cleaned` — logs count and keys of stripped tracking parameters (`url_domain="miravia"`, `removed_params_count`, `removed_keys`).
  - `wishenka/items/service.py` (`ItemPreviewService.preview`):
    - Added `bound_offer_price_cleared` (`url_domain`, `reason="response_url_mismatch"`) when `require_bound_offer=True` clears price/currency after a redirect where `target_url != response_url`.
    - Existing `item_preview_non_product_link`, `anti_bot_challenge_detected` (HTTP 200 challenge), and `item_preview_success` (`url_domain`, `input_type`, `duration_ms`, `price`, `currency`, `is_fallback`).
  - `wishenka/items/parser.py` (`HtmlMetadataExtractor.extract`): `metadata_extraction_completed` (`url_domain`, `duration_ms`, `has_title`, `has_price`, `price`, `currency`).
  - `wishenka/bot/capture.py` (`create_capture_router`): `bot_capture_preview` (`outcome` in `complete`/`partial`/`error`/`unsupported`, `duration_ms`).
  - `wishenka/wishlists/alembic/versions/allow_missing_currency.py` (`upgrade`): Added `wishlist_migration_applied` (`revision="allow_missing_currency"`) after schema rebuild and integrity checks pass.
- **DEBUG**:
  - `wishenka/items/parser.py` (`_bound_offer_price`): Added `_log_strict_price_event("bound_offer_price_dropped", url_domain, reason)` for bounded-offer rejection reasons (`query_or_fragment`, `jsonld_budget_or_depth`, `jsonld_parse_error`, `product_or_offer_unbound`, `offer_url_or_value_invalid`).

### Log Structure

Log format used:
- Structured logs: **yes** (`wishenka/logging.py` — `JsonFormatter` / `TextFormatter` extracting `extra` fields)
- Includes context: **yes** (`event`, `url_domain`, `reason`, `duration_ms`, `outcome`, `revision`, `wishlist_id`, `item_id`, `actor_id`)
- Log levels: `ERROR`, `WARNING`, `INFO`, `DEBUG`

## Metrics Implementation (if applicable)

This repository does not use a dedicated metrics backend (e.g., Prometheus/StatsD). Latency (`duration_ms`) and outcomes (`outcome`, `is_fallback`, `fallback_reason`, `removed_params_count`) are emitted as structured fields on JSON/text log events for log-based metric extraction.

## Monitoring Integration

Integration with monitoring systems:
- [ ] Prometheus metrics (N/A — no Prometheus client in project)
- [ ] Grafana dashboards (N/A)
- [ ] Alerting rules (N/A)
- [x] Log aggregation (structured JSON via `wishenka.logging.JsonFormatter` ready for stdout log aggregation)

## Validation Results

Validation results:
- [x] Logs are correctly formatted (verified via `wishenka.logging` `extra` fields and `caplog` in `tests/test_miravia_support.py::test_miravia_observability_logs_structured_events`)
- [x] Metrics are collected correctly (`duration_ms` and outcome fields present in structured log records; N/A for external metrics backend)
- [x] Logging works in error/degradation scenarios (`bound_offer_price_dropped`, `bound_offer_price_cleared`, `item_validation_error`, `wishlist_migration_downgrade_refused`)
- [x] Large data structures are not logged (HTML bodies, full JSON-LD payloads, and full query strings are never logged; only `url_domain`, `reason`, counts, and key names)
- [x] Static analysis (`make analyze`: `ruff check`, `ruff format --check`, `mypy`: 0 issues across 339 files) and Miravia tests (`249 passed` in `tests/test_miravia_support.py` and `tests/test_miravia_currency_repro.py`) passed after final edits.

## Notes

- `ai-tasks/WISHENKA-413/00-roadmap.md` has STEP 6 marked `[/]` awaiting review acceptance gate.
