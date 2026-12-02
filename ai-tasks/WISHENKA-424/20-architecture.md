# WISHENKA-424: Поддержка ссылок на товары Apple (`apple.com/es`)

## Research

Применяются стандарты `lsr-python` (типизация, `pytest.mark.timeout`, структурированное логирование) и архитектурный паттерн задач WISHENKA-410–423 (`AmazonEsRule`..`LegoRule`).

В [marketplaces.py](file:///home/src/wishenka/items/marketplaces.py#L108-L250) класс `BaseMarketplaceRule` предоставляет общие хелперы `exact_domain_match`, `allowed_hosts`, `_parse_allowed_url`, `_filter_variant_params` (возвращающий сохранённые ключи в порядке объявления `variant_keys`) и `_log_url_cleaned`, а также модуль содержит общий валидатор пути [`_parse_safe_path_url`](file:///home/src/wishenka/items/marketplaces.py#L646-L674). Модули `parser.py` и `service.py` обобщённо читают политики правила (`store_name_overrides_page`, `strict_pricing`, `requires_product_url`), поэтому поддержка `apple.com/es` реализуется добавлением `AppleRule` в [wishenka/items/marketplaces.py](file:///home/src/wishenka/items/marketplaces.py) **без изменения** `parser.py`, `service.py`, `fetcher.py`, `rules_config.py`, `schemas.py`, `models.py` и правил других магазинов.

### Веб-исследование структуры URL и защиты `apple.com/es`

По результатам открытого веб-поиска (без обхода anti-bot защиты и без прямых запросов к защищённым страницам):

1. **Основные типы товарных URL на `apple.com/es` / `www.apple.com/es`**:
   - **Карточки товаров и аксессуаров (`/es/shop/product/...`)**:
     Используются для аксессуаров, AirPods, чехлов, адаптеров и отдельных позиций с каталожным номером (part number):
     - `https://www.apple.com/es/shop/product/<part_prefix>/<part_suffix>/<slug>` (например, `/es/shop/product/MTJV3ZM/A/airpods-pro-2` — парт-номер вида `MTJV3ZM/A` разбивается на два сегмента пути плюс опциональный `<slug>`);
     - `https://www.apple.com/es/shop/product/<part_prefix>/<part_suffix>` (без `<slug>`);
     - `https://www.apple.com/es/shop/product/<part>/<slug>` или `https://www.apple.com/es/shop/product/<part>` (односегментный парт-номер с опциональным `<slug>`).
   - **Страницы конфигуратора устройств (`/es/shop/buy-<family>/...`)**:
     Используются для iPhone, Mac, iPad, Apple Watch, Apple TV / Home (`buy-iphone`, `buy-mac`, `buy-ipad`, `buy-watch`, `buy-home` и др.):
     - `https://www.apple.com/es/shop/buy-<family>/<model>` (например, `/es/shop/buy-iphone/iphone-16-pro`);
     - `https://www.apple.com/es/shop/buy-<family>/<model>/<config>` (сегмент `<config>` кодирует выбранную диагональ, объём памяти, цвет/отделку, чип и т.п., например `/es/shop/buy-iphone/iphone-16-pro/pantalla-de-6,3-pulgadas-256gb-titanio-desierto`).
     - При этом корневые страницы семейств без модели (`/es/shop/buy-iphone`, `/es/shop/buy-mac`, `/es/shop/buy-ipad`, `/es/shop/buy-watch`) являются **разводящими страницами категорий**, а не конкретным товаром.
   - **Короткие ссылки и внешние редиректы (`apple.co` и маркетинговые ссылки)**:
     Официальный сокращатель ссылок Apple — **`apple.co`** (широко используется в маркетинговых инструментах Apple и публикациях; также встречаются партнёрские/почтовые ссылки с переадресациями).
     - Внешние короткие ссылки (`apple.co/...`) обрабатываются штатно в `service.py` + `fetcher.py`: до редиректа `MarketplaceRegistry.get_rule` возвращает `None`, `fetcher` проходит безопасный HTTP-редирект до `www.apple.com/es/shop/...`, после чего `service.py` определяет `store_name="Apple"` по конечному URL и извлекает метаданные.
     - *Принятый риск*: живые редиректы `apple.co` и маркетинговых ссылок (включая возможную GeoIP-маршрутизацию на не-`/es/` витрину или промежуточные трекинговые домены) не проверялись на живом трафике и фиксируются как риск для синтетических офлайн-кассет и последующей проверки на Шаге 7.
   - **Нетоварные и внеобластные страницы**:
     Корень `/`, `/es`, `/es/shop`, `/es/iphone`, `/es/mac`, разводящие категории (`/es/shop/buy-iphone`, `/es/shop/buy-mac`, `/es/shop/accessories/all-accessories`, `/es/shop/gifts`), корзина и профиль (`/es/shop/bag`, `/es/shop/checkout`, `/es/shop/account/home`, `/es/shop/saved-items`), другие региональные витрины (`/shop/product/...`, `/us/shop/product/...`, `/uk/shop/buy-iphone/iphone-16-pro`), а также поддомены (`store.apple.com`, `apps.apple.com`, `support.apple.com`, `developer.apple.com`, `www.www.apple.com`, `apple.com.evil.example`).

2. **Параметры конфигурации/вариантов и параметры отслеживания**:
   - Конфигурация устройства может передаваться как в сегменте пути `<config>` (`/es/shop/buy-<family>/<model>/<config>`), так и в query-параметрах конфигуратора (`product`, `step`, `option`, `part`, `sku`, `variant`, `model`, `color`, `colour`, `finish`, `storage`, `capacity`, `memory`, `size`, `connectivity`, `case`, `band`). Для их сохранения при нормализации используется allowlist `_APPLE_VARIANT_KEYS`.
   - Маркетинговые, партнёрские и навигационные параметры (`utm_*`, `gclid`, `fbclid`, `cid`, `aosid`, `afid`, `ref`, `src`, `from`, `q`, `sort`, `page` и др.) и фрагменты (`#...`) удаляются при нормализации.
   - *Принятый риск*: точный набор query-параметров конфигуратора и форматы slug на живой витрине `apple.com/es` не проверялись (возможные дополнительные ключи или динамическая клиентская загрузка конфигурации фиксируются как принятый риск для Шага 7).

3. **Защита от ботов и разметка**:
   - `apple.com` может применять WAF / anti-bot защиту и динамическую клиентскую загрузку конфигуратора; обход anti-bot/CAPTCHA и браузерный рендеринг **не применяются**. При срабатывании защиты (`403`/`429`/`503` или challenge-сигнатуры) сервис штатно деградирует к ручному заполнению с сохранением `store_name="Apple"` и нормализованной ссылки.
   - Живая HTTP-разметка `apple.com/es` (JSON-LD `Product` / `Offer`, OpenGraph, порядок полей, возможные 200-OK challenge-страницы) не проверялась из-за ограничений среды и политики запрета обхода anti-bot; для офлайн-тестирования используются синтетические YAML-кассеты, а проверка реальных ответов магазина фиксируется как принятый риск для Шага 7.

### Базовые измерения на текущем коде (до изменений)

- В [wishenka/items/marketplaces.py](file:///home/src/wishenka/items/marketplaces.py#L1334-L1347) `_BUILTIN_RULES` содержит 12 правил (`AmazonEsRule`..`LegoRule`); `AppleRule` отсутствует (`MarketplaceRegistry.get_rule("https://www.apple.com/es/shop/product/MTJV3ZM/A/airpods-pro-2")` возвращает `None`).
- Каталог `tests/cassettes/marketplaces/` содержит 34 кассеты.
- Испанский формат цен (`279,00 €`, `1.219,00 €`, `1 219,00 €`, `€ 279,00`, `279,00 EUR`, `EUR 279,00`) уже поддерживается в `parse_decimal_price` и `normalize_currency` в `wishenka/items/parser.py`.

## Implementation Plan

1. **Шаг 3 (сначала — красные тесты и синтетические кассеты)**:
   - Создать синтетические кассеты `tests/cassettes/marketplaces/apple_product.yaml` (200 OK, OG + JSON-LD `Product` с названием конфигурации, испанской ценой в `EUR`, без сигнатур из `CHALLENGE_SIGNATURES`) и `tests/cassettes/marketplaces/apple_antibot.yaml` (403 Forbidden).
   - Создать `tests/test_apple_support.py` с пер-хостовым офлайн-стабом DNS (`_offline_dns`), сбросом реестра (`_reset_registry`) и `pytestmark = pytest.mark.timeout(15)`.
2. **Шаг 4 (реализация до зелёных тестов)**:
   - Добавить `AppleRule` в [wishenka/items/marketplaces.py](file:///home/src/wishenka/items/marketplaces.py), зарегистрировать в `_BUILTIN_RULES` (после `LegoRule`) и экспортировать в `__all__`.
   - Не изменять `parser.py`, `service.py`, `fetcher.py`, `rules_config.py`, `schemas.py`, `models.py` и правила других магазинов.
3. **Шаги 5–8**:
   - Очистка кода и статический анализ (`make check`), проверка наблюдаемости (`marketplace_url_cleaned`, `marketplace_rule_matched`, `strict_price_dropped`), фиксация остаточных рисков в `60-tech-debt.md` (проверка живой разметки `apple.com/es`, параметров конфигуратора и редиректов `apple.co` без обхода anti-bot), обновление `doc/dev/items.md`.

**Mandatory — Failing Repro (next Step 3):**
- **Где**: `tests/test_apple_support.py` + синтетические кассеты `tests/cassettes/marketplaces/apple_product.yaml` и `tests/cassettes/marketplaces/apple_antibot.yaml`.
- **Как форсируется падение без внешних зависимостей**: пер-хостовый DNS-стаб (`wishenka.items.fetcher.resolve_and_validate_host` возвращает `["8.8.8.8"]` только для разрешённых тестовых хостов, литеральные IP идут в реальный `resolve_and_validate_host` для проверки SSRF) + `offline_replay_route` / `cassette_replay_routes`.
- **Что проверяет красный тест (до реализации `AppleRule`)**:
  1. **Хосты и область**: `MarketplaceRegistry.get_rule` для `apple.com` и `www.apple.com` не `None`, `store_name == "Apple"` (`derive_store_name` и `parser.derive_store_name`); out-of-scope guard для `store.apple.com`, `apps.apple.com`, `support.apple.com`, `www.www.apple.com`, `apple.com.evil.example` (зелёный до и после).
  2. **Распознавание товарных ссылок и `clean_url`**:
     - ссылки `/es/shop/product/<part_prefix>/<part_suffix>/<slug>` (например, `/es/shop/product/MTJV3ZM/A/airpods-pro-2`), `/es/shop/product/<part_prefix>/<part_suffix>`, `/es/shop/product/<part>/<slug>`, `/es/shop/product/<part>` и со слешем/верхним регистром `/ES/SHOP/PRODUCT/...`;
     - ссылки конфигуратора `/es/shop/buy-iphone/iphone-16-pro`, `/es/shop/buy-iphone/iphone-16-pro/pantalla-de-6,3-pulgadas-256gb-titanio-desierto`, `/es/shop/buy-mac/macbook-air/...`;
     - нормализация к `https://www.apple.com/es/shop/...` с сохранением идентификатора товара и конфигурации (в пути и allowlist-параметрах `_APPLE_VARIANT_KEYS` в каноническом порядке);
     - удаление трекинга (`utm_*`, `gclid`, `fbclid`, `cid`, `aosid`, `afid`, `ref`, `src`, `from`, `q`, `sort`, `page`) и фрагментов; идемпотентность; логирование `marketplace_url_cleaned` с `url_domain="apple"`.
  3. **Нетоварные и небезопасные ссылки**: `/`, `/es`, `/es/shop`, `/es/shop/buy-iphone`, `/es/shop/buy-mac`, `/es/shop/product`, `/es/shop/bag`, `/es/shop/checkout`, `/es/shop/accessories/all-accessories`, `/us/shop/product/MTJV3ZM/A`, `/shop/product/MTJV3ZM/A`, лишние сегменты, `..`, `%00`, кривой порт, userinfo -> `product_identity is None`, `service` деградирует с `fallback_reason="not_a_product_link"` без обращения к сети.
  4. **Строгое извлечение цен и испанский формат (`strict_pricing=True`)**: `279,00 €`, `1.219,00 €`, `1 219,00 €`, `€ 279,00`, `279,00 EUR`, `EUR 279,00` -> корректный `float`/`int` + `EUR`; цена без валюты, `"$279.00"`, `AggregateOffer` с разными ценами, список разных `Offer` -> `price is None` и `currency is None`; `og:site_name` не перезаписывает `"Apple"`.
  5. **Редиректы, SSRF и anti-bot**: редирект с короткой внешней ссылки (`apple.co/...`) или того же товара (с/без трекинга) на `www.apple.com/es/shop/...` успешен; редирект на главную, категорию (`/es/shop/buy-iphone`), другой товар/конфигурацию, другую локаль (`/us/shop/...`) или поддомен (`store.apple.com`) -> `redirected_off_product`; редирект на `http://127.0.0.1/` -> `ssrf_blocked`; кассета `apple_antibot` (403) и 200 OK с общей сигнатурой -> `anti_bot_challenge` с `store_name="Apple"`; кассета `apple_product` -> `is_fallback=False`, `currency="EUR"`, `store_name="Apple"`.
  6. **Совместимость**: все существующие маркетплейсы и `_BUILTIN_RULES` работают без регрессий; `test_marketplace_cassettes.py --verify` проходит.
- **Последовательность**: исследование (Шаг 2) → красные тесты и кассеты (Шаг 3) → реализация `AppleRule` до зелёного состояния (Шаг 4).

## Architecture

### Схема взаимодействия модулей

```mermaid
flowchart LR
  UI["Wish Form / API"] --> SVC["service.ItemPreviewService"]
  SVC -->|"clean_url / get_rule"| REG["marketplaces.MarketplaceRegistry"]
  REG -->|"builtin rules (always-on)"| APPLE["AppleRule (NEW)"]
  REG -->|"builtin rules"| OTHER["AmazonEs / AliExpress / Temu / Miravia / ElCorteIngles / PcComponentes / MediaMarkt / Decathlon / IKEA / Zara / Zalando / LEGO"]
  REG -->|"snapshot rules"| SNAP["Ozon / WB / YM / Avito / Megamarket"]
  APPLE -->|"base helpers + _parse_safe_path_url"| BASE["BaseMarketplaceRule"]
  SVC -->|"requires_product_url: product_identity"| APPLE
  SVC -->|"SSRF-safe HTTP fetch (incl. apple.co redirects)"| FET["fetcher"]
  SVC -->|"challenge check (403/429/503 + existing signatures)"| SIG["CHALLENGE_SIGNATURES"]
  SVC -->|"extract metadata"| PAR["parser.HtmlMetadataExtractor"]
  PAR -->|"strict_pricing & store_name_overrides_page"| APPLE
  PAR -->|"JSON-LD -> OG -> Microdata -> HTML"| CASC["parse_decimal_price / explicit_currency"]
```

### Модули и ответственность

| Модуль | Статус | Ответственность |
| ------ | ------ | --------------- |
| [wishenka/items/marketplaces.py](file:///home/src/wishenka/items/marketplaces.py) | **Изменяется** | Новый класс `AppleRule`, константы `_APPLE_*`, регистрация в `_BUILTIN_RULES`, экспорт в `__all__`. Переиспользует хелперы `BaseMarketplaceRule` и `_parse_safe_path_url`. |
| `wishenka/items/parser.py` | **Не изменяется** | Обобщённо читает `strict_pricing` и `store_name_overrides_page`; уже поддерживает испанский формат цен и `EUR`. |
| `wishenka/items/service.py` | **Не изменяется** | Обобщённо читает `requires_product_url` и `product_identity` до и после редиректов; обрабатывает `403/429/503` и `CHALLENGE_SIGNATURES`; пропускает безопасные внешние редиректы (включая короткие ссылки `apple.co`). |
| `fetcher.py`, `ssrf.py`, `rules_config.py`, `schemas.py`, `models.py` | **Не изменяются** | Действуют существующие SSRF-проверки, таймауты, лимиты размера и кэширование. |
| `tests/test_apple_support.py`, `tests/cassettes/marketplaces/apple_{product,antibot}.yaml` | **Новые (Шаг 3)** | Офлайн-тесты и синтетические кассеты (всего кассет в каталоге: 34 → 36). |

### Детальный дизайн `AppleRule`

`AppleRule` наследует `BaseMarketplaceRule`:

- **Атрибуты политики**:
  - `domains = ("apple.com",)`
  - `store_name = "Apple"`
  - `store_icon_url = None`
  - `store_name_overrides_page = True`
  - `strict_pricing = True`
  - `requires_product_url = True`
  - `exact_domain_match = True`
  - `allowed_hosts = _APPLE_HOSTS = frozenset({"apple.com", "www.apple.com"})`
- **Идентификация и валидация пути (`_identify(url)`)**:
  - Вызывает `_parse_safe_path_url(self, url)` (проверяет длину `<= 4096`, допустимые ASCII-символы, `_parse_allowed_url`, `http`/`https`, отсутствие порта/params/userinfo, непустые сегменты без `..`/`.`/`\`/`%2e`).
  - Требует обязательный префикс испанской витрины магазина: `len(segments) >= 4 and segments[0].lower() == "es" and segments[1].lower() == "shop"`.
  - Поддерживает два формата товарных путей (канонизируя префикс к `/es/shop/...`):
    1. **Карточка товара/аксессуара (`segments[2].lower() == "product"`)**:
       - `len(segments) == 4`: `<part>` соответствует `_APPLE_PART_RE = re.compile(r"(?=[A-Za-z0-9]*[0-9])[A-Za-z0-9_-]{4,16}")` → `pid = f"apple:product:{part.lower()}"`, путь `/es/shop/product/{part}`.
       - `len(segments) == 5`: `<part>` соответствует `_APPLE_PART_RE`; если `segments[4]` соответствует `_APPLE_PART_REV_RE = re.compile(r"[A-Za-z0-9]{1,3}")` (например, `A` в `MTJV3ZM/A`), то `pid = f"apple:product:{part.lower()}/{rev.lower()}"`, иначе `segments[4]` трактуется как `<slug>` (`_APPLE_SLUG_RE = re.compile(r"[A-Za-z0-9._~%,-]{1,160}")`) и `pid = f"apple:product:{part.lower()}"`; путь `/es/shop/product/{part}/{segments[4]}`.
       - `len(segments) == 6`: `<part>` соответствует `_APPLE_PART_RE`, `segments[4]` — `_APPLE_PART_REV_RE`, `segments[5]` — `_APPLE_SLUG_RE` → `pid = f"apple:product:{part.lower()}/{rev.lower()}"`, путь `/es/shop/product/{part}/{rev}/{slug}`.
    2. **Конфигуратор устройства (`_APPLE_BUY_FAMILY_RE.fullmatch(segments[2].lower())`, где `_APPLE_BUY_FAMILY_RE = re.compile(r"buy-[a-z0-9-]{2,32}")`)**:
       - `len(segments) == 4`: `<model>` соответствует `_APPLE_SLUG_RE` → `pid = f"apple:{family}:{model.lower()}"`, путь `/es/shop/{family}/{model}`.
       - `len(segments) == 5`: `<model>` и `<config>` соответствуют `_APPLE_SLUG_RE` → `pid = f"apple:{family}:{model.lower()}/{config.lower()}"`, путь `/es/shop/{family}/{model}/{config}`.
  - Остальные пути (включая `/es/shop/buy-iphone` без модели, `/es/shop/product` без артикула, `/es/shop/bag`, другие локали) возвращают `None`.
  - Возвращает `(pid, normalized_path, parse_qsl(query_str, keep_blank_values=True))` или `None`.
- **Фильтрация параметров вариантов (`_filter_variants(query)`)**:
  - Использует `self._filter_variant_params(query, variant_keys=_APPLE_VARIANT_KEYS, value_validator=_APPLE_VARIANT_VAL_RE.fullmatch, dedup_as_removed=True)`, где:
    - `_APPLE_VARIANT_KEYS = ("product", "step", "option", "part", "sku", "variant", "model", "color", "colour", "finish", "storage", "capacity", "memory", "size", "connectivity", "case", "band")` (в нижнем регистре; `_filter_variant_params` возвращает сохранённые параметры в порядке объявления `_APPLE_VARIANT_KEYS`);
    - `_APPLE_VARIANT_VAL_RE = re.compile(r"[A-Za-z0-9_.,/+ -]{1,96}")`.
- **Очистка URL (`clean_url`)**:
  - Если `_identify(url)` вернул `None`: делегирует `super().clean_url(url)`.
  - Если `_identify(url)` успешен: собирает `urlunsplit(("https", "www.apple.com", normalized_path, urlencode(kept), ""))` и вызывает `self._log_url_cleaned(removed, url_domain="apple")`.
- **Идентичность товара (`product_identity`)**:
  - Возвращает `f"{pid}?{urlencode(kept)}"` при наличии сохранённых параметров варианта, иначе `pid`.

### Принятые решения и риски

1. **Ограничение области доменом `apple.com` / `www.apple.com` и префиксом `/es/shop/`**: поддомены (`store.apple.com`, `apps.apple.com`, `support.apple.com`) исключены через `exact_domain_match=True` и `allowed_hosts`, а другие региональные витрины (`/us/shop/...`, `/shop/...` без `/es/`) отклоняются проверкой `segments[0].lower() == "es"`, что соответствует границам задачи.
2. **Учёт конфигурации устройства, памяти и цвета**: изменения конфигурации отражаются как в сегменте пути `<config>` (`/es/shop/buy-<family>/<model>/<config>`), так и в allowlist-параметрах `_APPLE_VARIANT_KEYS` (`product`, `step`, `color`, `storage` и др.), поэтому `product_identity` различает модификации одного устройства, а `clean_url` сохраняет их при удалении трекинга. *Принятый риск*: точный перечень query-ключей конфигуратора на живом сайте фиксируется к проверке на Шаге 7.
3. **Короткие ссылки (`apple.co`) и внешние редиректы**: обрабатываются штатно как внешние редиректы в `service.py` + `fetcher.py` без добавления отдельного домена коротких ссылок в `AppleRule`. *Принятый риск*: реальные редиректы `apple.co` (включая возможные промежуточные трекеры или GeoIP-перенаправление на другую локаль) не проверялись на живом трафике (риск Шага 7).
4. **Синтетические кассеты вместо живых запросов**: из-за возможной WAF/anti-bot защиты, динамической загрузки конфигуратора и запрета на обход CAPTCHA/anti-bot тесты используют синтетические кассеты. Проверка реальной HTML-разметки, формата JSON-LD/OG и возможных 200-OK challenge-страниц выносится в остаточный риск на Шаге 7.

## Q&A

- **Q: Требуется ли изменение `parser.py` или `service.py`?**
  A: Нет. `BaseMarketplaceRule` уже предоставляет все необходимые хуки, `service.py` штатно обрабатывает внешние редиректы (`apple.co` → `www.apple.com/es/shop/...`), а `parse_decimal_price` корректно разбирает испанский формат цен в евро.
- **Q: Как отличаем товарный URL `apple.com/es` от разводящих страниц и других локалей?**
  A: Товарные URL обязаны начинаться с `/es/shop/` и соответствовать либо карточке товара `/es/shop/product/<part>[/<rev>][/<slug>]` (с парт-номером, содержащим цифру), либо странице конкретной модели/конфигурации `/es/shop/buy-<family>/<model>[/<config>]`. Корневые страницы семейств (`/es/shop/buy-iphone`), категории (`/es/shop/accessories/all-accessories`), корзина (`/es/shop/bag`) и другие локали (`/us/shop/...`) отклоняются.
- **Q: Как сохраняются испанская локализация и выбранная конфигурация (память, цвет) при нормализации?**
  A: `clean_url` канонизирует URL к `https://www.apple.com/es/shop/...`, сохраняя префикс `/es/shop/`, сегмент `<config>` (если задан) и разрешённые параметры конфигурации из `_APPLE_VARIANT_KEYS`, а `product_identity` включает модель/парт-номер, `<config>` и сохранённые query-параметры варианта.
