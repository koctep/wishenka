# WISHENKA-420: Observability Implementation

## Logging Implementation

### Added Logs

`ZalandoRule` в `wishenka/items/marketplaces.py` переиспользует существующие конвенции структурированного логирования `BaseMarketplaceRule`, `MarketplaceRegistry` и `wishenka/items/parser.py` без добавления избыточных или небезопасных записей:

- **INFO**: `wishenka/items/marketplaces.py` (`ZalandoRule.clean_url` → `BaseMarketplaceRule._log_url_cleaned`) — событие `marketplace_url_cleaned` при удалении tracking/noise query-параметров (`url_domain="zalando"`, `removed_params_count`, `removed_keys`). Логируются только имена удалённых ключей, без сырых URL, значений параметров и PII.
- **DEBUG**: `wishenka/items/marketplaces.py` (`MarketplaceRegistry.get_rule`) — событие `marketplace_rule_matched` при сопоставлении домена (`store_name="Zalando"`, `url_domain="zalando.es"`).
- **DEBUG**: `wishenka/items/parser.py` (`_log_strict_price_event`, за счёт `ZalandoRule.strict_pricing = True`) — события `strict_price_dropped` (`reason="ambiguous_price"` / `"ambiguous_currency"`) и `strict_list_price_ignored` (`reason="list_price_ignored"`), содержащие только `url_domain` и enum причины без значений цен и PII.
- **INFO**: `wishenka/items/parser.py` — итоговый лог времени извлечения метаданных (`duration_ms`, `url_domain`, `price`, `currency`).

Отдельные логи уровней `EMERG`, `ALERT`, `CRIT`, `ERR`, `WARNING`, `NOTICE` для `ZalandoRule` не требуются: ошибки сети, таймауты и антибот-блокировки обрабатываются на уровне общего HTTP-клиента и парсера.

### Log Structure

Log format used:
- Structured logs: yes (`extra={"event": ..., "url_domain": ...}`)
- Includes context: yes (`url_domain`, `store_name`, `removed_params_count`, `removed_keys`, `reason`)
- Log levels: `INFO`, `DEBUG`

## Metrics Implementation (if applicable)

### Performance Metrics

Added performance metrics:
- **Response time**: `duration_ms` в INFO-логе парсера — `wishenka/items/parser.py`
- **Throughput**: N/A (отдельные метрики пропускной способности не добавлялись)
- **Error rate**: N/A (отслеживается через существующие события парсера и бота)

### Business Metrics

Business metrics:
- N/A (для `ZalandoRule` используются существующие события `marketplace_rule_matched` и `marketplace_url_cleaned`)

### System Health Metrics

System health metrics:
- N/A (уровень правила маркетплейса не владеет системными ресурсами)

## Monitoring Integration

Integration with monitoring systems:
- [ ] Prometheus metrics
- [ ] Grafana dashboards
- [ ] Alerting rules
- [x] Log aggregation (structured `extra` fields в стандартном `logging` для `wishenka.items`)

## Validation Results

Validation results:
- [x] Logs are correctly formatted (`tests/test_zalando_support.py::test_clean_url_logs_removed_keys_with_zalando_domain` проверяет `event == "marketplace_url_cleaned"`, `url_domain == "zalando"`, `removed_keys`)
- [x] Metrics are collected correctly (существующее измерение `duration_ms` в парсере не затронуто)
- [x] Logging works in error scenarios (строгое отбрасывание цены при неоднозначности логируется через `strict_price_dropped`)
- [x] Large data structures are not logged (логируются только имена ключей/домен/enum причины; отсутствие утечки значений подтверждено `assert "secret" not in caplog.text`)
- [x] Metrics are available for monitoring

Прогон тестов: `.venv/bin/pytest tests/test_zalando_support.py -q` — `70 passed in 0.22s`. Изменения в код и тесты не вносились.

## Notes

- Реализация полностью соответствует соседним правилам (`DecathlonRule`, `IkeaRule`, `ZaraRule`), использующим `self._log_url_cleaned(removed, url_domain=...)`, `strict_pricing = True` и `MarketplaceRegistry.get_rule`.
