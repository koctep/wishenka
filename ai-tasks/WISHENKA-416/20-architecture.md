# WISHENKA-416: Поддержка магазина MediaMarkt при добавлении желаний

## Research

Применяются стандарты `lsr-python` (типизация, `pytest.mark.timeout`, структурированное логирование) и архитектурный паттерн задач WISHENKA-410–415 (`AmazonEsRule`, `AliExpressRule`, `TemuRule`, `MiraviaRule`, `ElCorteInglesRule`, `PcComponentesRule`).

После рефакторинга WISHENKA-465 класс `BaseMarketplaceRule` в [marketplaces.py](file:///home/src/wishenka/items/marketplaces.py#L108-L250) предоставляет общие хелперы `exact_domain_match`, `allowed_hosts`, `_parse_allowed_url`, `_filter_variant_params` (возвращающий сохранённые ключи в порядке объявления `variant_keys`, а не в порядке входного query) и `_log_url_cleaned`, а также модуль содержит общий валидатор пути `_parse_safe_path_url` (WISHENKA-415). Модули [parser.py](file:///home/src/wishenka/items/parser.py) и [service.py](file:///home/src/wishenka/items/service.py) обобщённо читают политики правила (`store_name_overrides_page`, `strict_pricing`, `requires_product_url`), поэтому поддержка MediaMarkt реализуется добавлением `MediaMarktRule` в `wishenka/items/marketplaces.py` **без изменения** `parser.py`, `service.py`, `fetcher.py`, `rules_config.py`, `schemas.py`, `models.py` и правил других магазинов.

### Веб-исследование структуры URL и защиты `mediamarkt.es`

По результатам открытого веб-поиска (без обхода anti-bot защиты и без прямых запросов к защищённым страницам):

1. **Основные типы товарных URL на `mediamarkt.es` / `www.mediamarkt.es`**:
   - **Стандартная товарная страница**:
     `https://www.mediamarkt.es/es/product/_<slug>-<sku>.html` (например, `https://www.mediamarkt.es/es/product/_ok-owm-6143-d-6-kg-169976364.html`), а также вариант без префикса `/es` (`/product/_<slug>-<sku>.html`), где `<sku>` — числовой идентификатор товара перед `.html`.
   - **Нетоварные страницы**:
     Корень `/`, страницы категорий (`/es/category/...`), поиск (`/es/search.html?query=...`), промо- и сервисные разделы (`/es/specials/...`, `/es/service/...`, `/es/shop/...`, `/es/campaign/...`), корзина и профиль (`/checkout`, `/cart`, `/wishlist`, `/myaccount`).
2. **Варианты, модели и предложения маркетплейса**:
   - На маркетплейсе MediaMarkt (платформа Mirakl) предложения сторонних продавцов и варианты товара передаются в query-параметрах (`offerId` / `offer_id` / `offer`, `sellerId` / `seller_id` / `seller`, `sku` / `sku_id`, `model`, `variant`, `color`, `size`, `capacity`, `id`).
   - Рекламные и навигационные параметры (`utm_*`, `gclid`, `fbclid`, `ref`, `src`, `from`, `q`, `query`, `sort`, `page` и др.) должны удаляться.
3. **Защита от ботов (anti-bot)**:
   - `mediamarkt.es` использует enterprise WAF / защиту от ботов (**Cloudflare** / **Akamai**), которая при автоматических запросах может возвращать `403 Forbidden`, JS-challenge или CAPTCHA.
   - Обход anti-bot/CAPTCHA и браузерный рендеринг **не применяются**; при получении защитной страницы сервис штатно деградирует к ручному заполнению (`anti_bot_challenge` / `http_error` / `redirected_off_product`), сохраняя `store_name="MediaMarkt"` и очищенную ссылку.
   - Для офлайн-тестирования используются синтетические YAML-кассеты `tests/cassettes/marketplaces/mediamarkt_product.yaml` и `tests/cassettes/marketplaces/mediamarkt_antibot.yaml`. Проверка реальных HTTP-ответов магазина фиксируется как остаточный риск на Шаге 7.

### Базовые измерения на текущем коде (до изменений)

Проверено локальным прогоном `.venv/bin/python` (без сети):

| Проверка | Текущее поведение (до) | Источник |
| -------- | ------------------------ | -------- |
| `MarketplaceRegistry.get_rule(url)` для `mediamarkt.es` и `www.mediamarkt.es` | `None` | `marketplaces.py` |
| `MarketplaceRegistry.derive_store_name(url)` | `None` | `marketplaces.py` |
| `parser.derive_store_name(url)` | `"mediamarkt.es"` | `parser.py` |
| `clean_url("https://www.mediamarkt.es/es/product/_ok-owm-6143-d-6-kg-169976364.html?utm_source=x&gclid=y&offerId=123")` | Удаляет `utm_source` и `gclid`, но не нормализует хост к `www.mediamarkt.es` и не фильтрует шумовые параметры по allowlist | `marketplaces.py` |
| Испанские цены (`12,34 €`, `1.234,56 €`, `1 234,56 €`, `€ 9,99`, `12,34 EUR`, `EUR 12,34`) | `parse_decimal_price` + `normalize_currency` уже разбирают корректно в `EUR` | `parser.py` |
| `CHALLENGE_SIGNATURES` | 30 записей; новые сигнатуры не добавляются без живых образцов | `service.py` |
| Кассеты в `tests/cassettes/marketplaces/` | 22 файла | `tests/cassettes/marketplaces/` |

## Implementation Plan

1. **Шаг 3 (сначала — красные тесты и синтетические кассеты)**:
   - Создать синтетические кассеты `tests/cassettes/marketplaces/mediamarkt_product.yaml` и `tests/cassettes/marketplaces/mediamarkt_antibot.yaml`.
   - Создать `tests/test_mediamarkt_support.py` с офлайн-стабом DNS (`_offline_dns`), сбросом реестра (`_reset_registry`) и `pytestmark = pytest.mark.timeout(15)`.
2. **Шаг 4 (реализация до зелёных тестов)**:
   - Добавить `MediaMarktRule` в [wishenka/items/marketplaces.py](file:///home/src/wishenka/items/marketplaces.py), зарегистрировать в `_BUILTIN_RULES` (после `PcComponentesRule`) и экспортировать в `__all__`.
   - Не изменять `parser.py`, `service.py`, `fetcher.py`, `rules_config.py`, `schemas.py`, `models.py` и правила других магазинов.
3. **Шаги 5–8**:
   - Очистка кода и статический анализ (`make check`), проверка наблюдаемости (`marketplace_url_cleaned`, `marketplace_rule_matched`, `strict_price_dropped`), фиксация остаточных рисков в `60-tech-debt.md` (включая проверку реальных ответов `mediamarkt.es` без обхода anti-bot), обновление `doc/dev/items.md`.

**Mandatory — Failing Repro (next Step 3):**
- **Где**: `tests/test_mediamarkt_support.py` + синтетические кассеты `tests/cassettes/marketplaces/mediamarkt_product.yaml` (200 OK, OG + JSON-LD `Product` с ценой в `EUR`, без сигнатур из `CHALLENGE_SIGNATURES`) и `tests/cassettes/marketplaces/mediamarkt_antibot.yaml` (403 Forbidden).
- **Как форсируется падение без внешних зависимостей**: пер-хостовый DNS-стаб (`wishenka.items.fetcher.resolve_and_validate_host` возвращает `["8.8.8.8"]` только для разрешённых тестовых хостов, литеральные IP идут в реальный `resolve_and_validate_host` для проверки SSRF) + `offline_replay_route` / `cassette_replay_routes`.
- **Что проверяет красный тест (до реализации `MediaMarktRule`)**:
  1. **Хосты и область**: `MarketplaceRegistry.get_rule` для `mediamarkt.es` и `www.mediamarkt.es` не `None`, `store_name == "MediaMarkt"` (`derive_store_name` и `parser.derive_store_name`); out-of-scope guard для `m.mediamarkt.es`, `mediamarkt.de`, `mediamarkt.pt`, `www.www.mediamarkt.es`, `mediamarkt.es.evil.example` (зелёный до и после).
  2. **Распознавание товарных ссылок и `clean_url`**: товарные ссылки `/es/product/_ok-owm-6143-d-6-kg-169976364.html` и `/product/_ok-owm-6143-d-6-kg-169976364.html`; сохранение параметров предложения/модели/варианта (`offerid`, `offer_id`, `offer`, `sellerid`, `seller_id`, `seller`, `sku`, `sku_id`, `model`, `variant`, `color`, `size`, `capacity`, `id`) в каноническом порядке `variant_keys`; удаление трекинга (`utm_*`, `gclid`, `fbclid`, `ref`, `src`, `from`, `q`, `query`, `sort`, `page`); нормализация к `https://www.mediamarkt.es/...`; идемпотентность; логирование `marketplace_url_cleaned` с `url_domain="mediamarkt"`.
  3. **Нетоварные и небезопасные ссылки**: `/`, `/es/category/portatiles-153.html`, `/es/search.html?query=tv`, `/es/specials/ofertas`, `/cart`, `..`, `%00`, кривой порт, userinfo -> `product_identity is None`, `service` деградирует с `fallback_reason="not_a_product_link"` без обращения к сети.
  4. **Строгое извлечение цен и испанский формат (`strict_pricing=True`)**: `12,34 €`, `1.234,56 €`, `1 234,56 €`, `€ 9,99`, `12,34 EUR`, `EUR 12,34` -> корректный `float`/`int` + `EUR`; цена без валюты, `"$12.34"`, `AggregateOffer` с разными ценами, список разных `Offer` -> `price is None` и `currency is None`; `og:site_name` не перезаписывает `"MediaMarkt"`.
  5. **Редиректы, SSRF и anti-bot**: редирект на тот же товар (с/без трекинга) успешен; редирект на главную, категорию, другой товар, другой вариант/предложение или `m.mediamarkt.es` -> `redirected_off_product`; редирект на `http://127.0.0.1/` -> `ssrf_blocked`; кассета `mediamarkt_antibot` (403) и 200 OK с общей сигнатурой -> `anti_bot_challenge` с `store_name="MediaMarkt"`; кассета `mediamarkt_product` -> `is_fallback=False`, `currency="EUR"`, `store_name="MediaMarkt"`.
  6. **Совместимость**: все существующие маркетплейсы (`ozon`, `wildberries`, `yandex_market`, `avito`, `megamarket`, `amazon_es`, `aliexpress`, `temu`, `miravia`, `elcorteingles`, `pccomponentes`) и `_BUILTIN_RULES` работают без регрессий; `test_marketplace_cassettes.py --verify` проходит.
- **Последовательность**: исследование (Шаг 2) → красные тесты и кассеты (Шаг 3) → реализация `MediaMarktRule` до зелёного состояния (Шаг 4).

## Architecture

### Схема взаимодействия модулей

```mermaid
flowchart LR
  UI["Wish Form / API"] --> SVC["service.ItemPreviewService"]
  SVC -->|"clean_url / get_rule"| REG["marketplaces.MarketplaceRegistry"]
  REG -->|"builtin rules (always-on)"| MM["MediaMarktRule (NEW)"]
  REG -->|"builtin rules"| OTHER["AmazonEs / AliExpress / Temu / Miravia / ElCorteIngles / PcComponentes"]
  REG -->|"snapshot rules"| SNAP["Ozon / WB / YM / Avito / Megamarket"]
  MM -->|"base helpers + _parse_safe_path_url"| BASE["BaseMarketplaceRule"]
  SVC -->|"requires_product_url: product_identity"| MM
  SVC -->|"SSRF-safe HTTP fetch"| FET["fetcher"]
  SVC -->|"challenge check (403/429/503 + existing signatures)"| SIG["CHALLENGE_SIGNATURES"]
  SVC -->|"extract metadata"| PAR["parser.HtmlMetadataExtractor"]
  PAR -->|"strict_pricing & store_name_overrides_page"| MM
  PAR -->|"JSON-LD -> OG -> Microdata -> HTML"| CASC["parse_decimal_price / explicit_currency"]
```

### Модули и ответственность

| Модуль | Статус | Ответственность |
| ------ | ------ | --------------- |
| [wishenka/items/marketplaces.py](file:///home/src/wishenka/items/marketplaces.py) | **Изменяется** | Новый класс `MediaMarktRule`, константы `_MEDIAMARKT_*`, регистрация в `_BUILTIN_RULES`, экспорт в `__all__`. Переиспользует хелперы `BaseMarketplaceRule` и `_parse_safe_path_url`. |
| [wishenka/items/parser.py](file:///home/src/wishenka/items/parser.py) | **Не изменяется** | Обобщённо читает `strict_pricing` и `store_name_overrides_page`; уже поддерживает испанский формат цен и `EUR`. |
| [wishenka/items/service.py](file:///home/src/wishenka/items/service.py) | **Не изменяется** | Обобщённо читает `requires_product_url` и `product_identity` до и после редиректов; обрабатывает `403/429/503` и `CHALLENGE_SIGNATURES`. |
| `fetcher.py`, `ssrf.py`, `rules_config.py`, `schemas.py`, `models.py` | **Не изменяются** | Действуют существующие SSRF-проверки, таймауты, лимиты размера и кэширование. |
| `tests/test_mediamarkt_support.py`, `tests/cassettes/marketplaces/mediamarkt_{product,antibot}.yaml` | **Новые (Шаг 3)** | Офлайн-тесты и синтетические кассеты (всего кассет в каталоге: 22 → 24). |

### Детальный дизайн `MediaMarktRule`

`MediaMarktRule` наследует `BaseMarketplaceRule`:

- **Атрибуты политики**:
  - `domains = ("mediamarkt.es",)`
  - `store_name = "MediaMarkt"`
  - `store_icon_url = None`
  - `store_name_overrides_page = True`
  - `strict_pricing = True`
  - `requires_product_url = True`
  - `exact_domain_match = True`
  - `allowed_hosts = frozenset({"mediamarkt.es", "www.mediamarkt.es"})`
- **Идентификация и валидация пути (`_identify(url)`)**:
  - Вызывает `_parse_safe_path_url(self, url)` (проверяет длину `<= 4096`, допустимые ASCII-символы, `_parse_allowed_url`, `http`/`https`, отсутствие порта/params, непустые сегменты без `..`/`.`/`\`/`%2e`).
  - Отклоняет завершающий слэш (`trailing_slash` должен быть `False`, так как товарный URL оканчивается на `.html`).
  - Проверяет формат товарного пути:
    - `len(segments) == 3 and segments[0].lower() == "es" and segments[1].lower() == "product"` **или** `len(segments) == 2 and segments[0].lower() == "product"`;
    - последний сегмент `segments[-1]` соответствует `_MEDIAMARKT_PRODUCT_RE = re.compile(r"^(?:[A-Za-z0-9_.~%-]+-)?(?P<id>[0-9]{5,20})\.html\Z")` → `pid = f"mm:{match.group('id')}"`.
  - Возвращает `(pid, normalized_path, query_tuples)` или `None`.
- **Фильтрация параметров вариантов и предложений (`_filter_variants(query)`)**:
  - Использует `self._filter_variant_params(query, variant_keys=_MEDIAMARKT_VARIANT_KEYS, value_validator=_MEDIAMARKT_VARIANT_VAL_RE.fullmatch, dedup_as_removed=True)`, где:
    - `_MEDIAMARKT_VARIANT_KEYS = ("offerid", "offer_id", "offer", "sellerid", "seller_id", "seller", "sku", "sku_id", "model", "variant", "color", "size", "capacity", "id")` (в нижнем регистре; `_filter_variant_params` возвращает сохранённые параметры в порядке объявления `variant_keys`);
    - `_MEDIAMARKT_VARIANT_VAL_RE = re.compile(r"[A-Za-z0-9_.-]{1,64}")`.
- **Очистка URL (`clean_url`)**:
  - Если `_identify(url)` вернул `None`: делегирует `super().clean_url(url)`.
  - Если `_identify(url)` успешен: собирает `urlunsplit(("https", "www.mediamarkt.es", normalized_path, urlencode(kept), ""))` и вызывает `self._log_url_cleaned(removed, url_domain="mediamarkt")`.
- **Идентичность товара (`product_identity`)**:
  - Возвращает `f"{pid}?{urlencode(kept)}"` при наличии сохранённых параметров варианта/предложения/модели, иначе `pid`.

### Принятые решения и риски

1. **Ограничение области доменом `mediamarkt.es` и `www.mediamarkt.es`**: поддомены (`m.mediamarkt.es`) и другие страновые домены (`mediamarkt.de`, `mediamarkt.pt`) исключены через `exact_domain_match=True` и `allowed_hosts`, что соответствует границам задачи.
2. **Allowlist параметров предложения/модели/варианта**: гарантирует удаление трекинга (`utm_*`, `gclid`, `fbclid`, `ref`, `q`, `query`, `sort`, `page`) при сохранении `offerid`, `sellerid`, `sku`, `model`, `variant` и др. *Принятый риск*: нестандартный query-ключ для конкретного варианта или отдельный домен коротких ссылок «Поделиться» (если используется магазином) могут потребовать расширения после проверки живых URL (риск Шага 7).
3. **Синтетические кассеты вместо живых запросов**: из-за Cloudflare/Akamai anti-bot защиты на `mediamarkt.es` и запрета на обход CAPTCHA/anti-bot тесты используют синтетические кассеты. Проверка реальной HTML-разметки, формата JSON-LD/OG и возможных 200-OK challenge-страниц выносится в остаточный риск на Шаге 7.

## Q&A

- **Q: Требуется ли изменение `parser.py` или `service.py`?**
  A: Нет. `BaseMarketplaceRule` уже предоставляет все необходимые хуки, а `parse_decimal_price` корректно разбирает испанский формат цен в евро.
- **Q: В каком порядке сохраняются query-параметры при нормализации?**
  A: `BaseMarketplaceRule._filter_variant_params` выводит сохранённые ключи в каноническом порядке объявления `_MEDIAMARKT_VARIANT_KEYS` (в нижнем регистре), независимо от порядка во входном URL.
- **Q: Почему `require_bound_offer` оставлен `False`?**
  A: Чтобы не отбрасывать валидные цены из OpenGraph/Microdata или JSON-LD, когда `Offer.url` не совпадает буквально с URL с query-параметрами варианта/предложения. Защита от неоднозначных цен обеспечивается `strict_pricing = True`.
