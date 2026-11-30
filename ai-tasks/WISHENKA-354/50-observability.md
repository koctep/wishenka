# WISHENKA-354: Observability Implementation

## Evaluation Summary

Задача `WISHENKA-354` была уже устранена в коммите `5df3877` (тест `tests/test_receipt_modal_browser.py::test_busy_keeps_dialog_and_chosen_quantity` переключён на seam `WishlistService.record_item_fulfillment`), поэтому в рамках данной задачи изменения в продакшн-код и тесты не вносились.

Оценка существующей наблюдаемости в целевой цепочке обработки `InventoryBusyError` и повторной попытки с `Idempotency-Key` показала, что дополнительное логирование или метрики не требуются:

- В `wishenka/web/routes/receipts_ui.py` уже реализовано структурированное логирование для всех исходов `record_receipt_ui`.
- В `wishenka/wishlists/store.py` логируются исходы выполнения операций хранилища и отказы.
- В проекте не используются внешние системы сбора метрик (`prometheus`, `opentelemetry`, `statsd` отсутствуют в `pyproject.toml` и `wishenka/`).

## Logging Implementation

### Added Logs

Новые логи в рамках `WISHENKA-354` не добавлялись (`N/A — no code changes`). Существующее покрытие в `wishenka/web/routes/receipts_ui.py`:

- **EMERG**: не используется
- **ALERT**: не используется
- **CRIT**: не используется
- **ERR**: не используется в `receipts_ui.py` для ожидаемых доменных отказов; неожиданные исключения в `wishenka/wishlists/store.py` логируются через `logger.error`
- **WARNING**: `wishenka/web/routes/receipts_ui.py` (`record_receipt_ui`, строки 529–530) — `_log(logging.WARNING, "receipt_inventory_busy", "Receipt busy", ids)` при `InventoryBusyError` (HTTP `503`); также `_log_refusal` (строки 535, 542) для `IdempotencyConflictError` (`409`) и прочих `WishlistError`
- **NOTICE**: не используется
- **INFO**: `wishenka/web/routes/receipts_ui.py` (`record_receipt_ui`, строки 512, 563) — `_log(logging.INFO, "receipt_recorded_http", "Receipt recorded", ids)` при успешной фиксации получения (как в идемпотентной, так и в неидемпотентной ветке)
- **DEBUG**: не используется в `receipts_ui.py` для сценария `record_receipt_ui`

### Log Structure

Используемый формат в `wishenka/web/routes/receipts_ui.py` (`_log`, строки 112–125):

- Structured logs: yes (поля передаются через `extra`: `event`, `wishlist_id`, `item_id`, `actor_id`, а для отказов — `reason`, `http_status`, опционально `remaining_quantity`)
- Includes context: yes (`wishlist_id`, `item_id`, `actor_id`)
- Log levels: `INFO`, `WARNING` (и `ERROR` в `wishenka/wishlists/store.py` для неожиданных сбоев)

## Metrics Implementation (if applicable)

### Performance Metrics

`N/A — no code changes` (библиотеки метрик в проекте не подключены).

### Business Metrics

`N/A — no code changes`.

### System Health Metrics

`N/A — no code changes`.

## Monitoring Integration

`N/A — no code changes` (в проекте не используются Prometheus / Grafana / ELK / Loki в рамках данной задачи):

- [ ] Prometheus metrics
- [ ] Grafana dashboards
- [ ] Alerting rules
- [ ] Log aggregation (ELK, Loki, etc.)

## Validation Results

Проверка выполнена по коду `wishenka/web/routes/receipts_ui.py` и `wishenka/wishlists/store.py` (изменений кода не было):

- [x] Logs are correctly formatted (используется стандартный `logging.getLogger("wishenka.web.receipts_ui")` и хелпер `_log` с `extra`)
- [ ] Metrics are collected correctly (`N/A` — метрики в задаче и проекте не применяются)
- [x] Logging works in error scenarios (`except InventoryBusyError` на строках 529–530 логирует `WARNING` с `event="receipt_inventory_busy"`)
- [x] Large data structures are not logged (в `extra` передаются только скалярные идентификаторы `wishlist_id`, `item_id`, `actor_id` и короткие поля статуса)
- [ ] Metrics are available for monitoring (`N/A` — метрики не применяются)

## Notes

- Поскольку `WISHENKA-354` не изменяет продакшн-код (проблема с тестом была уже решена в `5df3877`), а сценарий `InventoryBusyError` (503) и повторной попытки с `Idempotency-Key` (201) уже покрыт структурированными логами `receipt_inventory_busy` (`WARNING`) и `receipt_recorded_http` (`INFO`) в `wishenka/web/routes/receipts_ui.py`, добавление новых логов или метрик признано избыточным.
