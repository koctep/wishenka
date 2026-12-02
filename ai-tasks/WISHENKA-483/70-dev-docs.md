# Step 8: Developer Documentation — WISHENKA-483

## Обновлённая документация

- [doc/dev/items.md](file:///home/src/doc/dev/items.md)

## Внесённые изменения

1. **Обзор поддерживаемых магазинов (раздел 1)**:
   - Обновлено описание Decathlon (`WISHENKA-417`, `WISHENKA-483`): добавлены новые товарные пути `/es/p/<slug>/<id>/c<variant>`, `/p/<slug>/<id>/c<variant>`, `/es/p/<slug>/<id>` и `/p/<slug>/<id>` наряду с legacy-форматом `/es/p/<slug>/_/R-p-<id>` и `/p/<slug>/_/R-p-<id>`, а также нормализация `product_identity` (`dec:<id>` / `dec:<id>:c<variant>`).
2. **Правило `DecathlonRule` (раздел 2)**:
   - Задокументировано извлечение идентификатора через `DecathlonRule._extract_pid` с регулярными выражениями `_DECATHLON_PRODUCT_RE` (`R-p-(?P<id>[A-Za-z0-9_-]{4,32})`), `_DECATHLON_NEW_ID_RE` (`(?P<id>\d{4,16})`) и `_DECATHLON_NEW_VARIANT_RE` (`[cC](?P<variant>\d{1,8})`).
   - Задокументирована нормализация `product_identity`: `dec:<id>` для legacy `R-p-<id>` и нового `<id>` без варианта, `dec:<id>:c<variant>` (в нижнем регистре `:c<variant>`) для путей с `/c<variant>` / `/C<variant>` (плюс `?{urlencode(kept)}` при наличии разрешённых query-параметров) для защиты от подмены товара при редиректах.
3. **Каталог кассет (раздел 4)**:
   - Подтверждено, что количество эталонных YAML-кассет не изменилось (по-прежнему 39 кассет, у Decathlon — 2 синтетические кассеты); тест-кейсы для новых форматов путей добавлены inline в `tests/test_decathlon_support.py`.
4. **Известные ограничения и тесты (раздел 5i)**:
   - Обновлены ссылки на новые форматы путей, `_DECATHLON_NEW_ID_RE`, `_DECATHLON_NEW_VARIANT_RE`, нормализацию `dec:<id>:c<variant>` и покрытие в `tests/test_decathlon_support.py`.
