# WISHENKA-483: Observability Implementation

## Logging Implementation

### Added Logs

Новые вызовы логирования не потребовались: поддержка URL формата `/es/p/<slug>/<id>/c<variant>` (а также `/p/<slug>/<id>/c<variant>`, `/es/p/<slug>/<id>`, `/p/<slug>/<id>`) в `DecathlonRule` (`wishenka/items/marketplaces.py:967-1049`) полностью интегрирована в существующее структурированное логирование подсистемы `wishenka.items` без утечки сырых URL и значений параметров/цен:

- **EMERG**: N/A
- **ALERT**: N/A
- **CRIT**: N/A
- **ERR**: N/A
- **WARNING**:
  - `wishenka/items/service.py:482-493` — событие `item_preview_redirect_rejected` (`fallback_reason="redirected_off_product"`): срабатывает при несовпадении `product_rule.product_identity(response_url) != source_id`, в том числе при редиректе со страницы `/es/p/<slug>/<id>/c<variant>` на другой товар, другой вариант (`c3` -> `c5`) или нетоварную страницу; логируются только `url_domain`, `response_domain`, `input_type`, `fallback_reason`.
  - `wishenka/items/fetcher.py:402-415, 428-440` — событие `payload_size_violation` (`redact_url_credentials(url)`).
  - `wishenka/items/fetcher.py:515-520` — событие `fetch_and_extract_fallback` (`sanitize_link(url)`).
  - `wishenka/items/fetcher.py:149-154` — событие `cassette_miss` (`sanitize_uri`).
- **NOTICE**: N/A
- **INFO**:
  - `wishenka/items/service.py:193-202` — событие `item_preview_non_product_link` (`fallback_reason="not_a_product_link"`): срабатывает до сетевого запроса, если `DecathlonRule.product_identity(target_url)` вернул `None`; логируются только `url_domain`, `input_type`, `fallback_reason` (без сырого URL).
  - `wishenka/items/marketplaces.py:235-245` (вызывается из `DecathlonRule.clean_url` на `wishenka/items/marketplaces.py:1047`) — событие `marketplace_url_cleaned`: фиксирует `url_domain="decathlon"`, `removed_params_count` и `removed_keys` (без сырого URL и значений query-параметров).
  - `wishenka/items/fetcher.py:481-492` — событие `url_fetch_success`.
- **DEBUG**:
  - `wishenka/items/parser.py:547-554` (`_log_strict_price_event`) — решения strict-pricing (`event`, `url_domain`, `reason` enum; никогда не логирует сырые URL или значения цен).
  - `wishenka/items/marketplaces.py:1697-1706` — событие `marketplace_rule_matched` (`store_name`, `url_domain`).
  - `wishenka/items/fetcher.py:157-169` — событие `cassette_replay_hit`.

### Log Structure

- Structured logs: yes (через `extra={...}` на логгере `wishenka.items`)
- Includes context: yes (`event`, `url_domain`, `response_domain`, `input_type`, `fallback_reason`, `reason`, `removed_params_count`, `removed_keys`, `store_name`)
- Log levels: `WARNING`, `INFO`, `DEBUG`

## Metrics Implementation (if applicable)

### Performance Metrics

N/A — в проекте не используются Prometheus/OTel-метрики (отсутствуют счётчики/гистограммы в `wishenka/`).

### Business Metrics

N/A

### System Health Metrics

N/A

## Monitoring Integration

- [ ] Prometheus metrics (N/A)
- [ ] Grafana dashboards (N/A)
- [ ] Alerting rules (N/A)
- [ ] Log aggregation (ELK, Loki, etc.) (N/A)

## Validation Results

- [x] Logs are correctly formatted — проверено по `wishenka/items/marketplaces.py`, `wishenka/items/service.py`, `wishenka/items/parser.py`, `wishenka/items/fetcher.py`
- [ ] Metrics are collected correctly (N/A)
- [x] Logging works in error scenarios — `item_preview_non_product_link` (`service.py:193-202`) и `item_preview_redirect_rejected` (`service.py:482-493`) покрывают отказ по нетоварным ссылкам и подмене/редиректу
- [x] Large data structures are not logged — `DecathlonRule` и `service.py` / `parser.py` передают только домены, ключи удалённых параметров и enum-причины без сырых URL и HTML/цен
- [ ] Metrics are available for monitoring (N/A)

## Notes

Новые пути распознавания и нормализации Decathlon (`/es/p/<slug>/<id>/c<variant>` и варианты без `/es` или `/c<variant>`) используют `DecathlonRule._extract_pid`, `_identify`, `product_identity` и `clean_url` (`wishenka/items/marketplaces.py:979-1048`), поэтому все существующие механизмы наблюдаемости в `service.py`, `parser.py` и `fetcher.py` работают для них без доработок и без утечки чувствительных/сырых данных.
