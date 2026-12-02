# WISHENKA-418: Поддержка ссылок на товары IKEA (`ikea.com/es/es`)

## Research

Применяются стандарты `lsr-python` (типизация, `pytest.mark.timeout`, структурированное логирование) и архитектурный паттерн задач WISHENKA-410–417 (`AmazonEsRule`, `AliExpressRule`, `TemuRule`, `MiraviaRule`, `ElCorteInglesRule`, `PcComponentesRule`, `MediaMarktRule`, `DecathlonRule`).

В [marketplaces.py](file:///home/src/wishenka/items/marketplaces.py#L108-L250) класс `BaseMarketplaceRule` предоставляет общие хелперы `exact_domain_match`, `allowed_hosts`, `_parse_allowed_url`, `_filter_variant_params` (возвращающий сохранённые ключи в порядке объявления `variant_keys`) и `_log_url_cleaned`, а также модуль содержит общий валидатор пути [`_parse_safe_path_url`](file:///home/src/wishenka/items/marketplaces.py#L646-L674). Модули [parser.py](file:///home/src/wishenka/items/parser.py) и [service.py](file:///home/src/wishenka/items/service.py) обобщённо читают политики правила (`store_name_overrides_page`, `strict_pricing`, `requires_product_url`), поэтому поддержка `ikea.com/es/es` реализуется добавлением `IkeaRule` в [wishenka/items/marketplaces.py](file:///home/src/wishenka/items/marketplaces.py) **без изменения** `parser.py`, `service.py`, `fetcher.py`, `rules_config.py`, `schemas.py`, `models.py` и правил других магазинов.

### Веб-исследование структуры URL и защиты `ikea.com/es/es`

По результатам открытого веб-поиска (без обхода anti-bot защиты и без прямых запросов к защищённым страницам):

1. **Основные типы товарных URL на `ikea.com/es/es` / `www.ikea.com/es/es`**:
   - **Стандартная товарная страница**:
     `https://www.ikea.com/es/es/p/<product-slug>-<article_id>/` (допускается также вариант без завершающего слэша), где:
     - префикс `/es/es/p/` однозначно задаёт испанскую витрину (`es/es`) и раздел товара (`p`);
     - `<article_id>` — 8-значный артикул товара без точек (например, `00263850` для `002.638.50`, как в `billy-libreria-blanco-00263850`) либо идентификатор комбинации/комплекта с префиксом `s` и 8 цифрами (например, `s89485672` / `s99227065`).
   - **Короткие ссылки**:
     Мобильное приложение и функция «Поделиться» IKEA (Ingka Group) используют короткие ссылки `https://ingka.page.link/<id>`, которые переадресуют на целевую страницу вида `https://www.ikea.com/es/es/p/...`. Поскольку `service.py` при исходной ссылке на внешний домен (`source_id is None`) разрешает безопасный редирект до целевой страницы товара и выводит `store_name` по конечному URL, специальное правило для `ingka.page.link` не требуется — достаточно штатного прохождения редиректа в `fetcher` + `service.py`.
   - **Нетоварные и внеобластные страницы**:
     Корень `/`, `/es/es/`, категории (`/es/es/cat/...`), поиск (`/es/es/search/?q=...`), корзина/избранное/поддержка (`/es/es/shoppingcart/`, `/es/es/favourites/`, `/es/es/customer-service/`), а также другие локализации (`/fr/fr/p/...`, `/us/en/p/...`, `/es/en/p/...`) и пути под `/es/es/p/...` без 8-значного артикула.
2. **Варианты и параметры запроса**:
   - На платформе IKEA выбор варианта (цвет, размер, комплектация) преимущественно кодируется сменой артикула в конце пути (`<article_id>`, например `00263850` vs `s89485672`), поэтому `product_identity` различает варианты уже на уровне `ikea:<article_id>`.
   - Дополнительно поддерживается allowlist query-параметров варианта/модификации (`variant`, `color`, `colour`, `size`, `talla`, `sku`, `sku_id`, `article`, `offer`, `offer_id`, `id`), если они присутствуют в ссылке.
   - Маркетинговые и навигационные параметры (`utm_*`, `gclid`, `fbclid`, `ref`, `src`, `from`, `q`, `query`, `sort`, `page`, `modal`, `autoast` и др.) и фрагменты (`#...`) удаляются при нормализации.
3. **Защита от ботов и разметка**:
   - Автоматические HTTP-запросы к `ikea.com` могут сталкиваться с WAF / anti-bot защитой (`403`/`429`/`503` или challenge-страницы). Обход anti-bot/CAPTCHA и браузерный рендеринг **не применяются**; при срабатывании защиты сервис штатно деградирует к ручному заполнению (`anti_bot_challenge` / `http_error` / `redirected_off_product`) с сохранением `store_name="IKEA"` и нормализованной ссылки.
   - Живая HTTP-разметка `ikea.com/es/es` и поведение реальных редиректов `ingka.page.link` не проверялись из-за ограничений среды и политики запрета обхода anti-bot; для офлайн-тестирования используются синтетические YAML-кассеты, а проверка реальных ответов магазина фиксируется как принятый риск для Шага 7.

### Базовые измерения на текущем коде (до изменений)

- В [wishenka/items/marketplaces.py](file:///home/src/wishenka/items/marketplaces.py#L1035-L1044) `_BUILTIN_RULES` содержит 8 правил (`AmazonEsRule`..`DecathlonRule`); `IkeaRule` отсутствует (`MarketplaceRegistry.get_rule("https://www.ikea.com/es/es/p/billy-libreria-blanco-00263850/")` возвращает `None`, `MarketplaceRegistry.derive_store_name(...)` возвращает `None`).
- Испанский формат цен (`12,34 €`, `1.234,56 €`, `1 234,56 €`, `€ 9,99`, `12,34 EUR`, `EUR 12,34`) уже поддерживается в `parse_decimal_price` и `normalize_currency` в [wishenka/items/parser.py](file:///home/src/wishenka/items/parser.py).
- Каталог `tests/cassettes/marketplaces/` содержит 26 кассет.

## Implementation Plan

1. **Шаг 3 (сначала — красные тесты и синтетические кассеты)**:
   - Создать синтетические кассеты `tests/cassettes/marketplaces/ikea_product.yaml` (200 OK, OG + JSON-LD `Product` с ценой в `EUR`, без сигнатур из `CHALLENGE_SIGNATURES`) и `tests/cassettes/marketplaces/ikea_antibot.yaml` (403 Forbidden).
   - Создать `tests/test_ikea_support.py` с пер-хостовым офлайн-стабом DNS (`_offline_dns`), сбросом реестра (`_reset_registry`) и `pytestmark = pytest.mark.timeout(15)`.
2. **Шаг 4 (реализация до зелёных тестов)**:
   - Добавить `IkeaRule` в [wishenka/items/marketplaces.py](file:///home/src/wishenka/items/marketplaces.py), зарегистрировать в `_BUILTIN_RULES` (после `DecathlonRule`) и экспортировать в `__all__`.
   - Не изменять `parser.py`, `service.py`, `fetcher.py`, `rules_config.py`, `schemas.py`, `models.py` и правила других магазинов.
3. **Шаги 5–8**:
   - Очистка кода и статический анализ (`make check`), проверка наблюдаемости (`marketplace_url_cleaned`, `marketplace_rule_matched`, `strict_price_dropped`), фиксация остаточных рисков в `60-tech-debt.md` (включая проверку реальных ответов `ikea.com/es/es` и `ingka.page.link` без обхода anti-bot), обновление `doc/dev/items.md`.

**Mandatory — Failing Repro (next Step 3):**
- **Где**: `tests/test_ikea_support.py` + синтетические кассеты `tests/cassettes/marketplaces/ikea_product.yaml` и `tests/cassettes/marketplaces/ikea_antibot.yaml`.
- **Как форсируется падение без внешних зависимостей**: пер-хостовый DNS-стаб (`wishenka.items.fetcher.resolve_and_validate_host` возвращает `["8.8.8.8"]` только для разрешённых тестовых хостов, литеральные IP идут в реальный `resolve_and_validate_host` для проверки SSRF) + `offline_replay_route` / `cassette_replay_routes`.
- **Что проверяет красный тест (до реализации `IkeaRule`)**:
  1. **Хосты и область**: `MarketplaceRegistry.get_rule` для `ikea.com` и `www.ikea.com` не `None`, `store_name == "IKEA"` (`derive_store_name` и `parser.derive_store_name`); out-of-scope guard для `m.ikea.com`, `ww8.ikea.com`, `ikea.fr`, `ikea.de`, `www.www.ikea.com`, `ikea.com.evil.example` (зелёный до и после).
  2. **Распознавание товарных ссылок и `clean_url`**: товарные ссылки `/es/es/p/<slug>-<8digits>/` и `/es/es/p/<slug>-s<8digits>` (с и без завершающего слэша); нормализация к `https://www.ikea.com/es/es/p/.../` с сохранением `/es/es/`, артикула и разрешённых параметров варианта (`variant`, `color`, `size`, `talla`, `sku`, `offer`, `id` и др.) в каноническом порядке `variant_keys`; удаление трекинга (`utm_*`, `gclid`, `fbclid`, `ref`, `src`, `from`, `q`, `sort`, `page`) и фрагментов; идемпотентность; логирование `marketplace_url_cleaned` с `url_domain="ikea"`.
  3. **Нетоварные, внерегиональные и небезопасные ссылки**: `/`, `/es/es/`, `/es/es/cat/estanterias`, `/es/es/search/?q=billy`, `/es/es/shoppingcart/`, `/fr/fr/p/billy-00263850/`, `/es/en/p/billy-00263850/`, `/es/es/p/solo-slug/`, `..`, `%00`, кривой порт, userinfo -> `product_identity is None`, `service` деградирует с `fallback_reason="not_a_product_link"` без обращения к сети.
  4. **Строгое извлечение цен и испанский формат (`strict_pricing=True`)**: `12,34 €`, `1.234,56 €`, `1 234,56 €`, `€ 9,99`, `12,34 EUR`, `EUR 12,34` -> корректный `float`/`int` + `EUR`; цена без валюты, `"$12.34"`, `AggregateOffer` с разными ценами, список разных `Offer` -> `price is None` и `currency is None`; `og:site_name` не перезаписывает `"IKEA"`.
  5. **Редиректы, SSRF и anti-bot**: редирект с короткой/внешней ссылки (`ingka.page.link`) или того же товара (с/без трекинга) успешен; редирект на главную, категорию, другой артикул (`s89485672` vs `00263850`), другой регион (`/fr/fr/p/...`) или `m.ikea.com` -> `redirected_off_product`; редирект на `http://127.0.0.1/` -> `ssrf_blocked`; кассета `ikea_antibot` (403) и 200 OK с общей сигнатурой -> `anti_bot_challenge` с `store_name="IKEA"`; кассета `ikea_product` -> `is_fallback=False`, `currency="EUR"`, `store_name="IKEA"`.
  6. **Совместимость**: все существующие маркетплейсы и `_BUILTIN_RULES` работают без регрессий; `test_marketplace_cassettes.py --verify` проходит.
- **Последовательность**: исследование (Шаг 2) → красные тесты и кассеты (Шаг 3) → реализация `IkeaRule` до зелёного состояния (Шаг 4).

## Architecture

### Схема взаимодействия модулей

```mermaid
flowchart LR
  UI["Wish Form / API"] --> SVC["service.ItemPreviewService"]
  SVC -->|"clean_url / get_rule"| REG["marketplaces.MarketplaceRegistry"]
  REG -->|"builtin rules (always-on)"| IKEA["IkeaRule (NEW)"]
  REG -->|"builtin rules"| OTHER["AmazonEs / AliExpress / Temu / Miravia / ElCorteIngles / PcComponentes / MediaMarkt / Decathlon"]
  REG -->|"snapshot rules"| SNAP["Ozon / WB / YM / Avito / Megamarket"]
  IKEA -->|"base helpers + _parse_safe_path_url"| BASE["BaseMarketplaceRule"]
  SVC -->|"requires_product_url: product_identity"| IKEA
  SVC -->|"SSRF-safe HTTP fetch (incl. ingka.page.link redirects)"| FET["fetcher"]
  SVC -->|"challenge check (403/429/503 + existing signatures)"| SIG["CHALLENGE_SIGNATURES"]
  SVC -->|"extract metadata"| PAR["parser.HtmlMetadataExtractor"]
  PAR -->|"strict_pricing & store_name_overrides_page"| IKEA
  PAR -->|"JSON-LD -> OG -> Microdata -> HTML"| CASC["parse_decimal_price / explicit_currency"]
```

### Модули и ответственность

| Модуль | Статус | Ответственность |
| ------ | ------ | --------------- |
| [wishenka/items/marketplaces.py](file:///home/src/wishenka/items/marketplaces.py) | **Изменяется** | Новый класс `IkeaRule`, константы `_IKEA_*`, регистрация в `_BUILTIN_RULES`, экспорт в `__all__`. Переиспользует хелперы `BaseMarketplaceRule` и `_parse_safe_path_url`. |
| [wishenka/items/parser.py](file:///home/src/wishenka/items/parser.py) | **Не изменяется** | Обобщённо читает `strict_pricing` и `store_name_overrides_page`; уже поддерживает испанский формат цен и `EUR`. |
| [wishenka/items/service.py](file:///home/src/wishenka/items/service.py) | **Не изменяется** | Обобщённо читает `requires_product_url` и `product_identity` до и после редиректов; обрабатывает `403/429/503` и `CHALLENGE_SIGNATURES`; пропускает безопасные внешние редиректы (включая короткие ссылки). |
| `fetcher.py`, `ssrf.py`, `rules_config.py`, `schemas.py`, `models.py` | **Не изменяются** | Действуют существующие SSRF-проверки, таймауты, лимиты размера и кэширование. |
| `tests/test_ikea_support.py`, `tests/cassettes/marketplaces/ikea_{product,antibot}.yaml` | **Новые (Шаг 3)** | Офлайн-тесты и синтетические кассеты (всего кассет в каталоге: 26 → 28). |

### Детальный дизайн `IkeaRule`

`IkeaRule` наследует `BaseMarketplaceRule`:

- **Атрибуты политики**:
  - `domains = ("ikea.com",)`
  - `store_name = "IKEA"`
  - `store_icon_url = None`
  - `store_name_overrides_page = True`
  - `strict_pricing = True`
  - `requires_product_url = True`
  - `exact_domain_match = True`
  - `allowed_hosts = _IKEA_HOSTS = frozenset({"ikea.com", "www.ikea.com"})`
- **Идентификация и валидация пути (`_identify(url)`)**:
  - Вызывает `_parse_safe_path_url(self, url)` (проверяет длину `<= 4096`, допустимые ASCII-символы, `_parse_allowed_url`, `http`/`https`, отсутствие порта/params/userinfo, непустые сегменты без `..`/`.`/`\`/`%2e`).
  - Проверяет формат товарного пути испанской витрины:
    - `len(segments) == 4 and segments[0].lower() == "es" and segments[1].lower() == "es" and segments[2].lower() == "p"`;
    - последний сегмент `segments[3]` соответствует `_IKEA_PRODUCT_RE = re.compile(r"(?:[A-Za-z0-9_.~%-]+-)?(?P<id>[sS]?\d{8})")` → `pid = f"ikea:{match.group('id').lower()}"`.
  - Нормализует путь с каноническим префиксом `/es/es/p/` и завершающим слэшем: `normalized_path = f"/es/es/p/{segments[3]}/"`.
  - Возвращает `(pid, normalized_path, parse_qsl(query_str, keep_blank_values=True))` или `None`.
- **Фильтрация параметров вариантов (`_filter_variants(query)`)**:
  - Использует `self._filter_variant_params(query, variant_keys=_IKEA_VARIANT_KEYS, value_validator=_IKEA_VARIANT_VAL_RE.fullmatch, dedup_as_removed=True)`, где:
    - `_IKEA_VARIANT_KEYS = ("variant", "color", "colour", "size", "talla", "sku", "sku_id", "article", "offer", "offer_id", "id")` (в нижнем регистре; `_filter_variant_params` возвращает сохранённые параметры в порядке объявления `variant_keys`);
    - `_IKEA_VARIANT_VAL_RE = re.compile(r"[A-Za-z0-9_. -]{1,64}")`.
- **Очистка URL (`clean_url`)**:
  - Если `_identify(url)` вернул `None`: делегирует `super().clean_url(url)`.
  - Если `_identify(url)` успешен: собирает `urlunsplit(("https", "www.ikea.com", normalized_path, urlencode(kept), ""))` и вызывает `self._log_url_cleaned(removed, url_domain="ikea")`.
- **Идентичность товара (`product_identity`)**:
  - Возвращает `f"{pid}?{urlencode(kept)}"` при наличии сохранённых параметров варианта, иначе `pid`.

### Принятые решения и риски

1. **Ограничение области доменом `ikea.com` / `www.ikea.com` и префиксом `/es/es/p/`**: поддомены (`m.ikea.com`, `ww8.ikea.com`) и другие региональные витрины (`/fr/fr/p/`, `/us/en/p/`, `/es/en/p/`) исключены через `exact_domain_match=True`, `allowed_hosts` и проверку префикса `/es/es/p/`, что соответствует границам задачи.
2. **Короткие ссылки (`ingka.page.link`)**: обрабатываются штатно как внешние редиректы в `service.py` + `fetcher.py` без добавления отдельного домена коротких ссылок в `IkeaRule`. *Принятый риск*: если в мобильных ссылках IKEA используются дополнительные домены редиректов или промежуточные JS-страницы вместо HTTP 30x, это не проверялось на живом трафике (риск Шага 7).
3. **Синтетические кассеты вместо живых запросов**: из-за возможной WAF/anti-bot защиты на `ikea.com` и запрета на обход CAPTCHA/anti-bot тесты используют синтетические кассеты. Проверка реальной HTML-разметки, формата JSON-LD/OG, возможных 200-OK challenge-страниц и нестандартных параметров вариантов выносится в остаточный риск на Шаге 7.

## Q&A

- **Q: Требуется ли изменение `parser.py` или `service.py`?**
  A: Нет. `BaseMarketplaceRule` уже предоставляет все необходимые хуки, `service.py` штатно обрабатывает внешние редиректы на целевой товар, а `parse_decimal_price` корректно разбирает испанский формат цен в евро.
- **Q: Как сохраняются выбранные варианты товара IKEA при нормализации?**
  A: В каталоге IKEA варианты (цвет, размер, комплектация) преимущественно идентифицируются собственным 8-значным артикулом (`00263850` или `s89485672`) в пути URL, который входит в `product_identity`, а возможные query-параметры варианта дополнительно сохраняются через allowlist `_IKEA_VARIANT_KEYS`.
- **Q: Почему `require_bound_offer` оставлен `False`?**
  A: Чтобы не отбрасывать валидные цены из OpenGraph/Microdata или JSON-LD, когда `Offer.url` отличается отсутствием/наличием завершающего слэша или query-параметров. Защита от неоднозначных цен обеспечивается `strict_pricing = True`.
