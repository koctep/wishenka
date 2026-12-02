# Failing Repro: WISHENKA-483

## Цель

Зафиксировать красные регрессионные автотесты для нового формата товарных URL Decathlon (`/es/p/<slug>/<id>/c<variant>`, `/p/<slug>/<id>/c<variant>`, а также вариантов без `c<variant>`: `/es/p/<slug>/<id>` и `/p/<slug>/<id>`) без изменения production-кода.

## Тестовый файл

- `tests/test_decathlon_support.py` (секция `7. New /es/p/<slug>/<id>/c<variant> format (WISHENKA-483)`, строки 420–517)

## Покрытые сценарии

1. `test_new_format_clean_url_and_product_identity`:
   - точная ссылка из Jira `https://www.decathlon.es/es/p/botas-calidas-de-senderismo-impermeables-hombre-mh500-negro/335920/c3` (с хостом `http://decathlon.es` и tracking-параметрами);
   - `/p/<slug>/<id>/c<variant>`;
   - `/es/p/<slug>/<id>` и `/p/<slug>/<id>` (без варианта);
   - проверка нормализации в `MarketplaceRegistry.clean_url` и непустого `product_identity`, содержащего `335920` (и `c3` при наличии варианта).
2. `test_new_format_product_identity_preserves_id_and_variant`:
   - проверка, что `product_identity` сохраняет `335920` и `c3` и различает другой ID (`999999`), другой вариант (`c4`) и URL без варианта.
3. `test_new_format_fetch_preview_extracts_metadata`:
   - сквозной офлайн-сценарий `ItemPreviewService.fetch_preview` (через `_offline_dns` и `offline_replay_route`) для точной ссылки из Jira: проверка дохождения до `fetcher` и извлечения `title`, `price` (`89.99`), `currency` (`EUR`), `image_url` и `store_name == "Decathlon"`.
4. `test_new_format_redirect_substitution_is_rejected`:
   - отклонение редиректов (`redirected_off_product`), подменяющих ID (`999999`), меняющих вариант (`c3` -> `c4`) или сбрасывающих вариант (`/es/p/<slug>/<id>`, `/p/<slug>/<id>`).

## Команда и результат запуска

```bash
td-log run test --task WISHENKA-483 -- .venv/bin/pytest tests/test_decathlon_support.py
```

- **Итог:** `10 failed, 64 passed in 0.31s` (exit code 1).
- **Причина падения:** `DecathlonRule._identify` в `wishenka/items/marketplaces.py` отклоняет пути формата `/es/p/<slug>/<id>/c<variant>` и `/p/<slug>/<id>`, из-за чего `product_identity` возвращает `None`, `clean_url` не нормализует хост, а `ItemPreviewService.fetch_preview` завершается с `fallback_reason == "not_a_product_link"`.
- Production-код не изменялся.
