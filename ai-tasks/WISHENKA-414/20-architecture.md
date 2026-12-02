# WISHENKA-414: Поддержка El Corte Inglés при автозаполнении карточки желания

## Research

Применяются стандарты `lsr-python` (типизация, `pytest.mark.timeout`, структурированное логирование) и архитектурный паттерн задач WISHENKA-410 (`AmazonEsRule`), WISHENKA-411 (`AliExpressRule`) и WISHENKA-412 (`TemuRule`). После рефакторинга WISHENKA-465 класс `BaseMarketplaceRule` в [marketplaces.py](file:///home/src/wishenka/items/marketplaces.py#L108-L250) предоставляет готовые хелперы `exact_domain_match`, `allowed_hosts`, `_parse_allowed_url`, `_filter_variant_params` и `_log_url_cleaned`, а [parser.py](file:///home/src/wishenka/items/parser.py) и [service.py](file:///home/src/wishenka/items/service.py) обобщённо читают флаги правила (`store_name_overrides_page`, `strict_pricing`, `requires_product_url`). Это позволяет реализовать поддержку El Corte Inglés добавлением `ElCorteInglesRule` в `wishenka/items/marketplaces.py` **без изменения** `parser.py`, `service.py`, `fetcher.py`, `schemas.py`, `models.py` и других правил.

### Веб-исследование структуры URL и защиты `elcorteingles.es`

По результатам открытого веб-поиска (без обхода anti-bot защиты и без прямых запросов к защищённым страницам):

1. **Основные типы товарных URL на `elcorteingles.es` / `www.elcorteingles.es`**:
   - **Стандартный розничный каталог (универмаг: электроника, мода, дом, книги, спорт и др.)**:
     `https://www.elcorteingles.es/<category-path>/A<digits>[-<slug>][/]`
     Пример: `https://www.elcorteingles.es/electronica/A54773733-auriculares/` или `/libros/A200910175-el-...`
   - **Товары сторонних продавцов маркетплейса (`MP_`)**:
     `https://www.elcorteingles.es/<category-path>/MP_<vendor_product_id>[-<slug>][/]`
     Пример: `https://www.elcorteingles.es/moda-mujer/MP_0470146_8004399334601-vestido/`
   - **Супермаркет (`/supermercado/`)**:
     `https://www.elcorteingles.es/supermercado/[p/|...]<digits>[-<slug>][/]`
     Пример: `https://www.elcorteingles.es/supermercado/p/01101234567890-leche/`
2. **Варианты и продавцы**:
   - Продавец маркетплейса кодируется префиксом `MP_<vendor>_<id>` в самом пути.
   - Варианты (цвет, размер, SKU, предложение) могут передаваться как в пути/слаге, так и query-параметрами (`color`, `talla`, `size`, `sku`, `sku_id`, `variant`, `seller`, `offer`), тогда как трекинг и навигационный шум (`utm_*`, `gclid`, `fbclid`, `stype`, `parentCategoryId`, `qt`, `ref`, `src`, `from`) должны удаляться.
3. **Защита от ботов (anti-bot)**:
   - `elcorteingles.es` использует промышленные WAF/CDN-решения (Cloudflare / Akamai Bot Manager), которые возвращают `403 Forbidden`, JS-challenge или CAPTCHA при автоматических HTTP-запросах.
   - По требованиям задачи обход anti-bot/CAPTCHA и браузерный рендеринг **не применяются**; при получении защитной страницы сервис штатно деградирует к ручному заполнению (`anti_bot_challenge` / `http_error` / `redirected_off_product`), сохраняя `store_name="El Corte Inglés"` и очищенную ссылку.
   - Для офлайн-тестирования используются синтетические YAML-кассеты `tests/cassettes/marketplaces/elcorteingles_product.yaml` и `elcorteingles_antibot.yaml`. Проверка реальных HTTP-ответов магазина фиксируется как остаточный риск на Шаге 7.

### Базовые измерения на текущем коде (до изменений)

Проверено локальным прогоном `.venv/bin/python` (без сети):

| Проверка | Текущее поведение (до) | Источник |
| -------- | ------------------------ | -------- |
| `MarketplaceRegistry.get_rule(url)` для `elcorteingles.es` и `www.elcorteingles.es` | `None` | `marketplaces.py` |
| `MarketplaceRegistry.derive_store_name(url)` | `None` | `marketplaces.py` |
| `parser.derive_store_name(url)` | `"elcorteingles.es"` | `parser.py` |
| `clean_url("https://www.elcorteingles.es/electronica/A54773733-auriculares-sony/?utm_source=x&gclid=y")` | Удаляет только `utm_source` и `gclid`; хост, хвост и произвольные параметры (`stype`, `qt`, `parentCategoryId`) остаются | `marketplaces.py` |
| Испанские цены (`12,34 €`, `1.234,56 €`, `1 234,56 €`, `€ 9,99`, `12,34 EUR`, `EUR 12,34`) | `parse_decimal_price` + `normalize_currency` уже разбирают корректно в `EUR` | `parser.py` |
| Цена без валюты (`product:price:amount=12.34`) | `12.34`, `currency="RUB"` (`DEFAULT_CURRENCY`) — нарушает DoD п. 2; исправляется через `strict_pricing = True` | `parser.py` |
| `AggregateOffer` с разными `lowPrice`/`highPrice` или список разных `Offer` | Возвращает первую/минимальную цену (`10 EUR`) — нарушает DoD п. 2; исправляется через `strict_pricing = True` | `parser.py` |
| `og:site_name="Other"` на странице | `store_name="Other"` — исправляется через `store_name_overrides_page = True` | `parser.py` |
| `CHALLENGE_SIGNATURES` | 30 записей; новые сигнатуры не добавляются без живых образцов | `service.py` |

## Implementation Plan

1. **Шаг 3 (сначала — красные тесты и синтетические кассеты)**:
   - Создать синтетические кассеты `tests/cassettes/marketplaces/elcorteingles_product.yaml` и `tests/cassettes/marketplaces/elcorteingles_antibot.yaml`.
   - Создать `tests/test_elcorteingles_support.py` с офлайн-стабом DNS (`_offline_dns`), сбросом реестра (`_reset_registry`) и `pytestmark = pytest.mark.timeout(15)`.
2. **Шаг 4 (реализация до зелёных тестов)**:
   - Добавить `ElCorteInglesRule` в [wishenka/items/marketplaces.py](file:///home/src/wishenka/items/marketplaces.py), зарегистрировать в `_BUILTIN_RULES` (последним, после `MiraviaRule`) и экспортировать в `__all__`.
   - Не изменять `parser.py`, `service.py`, `fetcher.py`, `rules_config.py`, `schemas.py`, `models.py` и правила других магазинов.
3. **Шаги 5–8**:
   - Очистка кода и статический анализ (`make check`), проверка наблюдаемости (`marketplace_url_cleaned`, `marketplace_rule_matched`, `strict_price_dropped`), фиксация остаточных рисков в `60-tech-debt.md` (включая проверку реальных ответов `elcorteingles.es` без обхода anti-bot), обновление `doc/dev/items.md`.

**Mandatory — Failing Repro (next Step 3):**
- **Где**: `tests/test_elcorteingles_support.py` + синтетические кассеты `tests/cassettes/marketplaces/elcorteingles_product.yaml` (200 OK, OG + JSON-LD `Product` с ценой в `EUR`, без сигнатур из `CHALLENGE_SIGNATURES`) и `tests/cassettes/marketplaces/elcorteingles_antibot.yaml` (403 Forbidden).
- **Как форсируется падение без внешних зависимостей**: пер-хостовый DNS-стаб (`wishenka.items.fetcher.resolve_and_validate_host` возвращает `["8.8.8.8"]` только для разрешённых тестовых хостов, литеральные IP идут в реальный `resolve_and_validate_host` для проверки SSRF) + `offline_replay_route` / `cassette_replay_routes`.
- **Что проверяет красный тест (до реализации `ElCorteInglesRule`)**:
  1. Хосты и область: `MarketplaceRegistry.get_rule` для `elcorteingles.es` и `www.elcorteingles.es` не `None`, `store_name == "El Corte Inglés"` (`derive_store_name` и `parser.derive_store_name`); out-of-scope guard для `m.elcorteingles.es`, `viajes.elcorteingles.es`, `www.www.elcorteingles.es`, `elcorteingles.pt`, `elcorteingles.es.evil.example` (зелёный до и после).
  2. Распознавание товарных ссылок и `clean_url`: розница (`/electronica/A54773733-auriculares/`), маркетплейс (`/moda-mujer/MP_0470146_8004399334601-vestido/`), супермаркет (`/supermercado/p/01101234567890-leche/`), сохранение параметров варианта/продавца (`color`, `talla`, `size`, `sku`, `sku_id`, `variant`, `seller`, `offer`), удаление трекинга (`utm_*`, `gclid`, `fbclid`, `stype`, `qt`, `parentCategoryId`, `ref`), нормализация к `https://www.elcorteingles.es/...`, идемпотентность, логирование `marketplace_url_cleaned` с `url_domain="elcorteingles"`.
  3. Нетоварные и небезопасные ссылки: `/`, `/electronica/`, `/buscar/?q=tv`, `..`, `%00`, кривой порт, userinfo -> `product_identity is None`, `service` деградирует с `fallback_reason="not_a_product_link"` без обращения к сети.
  4. Строгое извлечение цен и испанский формат (`strict_pricing=True`): `12,34 €`, `1.234,56 €`, `1 234,56 €`, `€ 9,99`, `12,34 EUR`, `EUR 12,34` -> корректный `float`/`int` + `EUR`; цена без валюты, `"$12.34"`, `AggregateOffer` с разными ценами, список разных `Offer` -> `price is None` и `currency is None`; `og:site_name` не перезаписывает `"El Corte Inglés"`.
  5. Редиректы, SSRF и anti-bot: редирект на тот же товар (с/без трекинга) успешен; редирект на главную, другой товар, другой вариант или `m.elcorteingles.es` -> `redirected_off_product`; редирект на `http://127.0.0.1/` -> `ssrf_blocked`; кассета `elcorteingles_antibot` (403) и 200 OK с общей сигнатурой -> `anti_bot_challenge` с `store_name="El Corte Inglés"`; кассета `elcorteingles_product` -> `is_fallback=False`, `currency="EUR"`, `store_name="El Corte Inglés"`.
  6. Совместимость: все существующие маркетплейсы (`ozon`, `wildberries`, `yandex_market`, `avito`, `megamarket`, `amazon_es`, `aliexpress`, `temu`, `miravia`) и `_BUILTIN_RULES` работают без регрессий; `test_marketplace_cassettes.py --verify` проходит.
- **Последовательность**: исследование (Шаг 2) → красные тесты и кассеты (Шаг 3) → реализация `ElCorteInglesRule` до зелёного состояния (Шаг 4).

## Architecture

### Схема взаимодействия модулей

```mermaid
flowchart LR
  UI["Wish Form / API"] --> SVC["service.ItemPreviewService"]
  SVC -->|"clean_url / get_rule"| REG["marketplaces.MarketplaceRegistry"]
  REG -->|"builtin rules (always-on)"| ECI["ElCorteInglesRule (NEW)"]
  REG -->|"builtin rules"| OTHER["AmazonEs / AliExpress / Temu / Miravia"]
  REG -->|"snapshot rules"| SNAP["Ozon / WB / YM / Avito / Megamarket"]
  ECI -->|"base helpers"| BASE["BaseMarketplaceRule"]
  SVC -->|"requires_product_url: product_identity"| ECI
  SVC -->|"SSRF-safe HTTP fetch"| FET["fetcher"]
  SVC -->|"challenge check (403/429/503 + existing signatures)"| SIG["CHALLENGE_SIGNATURES"]
  SVC -->|"extract metadata"| PAR["parser.HtmlMetadataExtractor"]
  PAR -->|"strict_pricing & store_name_overrides_page"| ECI
  PAR -->|"JSON-LD -> OG -> Microdata -> HTML"| CASC["parse_decimal_price / explicit_currency"]
```

### Модули и ответственность

| Модуль | Статус | Ответственность |
| ------ | ------ | --------------- |
| [wishenka/items/marketplaces.py](file:///home/src/wishenka/items/marketplaces.py) | **Изменяется** | Новый класс `ElCorteInglesRule`, константы `_ELCORTEINGLES_*`, регистрация в `_BUILTIN_RULES`, экспорт в `__all__`. Использует существующие хелперы `BaseMarketplaceRule`. |
| [wishenka/items/parser.py](file:///home/src/wishenka/items/parser.py) | **Не изменяется** | Обобщённо читает `strict_pricing` и `store_name_overrides_page`; уже поддерживает испанский формат цен и `EUR`. |
| [wishenka/items/service.py](file:///home/src/wishenka/items/service.py) | **Не изменяется** | Обобщённо читает `requires_product_url` и `product_identity` до и после редиректов; обрабатывает `403/429/503` и `CHALLENGE_SIGNATURES`. |
| `fetcher.py`, `ssrf.py`, `rules_config.py`, `schemas.py`, `models.py` | **Не изменяются** | Действуют существующие SSRF-проверки, таймауты, лимиты размера и кэширование. |
| `tests/test_elcorteingles_support.py`, `tests/cassettes/marketplaces/elcorteingles_{product,antibot}.yaml` | **Новые (Шаг 3)** | Офлайн-тесты и синтетические кассеты (всего кассет в каталоге: 18 → 20). |

### Детальный дизайн `ElCorteInglesRule`

`ElCorteInglesRule` наследует `BaseMarketplaceRule`:

- **Атрибуты политики**:
  - `domains = ("elcorteingles.es",)`
  - `store_name = "El Corte Inglés"`
  - `store_name_overrides_page = True`
  - `strict_pricing = True`
  - `requires_product_url = True`
  - `exact_domain_match = True`
  - `allowed_hosts = frozenset({"elcorteingles.es", "www.elcorteingles.es"})`
  - (`require_bound_offer` остаётся `False`, чтобы поддерживались страницы с OpenGraph/Microdata и товарные URL с query-параметрами варианта/продавца).
- **Идентификация и валидация пути (`_identify(url)`)**:
  - Проверяет длину URL (`<= 4096`), отсутствие пробелов/управляющих символов/не-ASCII, вызывает `self._parse_allowed_url(url, parse_fn=urlparse)` и проверяет `parts.scheme in {"http", "https"}` и `parts.port is None` (нестандартные порты отклоняются).
  - Валидирует сегменты пути: непустой путь, нет `..`, `.` (включая percent-encoded `%2e`), `;params`, `\\`, `%00`-`%1f`, `%7f`, некорректных `%XX`.
  - Матчит последний (или предпоследний при trailing `/`) сегмент пути против трёх товарных шаблонов:
    1. Стандартная розница: `^A(?P<id>[0-9]{6,20})(?:-[A-Za-z0-9_.~%-]+)?\Z` → `pid = f"A{id}"`
    2. Маркетплейс-продавец: `^MP_(?P<id>[A-Za-z0-9_]{4,40})(?:-[A-Za-z0-9_.~%-]+)?\Z` → `pid = f"MP_{id}"`
    3. Супермаркет (`/supermercado/...`): `^(?P<id>[0-9]{8,20})(?:-[A-Za-z0-9_.~%-]+)?\Z` (только если путь начинается с `/supermercado/`) → `pid = f"SM:{id}"`
  - Возвращает `(pid, normalized_path, query_tuples)` или `None`.
- **Очистка URL (`clean_url`)**:
  - Если `_identify(url)` вернул `None`: делегирует `super().clean_url(url)` (общая очистка трекинга, нетоварный URL не превращается в товарный).
  - Если `_identify(url)` успешен:
    - Фильтрует `query_tuples` через `self._filter_variant_params(query, variant_keys=_ELCORTEINGLES_VARIANT_KEYS, value_validator=_ELCORTEINGLES_VARIANT_VAL_RE.fullmatch, dedup_as_removed=True)`, где `_ELCORTEINGLES_VARIANT_KEYS = ("color", "talla", "size", "sku", "sku_id", "variant", "seller", "offer")` и `_ELCORTEINGLES_VARIANT_VAL_RE = re.compile(r"[A-Za-z0-9_.-]{1,64}")`.
    - Собирает канонический URL: `urlunsplit(("https", "www.elcorteingles.es", normalized_path, urlencode(kept), ""))`.
    - Логирует удалённые ключи через `self._log_url_cleaned(removed, url_domain="elcorteingles")`.
- **Идентичность товара (`product_identity`)**:
  - Возвращает `f"{pid}?{urlencode(kept)}"` если есть сохранённые параметры варианта/продавца, иначе `pid`. Таким образом, удаление трекинга не меняет идентичность, а смена товара, варианта или продавца даёт другую идентичность (и корректно ловится при редиректах).

### Принятые решения и риски

1. **Allowlist параметров варианта/продавца** (`color`, `talla`, `size`, `sku`, `sku_id`, `variant`, `seller`, `offer`): гарантирует удаление рекламного и сессионного шума (`utm_*`, `gclid`, `stype`, `qt`, `parentCategoryId` и др.) и сохранение известных параметров выбора. *Принятый риск*: если El Corte Inglés использует редкий нестандартный query-ключ для варианта, он будет удалён — легко расширяется добавлением ключа в `_ELCORTEINGLES_VARIANT_KEYS` (фиксируется в Step 7).
2. **Синтетические кассеты вместо живых запросов**: из-за Cloudflare/Akamai anti-bot защиты на `elcorteingles.es` и запрета на обход CAPTCHA/anti-bot тесты используют синтетические кассеты. Проверка реальной HTML-разметки, реальных параметров варианта и коротких ссылок «Поделиться» (если используется отдельный домен) выносится в остаточный риск на Шаге 7.
3. **Не добавляем новые `CHALLENGE_SIGNATURES`**: 403/429/503, существующие сигнатуры (`access denied`, `cloudflare`, `akamai`, `turnstile` и т.д.) и редиректы на страницы без товара уже обеспечивают деградацию; неизвестные 200-OK challenge-страницы без редиректа — риск Шага 7.

## Q&A

- **Q: Требуется ли изменение `parser.py` или `service.py`?**
  A: Нет. `BaseMarketplaceRule` уже предоставляет все необходимые хуки (`store_name_overrides_page`, `strict_pricing`, `requires_product_url`, `exact_domain_match`, `allowed_hosts`, `_parse_allowed_url`, `_filter_variant_params`, `_log_url_cleaned`), а `parse_decimal_price` уже корректно разбирает испанский формат цен в евро.
- **Q: Почему `require_bound_offer` оставлен `False`?**
  A: Чтобы не отбрасывать валидные цены из OpenGraph/Microdata или JSON-LD, когда `Offer.url` не совпадает буквально с URL с query-параметрами варианта. Защита от неоднозначных цен обеспечивается `strict_pricing = True`.
