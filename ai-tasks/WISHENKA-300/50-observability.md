# WISHENKA-300: Observability Implementation

## Решение

Новые журналы и метрики не добавлены, код на этом шаге не менялся.

- Задача перерабатывает `wishenka/web/static/settings.js` без изменения поведения
  (`10-requirements.md`, DoD 3). Новые записи в консоли браузера или отправка телеметрии были бы
  новым поведением, а отправка к тому же меняет число обращений к серверу.
- Ни на базовой ревизии `b6348fb`, ни после переработки в `settings.js` нет `console.*` и
  `sendBeacon`. `20-architecture.md` требует сохранить отсутствие `console.*`.
- Сервер и его контракты не менялись, поэтому существующие серверные записи действуют как раньше.

## Logging Implementation

### Added Logs

Нет.

### Существующие записи для действий страницы настроек

| Действие | Успех (INFO) | Отказы и ошибки |
| -------- | ------------ | --------------- |
| Язык | `locale_explicit_updated` | `locale_invalid_request`, `locale_user_not_found`, `locale_user_store_busy`, `bot_commands_locale_sync_failed` (WARNING) |
| Дата рождения | `birthdate_explicit_updated`, `birthdate_explicit_cleared` | `birthdate_invalid_request`, `birthdate_user_not_found`, `birthdate_user_store_busy` (WARNING) |
| Глобальные уведомления | `notification_global_updated` | `notification_global_invalid_request` (WARNING) |
| Настройки вишлиста | `notification_wishlist_updated` | `notification_wishlist_invalid_request`, `notification_wishlist_not_found` (WARNING) |
| Удаление аккаунта | `account_deleted`, `account_deletion_already_deleted` | `account_deletion_rejected` (WARNING), `account_deletion_failed` (ERROR) |

Сводка перед удалением пишет `account_deletion_preview_computed` уровня DEBUG. Неразбираемое
тело запроса дает `profile_malformed_json` (WARNING).

Общие записи:

- `RequestLoggingMiddleware` (`wishenka/web/app.py`): метод, путь, статус и длительность запроса
  (INFO), необработанное исключение с трассировкой (ERROR). Сюда попадают и чтения при
  перепроверке.
- `BrowserSecurityMiddleware` (`wishenka/web/security.py`): `csrf_origin_mismatch`,
  `csrf_token_invalid` (WARNING). Этот слой внешний, поэтому для отклоненного им запроса записи
  `HTTP request completed` нет.
- `wishenka/auth/dependencies.py`: отказы аутентификации (WARNING).

### Log Structure

- Structured logs: да, поля передаются через `extra`; при `log_json` строки пишутся в JSON
  (`wishenka/logging.py`).
- Includes context: да, но состав полей зависит от события.
- Log levels: DEBUG, INFO, WARNING, ERROR.

### Чего журналы не показывают

Ограничения существовали до задачи и не изменены:

- Исход на стороне браузера (сообщение «не подтверждено», нажатие повтора, исключение в
  скрипте) на сервер не передается.
- Запрос, потерянный до сервера, не оставляет записи.
- Чтение при перепроверке не отличается в журнале от обычного чтения того же адреса.
- В `notification_global_updated` и `notification_wishlist_updated` нет `user_id`.

## Metrics Implementation

Метрики не добавлены. Поиск по `wishenka/` и `pyproject.toml` не нашел подключенной системы
метрик (Prometheus, Sentry, OpenTelemetry). Длительность и статус запросов доступны только из
журналов.

## Monitoring Integration

- [ ] Prometheus metrics: не подключены
- [ ] Grafana dashboards: нет в рамках задачи
- [ ] Alerting rules: нет в рамках задачи
- [ ] Log aggregation (ELK, Loki, etc.): в рамках задачи не настраивалась и не проверялась

## Validation Results

- `tests/test_personal_settings_observability.py` и `tests/test_observability.py`: 6 passed.
- Таблица событий составлена чтением кода. `account_deletion_failed` поиском по `tests/` не
  найден, то есть по имени тестами не проверяется.
- Новых записей нет, поэтому их формат, объем данных и сбор метрик проверять не на чем.
- `git status`: на стороне приложения изменен только `settings.js` (шаг 4).

## Notes

Диагностика ошибок в браузере, если она понадобится, должна оформляться отдельной задачей: это
изменение поведения с решениями о приватности и о приемнике данных.
