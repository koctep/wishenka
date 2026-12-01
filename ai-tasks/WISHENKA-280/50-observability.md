# WISHENKA-280: Observability Implementation

## Logging Implementation

### Added Logs

Новых записей и полей нет, код и тесты на этом шаге не менялись. Изменения журнала этой задачи
сделаны на шаге 4: у `dns_cache_expired` убрано поле `port`, у `dns_cache_evicted` убрано поле
`evicted_port`, порт убран из обоих текстов.

События кэша и общей проверки (логгер `wishenka.items`):

- **DEBUG**: `dns_cache_miss`, `dns_resolution_start` с портом инициатора;
  `dns_single_flight_coalesced` с портом присоединившегося; `dns_cache_hit` с портом текущего
  вызова; `dns_cache_expired`, `dns_cache_evicted` без порта.
- **DEBUG**, **INFO**, **WARNING** без порта: `dns_resolution_success`, `dns_resolution_failed`,
  `ssrf_blocked`.

### Диагностика между портами

| Вопрос | Что есть в журнале | Решение |
| --- | --- | --- |
| С каким портом был DNS-запрос для `dns_cache_hit`? | В записи только порт текущего вызова. Порт запроса есть в более ранних `dns_cache_miss` и `dns_resolution_start` того же имени | Поле не добавлять |
| К чьей проверке присоединился `dns_single_flight_coalesced`? | В записи только порт присоединившегося. Порт инициатора есть в `dns_cache_miss` того же имени | Поле не добавлять |
| На какой порт шло соединение? | Порт есть в событиях соединения | Ничего не менять |
| Для какого порта отказ по запомненному адресу? | `ssrf_blocked` с `cache_revalidation=True`, без порта | AC-19 запрещает добавлять порт |

Почему порт инициатора не дублируется в `dns_cache_hit` и `dns_single_flight_coalesced`:

- по требованиям порт в записи означает порт вызова, породившего запись, а не свойство
  результата; таблица AC-18 задаёт для обеих записей только его;
- проверяемый результат от порта не зависит (допущение из `10-requirements.md`);
- для попадания в кэш пришлось бы хранить порт в `DNSCacheEntry`.

Ограничения сопоставления записей:

- `dns_cache_hit`, `dns_cache_miss` и `dns_single_flight_coalesced` пишут в `host` имя без
  квадратных скобок, но с исходным регистром и точками в конце. `dns_cache_expired` и
  `dns_cache_evicted` пишут нормализованное имя. Искать по имени нужно без учёта регистра и
  точек в конце.
- `dns_resolution_start` пишет в `host` исходный ввод; имя без квадратных скобок идёт отдельным
  полем `clean_host`.
- При разных наборах запретов у одного имени могут идти две проверки, а `dns_cache_miss` и
  `dns_single_flight_coalesced` набор не называют. Однозначно сопоставить присоединение с
  проверкой тогда нельзя. То же касается `dns_cache_hit`: запись не говорит, какая из проверок
  заполнила кэш.
- Если инициатор был приватным предпросмотром, его `dns_cache_miss` и `dns_resolution_start`
  подавлены. Публичный вызов с другого порта может получить `dns_cache_hit` или
  `dns_single_flight_coalesced` без записи о DNS-запросе. Раньше другой порт делал свой запрос.
  Восстанавливать эти сведения в публичной записи не следует.

### Log Structure

- Structured logs: да (`extra={"event": ...}`).
- Includes context: да (host; порт там, где он относится к вызову или соединению).
- Log levels: `DEBUG`, `INFO`, `WARNING`; уровни и имена событий задача не меняла (по diff
  `wishenka/items/ssrf.py`).

## Metrics Implementation (if applicable)

N/A: поиск `prometheus|metrics` по `wishenka/` и `pyproject.toml` ничего не нашёл; новых операций
задача не вводит.

## Monitoring Integration

N/A: интеграции с мониторингом и алертингом в рамках задачи не добавляются.

## Validation Results

Команда: `td-log run test --task WISHENKA-280 -- make test PYTEST_ARGS='...'` с файлами
`test_dns_cache.py`, `test_ssrf_dns_rebinding.py`, `test_ssrf_connect_race.py`,
`test_ssrf_configurable_settings.py`, `test_ssrf_and_response_limits.py` из `tests/`:
260 passed. Полный `make test`, `ruff` и `mypy` на этом шаге не запускались: код не менялся.

### AC-18: порты вызовов различаются

Все тесты из `tests/test_dns_cache.py`.

| Утверждение | Тест |
| --- | --- |
| `dns_cache_miss` и `dns_resolution_start`: 80; `dns_single_flight_coalesced`: 443 | `TestLogPortsAcrossPorts::test_shared_check_logs_initiator_and_follower_ports` |
| `dns_cache_hit`: 443; `dns_cache_miss` и `dns_resolution_start`: 80 | `TestLogPortsAcrossPorts::test_cache_hit_logs_current_port` |
| `dns_cache_expired`: точный текст, `host`, нет `port` | `TestLogPortsAcrossPorts::test_expiry_record_has_no_port` |
| `dns_cache_evicted`: точный текст, `evicted_host`, `capacity`, нет `evicted_port` и `port` | `TestLogPortsAcrossPorts::test_eviction_record_has_no_port` |

Эти тесты не проверяют уровни записей, а также тексты и `host` у `dns_cache_miss`,
`dns_resolution_start`, `dns_single_flight_coalesced` и `dns_cache_hit`.

### AC-19: порт соединения сохраняется

| Событие | Тест |
| --- | --- |
| `ssrf_pinned_cache_miss` | `tests/test_dns_cache.py::TestPortSharingGuards::test_pinned_cache_miss_keeps_connection_port` |
| `ssrf_no_validated_ips` | `tests/test_ssrf_dns_rebinding.py::test_backend_dns_failure_never_connects` |
| `ssrf_pinned_connect_failed` | `tests/test_ssrf_connect_race.py::test_fast_failures_have_no_exhaustion_mark` |
| `ssrf_all_pinned_connects_failed` | тот же тест и `tests/test_ssrf_dns_rebinding.py::test_backend_wraps_exhausted_os_errors` |

### AC-19: порт не добавляется

Все тесты из `tests/test_dns_cache.py`.

| Случай | Тест |
| --- | --- |
| `dns_resolution_success`: имя и IP-литерал | `TestPortSharingGuards::test_resolution_events_have_no_port` (`resolved`, `safe-literal`) |
| `dns_resolution_failed` | тот же тест (`dns-error`) |
| `ssrf_blocked`: адрес из DNS и IP-литерал | тот же тест (`blocked-answer`, `blocked-literal`) |
| `ssrf_blocked`: учётные данные и схема | `TestPortSharingGuards::test_url_block_events_have_no_port` |
| `ssrf_blocked`: из кэша другого порта | `TestCacheBlockLogAcrossPorts::test_cache_block_event_has_no_port` |

Отсутствие порта не проверяется тестами у `ssrf_blocked` для некорректной строки адреса от
resolver, URL без хоста и Unix-сокета. Эти вызовы журнала задача не меняла.

### Что тестами между портами не покрыто

- Приватность журнала при разных портах инициатора и ведомого. Тесты
  `TestSharedCheckLogPrivacy` используют порт 443 для всех вызовов.
- Число записей `ssrf_blocked` и `dns_resolution_failed` при общей проверке портов 80 и 443.
  `TestSharedCheckAcrossPorts::test_both_ports_get_failure_of_shared_check` проверяет исходы,
  число DNS-запросов и пустой кэш, но не журнал.

В обоих случаях код журналирования от порта не зависит, новые тесты на этом шаге не добавлялись.

### Чек-лист

- [x] Формат записей соответствует таблице требований (в пределах проверок выше).
- [x] Блокировка и сбой DNS журналируются.
- [x] Новых записей с крупными структурами данных нет.
- [ ] Метрики: N/A.

## Notes

Поля `dns_cache_expired` и `dns_cache_evicted` и ограничения сопоставления записей из раздела
«Диагностика между портами» перенесены в `doc/dev/items.md` на шаге 8 (AC-21).
