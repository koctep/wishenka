# WISHENKA-483: Decathlon — поддержка товарных URL формата `/es/p/<slug>/<id>/c<variant>`

## Research

### Текущая реализация в кодовой базе

1. **Распознавание и очистка URL (`wishenka/items/marketplaces.py`):**
   - `DecathlonRule` (строки 965–1031) наследует `BaseMarketplaceRule` и задаёт:
     - `domains = ("decathlon.es",)`, `exact_domain_match = True`, `allowed_hosts = _DECATHLON_HOSTS` (`{"decathlon.es", "www.decathlon.es"}`).
     - `requires_product_url = True`, `strict_pricing = True`, `store_name_overrides_page = True`.
   - `DecathlonRule._identify(url)` использует общий SSRF/path-валидатор `_parse_safe_path_url(self, url)` (строки 646–674), который проверяет схему (`http`/`https`), отсутствие порта и matrix-параметров, допустимый хост, отсутствие управляющих/опасных символов (`_BAD_PATH_RE`), сегментов `.`/`..` и закодированных разделителей `/` / `\`.
   - Сейчас `_identify` принимает только старые пути с маркером `_` и сегментом `R-p-<id>`:
     - `/es/p/<slug>/_/R-p-<id>` (5 сегментов)
     - `/p/<slug>/_/R-p-<id>` (4 сегмента)
   - Для целевого URL `https://www.decathlon.es/es/p/botas-calidas-de-senderismo-impermeables-hombre-mh500-negro/335920/c3` сегменты пути имеют вид `["es", "p", "<slug>", "335920", "c3"]`, из-за чего `segments[3] == "_"` и `_DECATHLON_PRODUCT_RE` (`R-p-(?P<id>...)`) не срабатывают, `_identify` возвращает `None`, а `product_identity` возвращает `None`.

2. **Конвейер предпросмотра (`wishenka/items/service.py`, `wishenka/items/fetcher.py`, `wishenka/items/parser.py`):**
   - В `ItemPreviewService.fetch_preview` (`wishenka/items/service.py`, строки 189–191): при `rule.requires_product_url == True` вычисляется `source_id = product_rule.product_identity(target_url)`. Если `source_id is None`, загрузка не выполняется и возвращается fallback с `fallback_reason = "not_a_product_link"`.
   - При каждом редиректе/финальном ответе (`service.py`, строка 481) проверяется `product_rule.product_identity(response_url) != source_id`. При несовпадении возвращается fallback `redirected_off_product`.
   - Защита от SSRF и антибот-страниц обеспечивается в `fetcher.py` и `ssrf.py` независимо от формата пути. Извлечение метаданных (`HtmlMetadataExtractor` в `parser.py`) уже поддерживает JSON-LD/OpenGraph и `strict_pricing` для Decathlon.

3. **Тестовое покрытие (`tests/test_decathlon_support.py`):**
   - Используется полностью офлайн-режим (`_offline_dns` + `offline_replay_route` / кассеты) без обращения к живому сайту и без обхода антибот-защиты.

## Implementation Plan

1. Расширить `DecathlonRule` в `wishenka/items/marketplaces.py`:
   - Добавить регулярные выражения для нового формата пути: числовой идентификатор товара (`_DECATHLON_NEW_ID_RE = re.compile(r"(?P<id>\d{4,16})")`) и необязательный сегмент варианта (`_DECATHLON_NEW_VARIANT_RE = re.compile(r"[cC](?P<variant>\d{1,8})")`).
   - Вынести разбор пути в вспомогательные ветки/метод внутри `DecathlonRule._identify`, сохранив общую проверку `_parse_safe_path_url`, запрет `trailing_slash` и проверку `_DECATHLON_SLUG_RE` для `<slug>`.
   - Поддержать форматы:
     - Существующие: `/es/p/<slug>/_/R-p-<id>` и `/p/<slug>/_/R-p-<id>` → `pid = f"dec:{id}"`.
     - Новые с вариантом: `/es/p/<slug>/<id>/c<variant>` и `/p/<slug>/<id>/c<variant>` → `pid = f"dec:{id}:c{variant}"` (с нормализацией `c` в нижний регистр в `product_identity`, чтобы `/c3` и `/C3` совпадали, а `/c3` и `/c4` различались).
     - Новые без варианта: `/es/p/<slug>/<id>` и `/p/<slug>/<id>` → `pid = f"dec:{id}"` (при этом редирект с `/c3` на URL без `/c3` или на `/c4` будет отклонён как `redirected_off_product`).
   - Сохранить фильтрацию query-параметров (`_filter_variants`), логирование `marketplace_url_cleaned` и нормализацию хоста к `https://www.decathlon.es` в `clean_url`.
2. Обновить офлайн-тесты в `tests/test_decathlon_support.py`:
   - Покрыть `clean_url`, `product_identity`, отклонение небезопасных/нетоварных путей, проверку редиректов (сохранение `335920` и `c3`, отклонение подмены на другой ID или `c4`), а также сквозной сценарий `ItemPreviewService.fetch_preview` через `offline_replay_route` для `https://www.decathlon.es/es/p/botas-calidas-de-senderismo-impermeables-hombre-mh500-negro/335920/c3` (включая извлечение метаданных и деградацию при антиботе).

**Mandatory — Failing Repro (next Step 3):**
- **Где:** `tests/test_decathlon_support.py` (новый параметризованный/сценарный тест с `@pytest.mark.timeout(15)` и офлайн-маршрутом `offline_replay_route`).
- **Что проверяет:**
  1. `MarketplaceRegistry.clean_url` и `DecathlonRule.product_identity` для `https://www.decathlon.es/es/p/botas-calidas-de-senderismo-impermeables-hombre-mh500-negro/335920/c3` (и с tracking-параметрами): возвращает непустую идентичность, содержащую `335920` и `c3`, и отличает её от другого ID и варианта `c4`.
  2. `ItemPreviewService().fetch_preview(...)` через `offline_replay_route` доходит до загрузки HTML и извлекает название, цену, валюту `EUR`, изображение и `store_name == "Decathlon"` вместо падения в `fallback_reason == "not_a_product_link"`.
- **Как воспроизвести падение без сети:** Используется фикстура `_offline_dns` и `offline_replay_route` в `tests/test_decathlon_support.py`; до правки `DecathlonRule._identify` тест падает, так как `product_identity` возвращает `None`, а `fetch_preview` завершается с `fallback_reason == "not_a_product_link"`.
- **Последовательность:** исследование → красный тест (Step 3) → правка `DecathlonRule` до зелёного прогона (Step 4).

## Architecture

### Диаграмма взаимодействия модулей

```mermaid
flowchart LR
    U["Input URL"] --> S["ItemPreviewService.fetch_preview"]
    S --> R["MarketplaceRegistry.get_rule -> DecathlonRule"]
    R --> P["_parse_safe_path_url (SSRF / path safety)"]
    P --> I["DecathlonRule._identify"]
    I -->|"/es/p/slug/_/R-p-id или /p/slug/_/R-p-id"| PID1["pid = dec:{id}"]
    I -->|"/es/p/slug/id/cN или /p/slug/id/cN"| PID2["pid = dec:{id}:c{N}"]
    I -->|"/es/p/slug/id или /p/slug/id"| PID3["pid = dec:{id}"]
    PID1 & PID2 & PID3 --> F["Fetcher + Redirect Check (product_identity == source_id)"]
    F --> M["HtmlMetadataExtractor (strict_pricing, Decathlon)"]
```

### Модули и ответственности

- **`wishenka/items/marketplaces.py` (`DecathlonRule`)**:
  - Единственная точка изменения в production-коде.
  - `_identify(self, url: str) -> tuple[str, str, list[tuple[str, str]]] | None`:
    - Применяет `_parse_safe_path_url(self, url)` и отбрасывает URL с завершающим `/`.
    - Унифицированно разбирает оба семейства путей:
      1. Legacy-формат (`segments` заканчиваются на `["_", "R-p-<id>"]`, префикс `/es/p/<slug>` или `/p/<slug>`).
      2. Новый формат (префикс `/es/p` или `/p`, далее `<slug>`, числовой `<id>`, опционально `c<variant>`).
    - Возвращает канонический `pid`, нормализованный путь `"/" + "/".join(segments)` и query-пары для последующей фильтрации `_filter_variants`.
  - `product_identity(self, url: str) -> str | None` и `clean_url(self, url: str) -> str`:
    - Интерфейсы остаются без изменений; `clean_url` продолжает логировать `marketplace_url_cleaned` (`url_domain="decathlon"`) и удалять tracking-параметры.
- **`wishenka/items/service.py` и `wishenka/items/fetcher.py`**:
  - Изменения не требуются: существующая проверка `product_rule.product_identity(response_url) != source_id` автоматически защищает от подмены как товара (`335920`), так и варианта (`c3` → `c4`).
- **`tests/test_decathlon_support.py`**:
  - Регрессионные и сквозные офлайн-тесты нового формата без обращения к живой сети.

## Q&A

- **Нужен ли живой HTTP-запрос к `www.decathlon.es` в тестах?**
  Нет. В CI и локальных тестах используются офлайн-маршруты (`offline_replay_route` и синтетические HTML/кассеты), что проверяет полный путь от `DecathlonRule` и `ItemPreviewService` до `fetcher` и `HtmlMetadataExtractor` без сетевой нестабильности и без обхода антибот-защиты.
- **Почему вариант `c3` включается в `product_identity`, а не только в `clean_url`?**
  Чтобы проверка редиректов в `ItemPreviewService` (`product_identity(response_url) != source_id`) гарантированно отклоняла редирект, подменяющий выбранный вариант (например, с `c3` на `c4`) или сбрасывающий вариант на URL без `c<variant>`.
