# WISHENKA-231: Наблюдаемость

## Итог

События, добавленные на шаге 4, достаточны. На шаге 6 код и тесты не менялись.

## Logging Implementation

### Added Logs

Логгер `wishenka.items`. Новых вызовов журнала на этом шаге нет. События подключения:

| Уровень | Событие | Где | Поля | Статус в задаче |
| ------- | ------- | --- | ---- | --------------- |
| `WARNING` | `ssrf_all_pinned_connects_failed` | `ssrf.py` | `host`, `port`, `attempted_count`, `error`, `budget_exhausted` | новое поле `budget_exhausted` |
| `WARNING` | `ssrf_no_validated_ips` | `ssrf.py` | `host`, `port` | без изменений |
| `DEBUG` | `ssrf_pinned_connect_failed` | `ssrf.py` | `host`, `ip`, `port`, `error` | поля прежние, добавился случай прерывания бюджетом |
| `DEBUG` | `ssrf_surplus_connection_close_failed` | `dialer.py` | `error` | новое событие |

- `budget_exhausted=true` есть только при исчерпании общего бюджета, в остальных неудачах поля
  нет. `error` при этом равен `connect budget exhausted`.
- `attempted_count` - число начатых попыток, а не число адресов хоста.
- `ssrf_surplus_connection_close_failed` остается на `DEBUG`: ошибка закрытия лишнего потока не
  меняет результат подключения.

### Что не добавлено и почему

- Событие об успехе или о победе не первого адреса: требованиями не предусмотрено, было бы
  записью на обычном пути.
- Событие о попытках, отмененных из-за чужого успеха: по DoD 12 они не считаются отказами.
- Поле с общим числом адресов в итоговом событии: список полей задан требованиями и
  архитектурой; ограничение описано в разделе Notes.

### Log Structure

- Structured logs: да (`extra`; текстовый и JSON-форматы из `wishenka/logging.py`).
- Includes context: да (`host`, `port`, `ip`); у `ssrf_surplus_connection_close_failed` только
  `error`, потому что планировщик не знает имени хоста.
- Log levels: `WARNING`, `DEBUG`.
- URL и учетные данные: в `dialer.py` URL не передается, события подключения содержат только
  имя хоста, IP, порт и текст ошибки.

## Metrics Implementation

Не применимо: поиск `prometheus|metrics` по `wishenka/*.py` ничего не нашел. Инфраструктура
метрик в рамках задачи не вводится.

## Monitoring Integration

- [ ] Prometheus metrics - не применимо
- [ ] Grafana dashboards - не применимо
- [ ] Alerting rules - не настраивались
- [ ] Log aggregation - не настраивалась и не проверялась

## Validation Results

- [x] Формат: JSON-вывод проверен временным скриптом с поддельным бэкендом без сети (все адреса
  зависли; все отказали; первый завис, второй ответил).
- [x] Сценарии ошибок: `make test-serial` для `tests/test_ssrf_connect_budget.py`,
  `tests/test_ssrf_connect_race.py`, `tests/test_ssrf_dns_rebinding.py` - 53 passed.
- [x] `make analyze` (Ruff, Mypy) - чисто.
- [x] Большие структуры данных в событиях подключения не выводятся.
- [ ] Метрики - не применимо.

Полный `make test` на этом шаге не запускался: код не менялся.

## Notes

Ограничения диагностики:

- При уровне `INFO` из событий подключения видны только `WARNING`. Какие IP пробовались, видно
  лишь на `DEBUG`.
- Если победил не первый адрес, зависший первый адрес не оставляет записи даже на `DEBUG`
  (проверено скриптом: при успехе событий нет).
- Когда за четырьмя зависшими адресами есть еще, сообщение «All 4 pinned IP connection attempts
  failed» не показывает, что остальные не пробовались.
