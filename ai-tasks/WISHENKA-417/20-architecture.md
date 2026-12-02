# WISHENKA-417: Поддержка ссылок на товары Decathlon (`decathlon.es`)

## Research

Применяются стандарты `lsr-python` (типизация, `pytest.mark.timeout`, структурированное логирование) и архитектурный паттерн задач WISHENKA-410–416 (`AmazonEsRule`, `AliExpressRule`, `TemuRule`, `MiraviaRule`, `ElCorteInglesRule`, `PcComponentesRule`, `MediaMarktRule`).

В [marketplaces.py](file:///home/src/wishenka/items/marketplaces.py#L108-L250) класс `BaseMarketplaceRule` предоставляет общие хелперы `exact_domain_match`, `allowed_hosts`, `_parse_allowed_url`, `_filter_variant_params` (возвращающий сохранённые ключи в порядке объявления `variant_keys`) и `_log_url_cleaned`, а также модуль содержит общий валидатор пути [`_parse_safe_path_url`](file:///home/src/wishenka/items/marketplaces.py#L646-L674). Модули [parser.py](file:///home/src/wishenka/items/parser.py) и [service.py](file:///home/src/wishenka/items/service.py) обобщённо читают политики правила (`store_name_overrides_page`, `strict_pricing`, `requires_product_url`), поэтому поддержка `decathlon.es` реализуется добавлением `DecathlonRule` в [wishenka/items/marketplaces.py](file:///home/src/wishenka/items/marketplaces.py) **без изменения** `parser.py`, `service.py`, `fetcher.py`, `rules_config.py`, `schemas.py`, `models.py` и правил других магазинов.

### Веб-исследование структуры URL и защиты `decathlon.es`

По результатам открытого веб-поиска (без обхода anti-bot защиты и без прямых запросов к защищённым страницам):

1. **Основные типы товарных URL на `decathlon.es` / `www.decathlon.es`**:
   - **Стандартная товарная страница**:
     `https://www.decathlon.es/es/p/<product-slug>/_/R-p-<product_id>` (например, `https://www.decathlon.es/es/p/tienda-de-campana-domo-de-trekking-2-plazas-mt900/_/R-p-301558`), а также вариант без префикса языка `/es` (`https://www.decathlon.es/p/<product-slug>/_/R-p-<product_id>`), где `R-p-<product_id>` — уникальный идентификатор товара в каталоге Decathlon (числовой или буквенно-цифровой для marketplace-позиций, например `mp_...` / `X...`).
   - **Нетоварные страницы**:
     Корень `/`, разделы и категории (`/es/deportes/...`, `/es/c/...`, `/es/browse/...`), поиск (`/es/search?Ntt=...`), корзина, оформление заказа и личный кабинет (`/es/cart`, `/es/checkout`, `/es/wishlist`, `/es/myaccount`), а также пути под `/es/p/...` без разделителя `/_/` и маркера `R-p-<id>`.
2. **Варианты, модели и цвета**:
   - Конкретная модель/цвет (modèle couleur) и вариант товара в URL `decathlon.es` передаются через query-параметры: `mc` (код модели/цвета, например `mc=8501684`) и `c` (название цвета, например `c=GRIS`), а также возможны общие параметры варианта/предложения (`talla`, `size`, `color`, `variant`, `sku`, `sku_id`, `offer`, `offer_id`, `seller`, `seller_id`, `id`).
   - Рекламные и навигационные параметры (`utm_*`, `gclid`, `fbclid`, `ref`, `src`, `from`, `Ntt`, `q`, `query`, `sort`, `page` и др.) должны удаляться.
3. **Защита от ботов (anti-bot)**:
   - `decathlon.es` использует enterprise WAF / anti-bot защиту (уровня Cloudflare / Akamai / DataDome), которая при автоматических HTTP-запросах может возвращать `403 Forbidden`, JS-challenge или CAPTCHA.
   - Обход anti-bot/CAPTCHA и браузерный рендеринг **не применяются**; при получении защитной страницы сервис штатно деградирует к ручному заполнению (`anti_bot_challenge` / `http_error` / `redirected_off_product`), сохраняя `store_name="Decathlon"` и очищенную ссылку.
   - Для офлайн-тестирования используются синтетические YAML-кассеты `tests/cassettes/marketplaces/decathlon_product.yaml` и `tests/cassettes/marketplaces/decathlon_antibot.yaml`. Проверка реальных HTTP-ответов магазина фиксируется как остаточный риск на Шаге 7.

### Базовые измерения на текущем коде (до изменений)

Проверено локальным прогоном `.venv/bin/python` (без сети):

| Проверка | Текущее поведение (до) | Источник |
| -------- | ------------------------ | -------- |
| `MarketplaceRegistry.get_rule(url)` для `decathlon.es` и `www.decathlon.es` | `None` | [marketplaces.py](file:///home/src/wishenka/items/marketplaces.py) |
| `MarketplaceRegistry.derive_store_name(url)` | `None` | [marketplaces.py](file:///home/src/wishenka/items/marketplaces.py) |
| `parser.derive_store_name(url)` | `"decathlon.es"` | [parser.py](file:///home/src/wishenka/items/parser.py) |
| `clean_url("https://www.decathlon.es/es/p/tienda-de-campana-domo-de-trekking-2-plazas-mt900/_/R-p-301558?mc=8501684&c=GRIS&utm_source=x&gclid=y")` | Удаляет `utm_source` и `gclid`, но не нормализует хост к `www.decathlon.es` и не фильтрует шумовые параметры по allowlist | [marketplaces.py](file:///home/src/wishenka/items/marketplaces.py) |
| Испанские цены (`12,34 €`, `1.234,56 €`, `1 234,56 €`, `€ 9,99`, `12,34 EUR`, `EUR 12,34`) | `parse_decimal_price` + `normalize_currency` уже разбирают корректно в `EUR` | [parser.py](file:///home/src/wishenka/items/parser.py) |
| `CHALLENGE_SIGNATURES` | 30 записей; новые сигнатуры не добавляются без живых образцов | [service.py](file:///home/src/wishenka/items/service.py) |
| Кассеты в `tests/cassettes/marketplaces/` | 24 файла | `tests/cassettes/marketplaces/` |

## Implementation Plan

1. **Шаг 3 (сначала — красные тесты и синтетические кассеты)**:
   - Создать синтетические кассеты `tests/cassettes/marketplaces/decathlon_product.yaml` и `tests/cassettes/marketplaces/decathlon_antibot.yaml`.
   - Создать `tests/test_decathlon_support.py` с пер-хостовым офлайн-стабом DNS (`_offline_dns`), сбросом реестра (`_reset_registry`) и `pytestmark = pytest.mark.timeout(15)`.
2. **Шаг 4 (реализация до зелёных тестов)**:
   - Добавить `DecathlonRule` в [wishenka/items/marketplaces.py](file:///home/src/wishenka/items/marketplaces.py), зарегистрировать в `_BUILTIN_RULES` (после `MediaMarktRule`) и экспортировать в `__all__`.
   - Не изменять `parser.py`, `service.py`, `fetcher.py`, `rules_config.py`, `schemas.py`, `models.py` и правила других магазинов.
3. **Шаги 5–8**:
   - Очистка кода и статический анализ (`make check`), проверка наблюдаемости (`marketplace_url_cleaned`, `marketplace_rule_matched`, `strict_price_dropped`), фиксация остаточных рисков в `60-tech-debt.md` (включая проверку реальных ответов `decathlon.es` без обхода anti-bot), обновление `doc/dev/items.md`.

**Mandatory — Failing Repro (next Step 3):**
- **Где**: `tests/test_decathlon_support.py` + синтетические кассеты `tests/cassettes/marketplaces/decathlon_product.yaml` (200 OK, OG + JSON-LD `Product` с ценой в `EUR`, без сигнатур из `CHALLENGE_SIGNATURES`) и `tests/cassettes/marketplaces/decathlon_antibot.yaml` (403 Forbidden).
- **Как форсируется падение без внешних зависимостей**: пер-хостовый DNS-стаб (`wishenka.items.fetcher.resolve_and_validate_host` возвращает `["8.8.8.8"]` только для разрешённых тестовых хостов, литеральные IP идут в реальный `resolve_and_validate_host` для проверки SSRF) + `offline_replay_route` / `cassette_replay_routes`.
- **Что проверяет красный тест (до реализации `DecathlonRule`)**:
  1. **Хосты и область**: `MarketplaceRegistry.get_rule` для `decathlon.es` и `www.decathlon.es` не `None`, `store_name == "Decathlon"` (`derive_store_name` и `parser.derive_store_name`); out-of-scope guard для `m.decathlon.es`, `decathlon.fr`, `decathlon.de`, `www.www.decathlon.es`, `decathlon.es.evil.example` (зелёный до и после).
  2. **Распознавание товарных ссылок и `clean_url`**: товарные ссылки `/es/p/<slug>/_/R-p-<id>` и `/p/<slug>/_/R-p-<id>` (включая marketplace ID); сохранение параметров варианта/модели (`mc`, `c`, `talla`, `size`, `color`, `variant`, `sku`, `sku_id`, `offer`, `offer_id`, `seller`, `seller_id`, `id`) в каноническом порядке `variant_keys`; удаление трекинга (`utm_*`, `gclid`, `fbclid`, `ref`, `src`, `from`, `Ntt`, `q`, `query`, `sort`, `page`); нормализация к `https://www.decathlon.es/...`; идемпотентность; логирование `marketplace_url_cleaned` с `url_domain="decathlon"`.
  3. **Нетоварные и небезопасные ссылки**: `/`, `/es/deportes/camping`, `/es/search?Ntt=tienda`, `/es/cart`, `/es/p/solo-slug`, `..`, `%00`, кривой порт, userinfo -> `product_identity is None`, `service` деградирует с `fallback_reason="not_a_product_link"` без обращения к сети.
  4. **Строгое извлечение цен и испанский формат (`strict_pricing=True`)**: `12,34 €`, `1.234,56 €`, `1 234,56 €`, `€ 9,99`, `12,34 EUR`, `EUR 12,34` -> корректный `float`/`int` + `EUR`; цена без валюты, `"$12.34"`, `AggregateOffer` с разными ценами, список разных `Offer` -> `price is None` и `currency is None`; `og:site_name` не перезаписывает `"Decathlon"`.
  5. **Редиректы, SSRF и anti-bot**: редирект с короткой/внешней ссылки или того же товара (с/без трекинга) успешен; редирект на главную, категорию, другой товар, другой вариант (`mc`) или `m.decathlon.es` -> `redirected_off_product`; редирект на `http://127.0.0.1/` -> `ssrf_blocked`; кассета `decathlon_antibot` (403) и 200 OK с общей сигнатурой -> `anti_bot_challenge` с `store_name="Decathlon"`; кассета `decathlon_product` -> `is_fallback=False`, `currency="EUR"`, `store_name="Decathlon"`.
  6. **Совместимость**: все существующие маркетплейсы (`ozon`, `wildberries`, `yandex_market`, `avito`, `megamarket`, `amazon_es`, `aliexpress`, `temu`, `miravia`, `elcorteingles`, `pccomponentes`, `mediamarkt`) и `_BUILTIN_RULES` работают без регрессий; `test_marketplace_cassettes.py --verify` проходит.
- **Последовательность**: исследование (Шаг 2) → красные тесты и кассеты (Шаг 3) → реализация `DecathlonRule` до зелёного состояния (Шаг 4).

## Architecture

### Схема взаимодействия модулей

```mermaid
flowchart LR
  UI["Wish Form / API"] --> SVC["service.ItemPreviewService"]
  SVC -->|"clean_url / get_rule"| REG["marketplaces.MarketplaceRegistry"]
  REG -->|"builtin rules (always-on)"| DEC["DecathlonRule (NEW)"]
  REG -->|"builtin rules"| OTHER["AmazonEs / AliExpress / Temu / Miravia / ElCorteIngles / PcComponentes / MediaMarkt"]
  REG -->|"snapshot rules"| SNAP["Ozon / WB / YM / Avito / Megamarket"]
  DEC -->|"base helpers + _parse_safe_path_url"| BASE["BaseMarketplaceRule"]
  SVC -->|"requires_product_url: product_identity"| DEC
  SVC -->|"SSRF-safe HTTP fetch"| FET["fetcher"]
  SVC -->|"challenge check (403/429/503 + existing signatures)"| SIG["CHALLENGE_SIGNATURES"]
  SVC -->|"extract metadata"| PAR["parser.HtmlMetadataExtractor"]
  PAR -->|"strict_pricing & store_name_overrides_page"| DEC
  PAR -->|"JSON-LD -> OG -> Microdata -> HTML"| CASC["parse_decimal_price / explicit_currency"]
```

### Модули и ответственность

| Модуль | Статус | Ответственность |
| ------ | ------ | --------------- |
| [wishenka/items/marketplaces.py](file:///home/src/wishenka/items/marketplaces.py) | **Изменяется** | Новый класс `DecathlonRule`, константы `_DECATHLON_*`, регистрация в `_BUILTIN_RULES`, экспорт в `__all__`. Переиспользует хелперы `BaseMarketplaceRule` и `_parse_safe_path_url`. |
| [wishenka/items/parser.py](file:///home/src/wishenka/items/parser.py) | **Не изменяется** | Обобщённо читает `strict_pricing` и `store_name_overrides_page`; уже поддерживает испанский формат цен и `EUR`. |
| [wishenka/items/service.py](file:///home/src/wishenka/items/service.py) | **Не изменяется** | Обобщённо читает `requires_product_url` и `product_identity` до и после редиректов; обрабатывает `403/429/503` и `CHALLENGE_SIGNATURES`. |
| `fetcher.py`, `ssrf.py`, `rules_config.py`, `schemas.py`, `models.py` | **Не изменяются** | Действуют существующие SSRF-проверки, таймауты, лимиты размера и кэширование. |
| `tests/test_decathlon_support.py`, `tests/cassettes/marketplaces/decathlon_{product,antibot}.yaml` | **Новые (Шаг 3)** | Офлайн-тесты и синтетические кассеты (всего кассет в каталоге: 24 → 26). |

### Детальный дизайн `DecathlonRule`

`DecathlonRule` наследует `BaseMarketplaceRule`:

- **Атрибуты политики**:
  - `domains = ("decathlon.es",)`
  - `store_name = "Decathlon"`
  - `store_icon_url = None`
  - `store_name_overrides_page = True`
  - `strict_pricing = True`
  - `requires_product_url = True`
  - `exact_domain_match = True`
  - `allowed_hosts = _DECATHLON_HOSTS = frozenset({"decathlon.es", "www.decathlon.es"})`
- **Идентификация и валидация пути (`_identify(url)`)**:
  - Вызывает `_parse_safe_path_url(self, url)` (проверяет длину `<= 4096`, допустимые ASCII-символы, `_parse_allowed_url`, `http`/`https`, отсутствие порта/params, непустые сегменты без `..`/`.`/`\`/`%2e`).
  - Проверяет формат товарного пути:
    - `len(segments) == 5 and segments[0].lower() == "es" and segments[1].lower() == "p" and segments[3] == "_"` **или** `len(segments) == 4 and segments[0].lower() == "p" and segments[2] == "_"`;
    - сегмент slug (`segments[-3]`) непустой и соответствует `_DECATHLON_SLUG_RE = re.compile(r"[A-Za-z0-9_.~%-]+")`;
    - последний сегмент `segments[-1]` соответствует `_DECATHLON_PRODUCT_RE = re.compile(r"R-p-(?P<id>[A-Za-z0-9_-]{4,32})")` → `pid = f"dec:{match.group('id')}"`.
  - Нормализует путь без завершающего слэша: `normalized_path = "/" + "/".join(segments)`.
  - Возвращает `(pid, normalized_path, parse_qsl(query_str, keep_blank_values=True))` или `None`.
- **Фильтрация параметров вариантов и моделей (`_filter_variants(query)`)**:
  - Использует `self._filter_variant_params(query, variant_keys=_DECATHLON_VARIANT_KEYS, value_validator=_DECATHLON_VARIANT_VAL_RE.fullmatch, dedup_as_removed=True)`, где:
    - `_DECATHLON_VARIANT_KEYS = ("mc", "c", "talla", "size", "color", "variant", "sku", "sku_id", "offer", "offer_id", "seller", "seller_id", "id")` (в нижнем регистре; `_filter_variant_params` возвращает сохранённые параметры в порядке объявления `variant_keys`);
    - `_DECATHLON_VARIANT_VAL_RE = re.compile(r"[A-Za-z0-9_. -]{1,64}")`.
- **Очистка URL (`clean_url`)**:
  - Если `_identify(url)` вернул `None`: делегирует `super().clean_url(url)`.
  - Если `_identify(url)` успешен: собирает `urlunsplit(("https", "www.decathlon.es", normalized_path, urlencode(kept), ""))` и вызывает `self._log_url_cleaned(removed, url_domain="decathlon")`.
- **Идентичность товара (`product_identity`)**:
  - Возвращает `f"{pid}?{urlencode(kept)}"` при наличии сохранённых параметров варианта/модели, иначе `pid`.

### Принятые решения и риски

1. **Ограничение области доменом `decathlon.es` и `www.decathlon.es`**: поддомены (`m.decathlon.es`) и другие страновые домены (`decathlon.fr`, `decathlon.de`, `decathlon.com`) исключены через `exact_domain_match=True` и `allowed_hosts`, что соответствует границам задачи.
2. **Allowlist параметров модели и варианта**: гарантирует удаление трекинга (`utm_*`, `gclid`, `fbclid`, `ref`, `Ntt`, `q`, `query`, `sort`, `page`) при сохранении `mc`, `c`, `talla`, `size`, `color`, `variant`, `sku`, `offer` и др. *Принятый риск*: нестандартный query-ключ для конкретного варианта или отдельный домен коротких ссылок «Поделиться» (если используется магазином) могут потребовать расширения после проверки живых URL (риск Шага 7).
3. **Синтетические кассеты вместо живых запросов**: из-за anti-bot защиты на `decathlon.es` и запрета на обход CAPTCHA/anti-bot тесты используют синтетические кассеты. Проверка реальной HTML-разметки, формата JSON-LD/OG и возможных 200-OK challenge-страниц выносится в остаточный риск на Шаге 7.

## Q&A

- **Q: Требуется ли изменение `parser.py` или `service.py`?**
  A: Нет. `BaseMarketplaceRule` уже предоставляет все необходимые хуки, а `parse_decimal_price` корректно разбирает испанский формат цен в евро.
- **Q: В каком порядке сохраняются query-параметры при нормализации?**
  A: `BaseMarketplaceRule._filter_variant_params` выводит сохранённые ключи в каноническом порядке объявления `_DECATHLON_VARIANT_KEYS` (в нижнем регистре), независимо от порядка во входном URL.
- **Q: Почему `require_bound_offer` оставлен `False`?**
  A: Чтобы не отбрасывать валидные цены из OpenGraph/Microdata или JSON-LD, когда `Offer.url` не совпадает буквально с URL с query-параметрами модели/цвета (`mc`, `c`). Защита от неоднозначных цен обеспечивается `strict_pricing = True`.
