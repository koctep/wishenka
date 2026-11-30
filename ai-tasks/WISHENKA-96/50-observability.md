# WISHENKA-96: Observability Implementation

## Logging Implementation

### Added and Verified Logs

- **ERR**:
  - `wishenka/items/rules_config.py` (`MarketplaceRulesManager._load_and_apply_locked`):
    - `marketplace_rules_load_failed` on initial load failure (`OSError`, `yaml.YAMLError`, `json.JSONDecodeError`, `ValueError`, `ValidationError`) with `rules_path` and `error_type`.
    - `marketplace_rules_reload_failed` on hot-reload failure with `rules_path` and `error_type`.
  - `wishenka/items/rules_config.py` (`MarketplaceRulesManager.reload_if_changed`):
    - `marketplace_rules_reload_failed` on `stat()` `OSError` with `rules_path` and `error_type`.
  - `wishenka/web/app.py` (`watch_marketplace_rules`):
    - `marketplace_rules_watcher_error` (`logger.exception`) on unexpected watcher exceptions with `error_type` (added in Step 6).
- **INFO**:
  - `wishenka/items/rules_config.py` (`MarketplaceRulesManager._load_and_apply_locked`):
    - `marketplace_rules_loaded` on initial load with `rules_path`, `marketplaces_count`, `tracking_prefixes_count`, `tracking_keys_count`, and `tracking_value_rules_count` (added in Step 6).
    - `marketplace_rules_reloaded` on hot-reload with the same structured counts.
  - `wishenka/items/marketplaces.py` (`clean_url`):
    - `marketplace_url_cleaned` when tracking parameters are stripped, logging `url_domain`, `removed_params_count`, and `removed_keys` (key names only, no parameter values).
  - `wishenka/web/app.py` (`create_app` lifespan & `watch_marketplace_rules`, added in Step 6):
    - `marketplace_rules_watcher_started` when background hot-reload polling starts, with `rules_path` and `interval_seconds`.
    - `marketplace_rules_watcher_disabled` when `marketplace_rules_path` is set and `marketplace_rules_hot_reload_enabled` is `False`, with `rules_path` and `reason="disabled_by_setting"`.
    - `marketplace_rules_watcher_stopped` when `watch_marketplace_rules` exits on cancellation (`asyncio.CancelledError`).
- **DEBUG**:
  - `wishenka/items/marketplaces.py` (`MarketplaceRegistry.get_rule`):
    - `marketplace_rule_matched` with `store_name` and `url_domain`.

### Log Structure

- Structured logs: **Yes** — all events use Python `logging` `extra` dict with an `event` identifier and contextual fields, formatted via `JsonFormatter` (`log_json=True`) or `TextFormatter` (`log_json=False`) in `wishenka/logging.py`.
- Includes context: **Yes** — `rules_path`, `error_type`, rule counts (`marketplaces_count`, `tracking_prefixes_count`, `tracking_keys_count`, `tracking_value_rules_count`), `interval_seconds`, `reason`, `url_domain`, `removed_params_count`, `removed_keys`.
- Log levels: `ERROR`, `INFO`, `DEBUG` (mapped to Python `logging` levels; syslog equivalents: `ERR`, `INFO`, `DEBUG`).

## Metrics Implementation (if applicable)

N/A — the project does not use Prometheus/OpenTelemetry metrics endpoints; operational visibility is provided through structured JSON/text logging (`wishenka/logging.py`) and `/healthz`.

## Monitoring Integration

- [ ] Prometheus metrics (not used in this repository)
- [ ] Grafana dashboards (not used in this repository)
- [ ] Alerting rules (can filter on `event="marketplace_rules_load_failed"`, `event="marketplace_rules_reload_failed"`, `event="marketplace_rules_watcher_error"`)
- [x] Log aggregation (structured `extra.event` fields compatible with `JsonFormatter` / ELK / Loki)

## Validation Results

- [x] Logs are correctly formatted (verified via `caplog` in `tests/test_marketplace_rules_config.py`)
- [x] Metrics are collected correctly (N/A — structured event counts logged)
- [x] Logging works in error scenarios (`test_invalid_reload_preserves_last_valid_rules_and_logs_error`, `test_missing_rules_file_falls_back_to_defaults`, `test_tracking_value_rules_exact_and_prefix_and_validation_error`, `test_watch_marketplace_rules_logs_error_and_stop` — all use `caplog.at_level(..., logger=...)` per `do-testing`)
- [x] Large data structures are not logged (only counts, paths, `error_type`, domain, and removed query key names)
- [x] Static analysis (`ruff check`, `ruff format --check`, `mypy`) passed

## Notes

- In `wishenka/web/app.py`, `watch_marketplace_rules` previously had `try/except asyncio.CancelledError` inside the `while True:` loop, which meant cancellation during `await asyncio.sleep(interval_seconds)` bypassed the handler. Moving `try/except asyncio.CancelledError` around the loop ensures `marketplace_rules_watcher_stopped` is reliably logged on shutdown.
