# WISHENKA-419: Поддержка ссылок на товары Zara (zara.com/es)

## Research

Применяются стандарты `lsr-python` (типизация, `pytest.mark.timeout`, структурированное логирование) и архитектурный паттерн задач WISHENKA-410–418 (`AmazonEsRule`, `AliExpressRule`, `TemuRule`, `MiraviaRule`, `ElCorteInglesRule`, `PcComponentesRule`, `MediaMarktRule`, `DecathlonRule`, `IkeaRule`).

В [marketplaces.py](file:///home/src/wishenka/items/marketplaces.py#L108-L250) класс `BaseMarketplaceRule` предоставляет общие хелперы `exact_domain_match`, `allowed_hosts`, `_parse_allowed_url`, `_filter_variant_params` (возвращающий сохранённые ключи в порядке объявления `variant_keys`) и `_log_url_cleaned`, а также модуль содержит общий валидатор пути [`_parse_safe_path_url`](file:///home/src/wishenka/items/marketplaces.py#L646-L674). Модули [parser.py](file:///home/src/wishenka/items/parser.py) и [service.py](file:///home/src/wishenka/items/service.py) обобщённо читают политики правила (`store_name_overrides_page`, `strict_pricing`, `requires_product_url`), поэтому поддержка `zara.com/es` реализуется добавлением `ZaraRule` в [wishenka/items/marketplaces.py](file:///home/src/wishenka/items/marketplaces.py) **без изменения** `parser.py`, `service.py`, `fetcher.py`, `rules_config.py`, `schemas.py`, `models.py` и правил других магазинов.

### Веб-исследование структуры URL и защиты `zara.com/es`

По результатам открытого веб-поиска (без обхода anti-bot защиты и без прямых запросов к защищённым страницам):

1. **Основные типы товарных URL на `zara.com/es` / `www.zara.com/es`**:
   - **Стандартная товарная страница**:
     `https://www.zara.com/es/es/<product-slug>-p<id>.html` и `https://www.zara.com/es/en/<product-slug>-p<id>.html` (а также региональные языки испанской витрины, например `/es/ca/`, `/es/gl/`, `/es/eu/`), где:
     - первый сегмент `/es/` однозначно задаёт испанскую витрину (`zara.com/es`);
     - второй сегмент (`/es/`, `/en/`, `/ca/`, `/gl/`, `/eu/`) задаёт язык интерфейса внутри испанской витрины;
     - третий сегмент `<product-slug>-p<id>.html` (или `p<id>.html`) содержит маркер товара `-p` и числовой идентификатор товара `<id>` (обычно 8 цифр, например `p01234567.html`).
   - **Короткие ссылки и ссылки «Поделиться»**:
     Мобильное приложение и кнопка «Поделиться» Zara используют короткие ссылки `https://go.zara/...` и `https://www.zara.com/share/...`, которые переадресуют на целевую страницу товара `https://www.zara.com/es/...-p<id>.html`.
     - Внешние короткие ссылки `https://go.zara/...` обрабатываются штатно в `service.py` + `fetcher.py`: до редиректа `MarketplaceRegistry.get_rule` возвращает `None` (`product_rule is None`), `fetcher` проходит безопасный HTTP-редирект до `www.zara.com/es/...-p<id>.html`, после чего `service.py` определяет `store_name="Zara"` по конечному URL и извлекает метаданные.
     - *Принятый риск*: если используется ссылка вида `https://www.zara.com/share/...` (на том же домене `zara.com`, но без `/es/...-p<id>.html`), `ZaraRule` с `requires_product_url=True` вернёт `product_identity=None` и `service.py` завершит обработку с `fallback_reason="not_a_product_link"` без сетевого запроса; реальное поведение `go.zara` и `zara.com/share/` не проверялось на живом трафике и фиксируется как риск Шага 7.
   - **Нетоварные и внеобластные страницы**:
     Корень `/`, `/es/`, `/es/es/`, категории (`-l<id>.html`), поиск (`/es/es/search`), корзина/избранное/аккаунт, а также другие региональные витрины (`/fr/fr/...-p<id>.html`, `/us/en/...-p<id>.html`, `/uk/en/...-p<id>.html`) и поддомены (`m.zara.com`, `static.zara.net`).
2. **Варианты и параметры запроса (`v1`, `v2`, цвет, размер)**:
   - В URL Zara параметр `v1=<id>` кодирует выбранный вариант/цвет/динамическую ссылку каталога, а `v2=<id>` обычно отражает контекст категории/навигации.
   - Для сохранения выбранного варианта (цвет, размер) в `ZaraRule` используется allowlist `_ZARA_VARIANT_KEYS = ("v1", "variant", "color", "colour", "size", "talla", "sku", "sku_id")`.
   - Параметр `v2`, маркетинговые и навигационные параметры (`utm_*`, `gclid`, `fbclid`, `ref`, `src`, `from`, `q`, `sort`, `page` и др.) и фрагменты (`#...`) удаляются при нормализации.
3. **Защита от ботов и разметка**:
   - `zara.com` активно защищён WAF / anti-bot системами (например, Akamai), поэтому прямые автоматические HTTP-запросы могут получать `403`/`429`/`503` или challenge-страницы. Обход anti-bot/CAPTCHA и браузерный рендеринг **не применяются**; при срабатывании защиты сервис штатно деградирует к ручному заполнению (`anti_bot_challenge` / `http_error` / `redirected_off_product`) с сохранением `store_name="Zara"` и нормализованной ссылки.
   - Живая HTTP-разметка `zara.com/es` (JSON-LD, OpenGraph, порядок полей, реальные редиректы `go.zara`) не проверялась из-за ограничений среды и политики запрета обхода anti-bot; для офлайн-тестирования используются синтетические YAML-кассеты, а проверка реальных ответов магазина фиксируется как принятый риск для Шага 7.

### Базовые измерения на текущем коде (до изменений)

- В [wishenka/items/marketplaces.py](file:///home/src/wishenka/items/marketplaces.py#L1116-L1126) `_BUILTIN_RULES` содержит 9 правил (`AmazonEsRule`..`IkeaRule`); `ZaraRule` отсутствует (`MarketplaceRegistry.get_rule("https://www.zara.com/es/es/camisa-lino-p01234567.html")` возвращает `None`, `MarketplaceRegistry.derive_store_name(...)` возвращает `None`).
- Испанский формат цен (`12,34 €`, `1.234,56 €`, `1 234,56 €`, `€ 9,99`, `12,34 EUR`, `EUR 12,34`) уже поддерживается в `parse_decimal_price` и `normalize_currency` в [wishenka/items/parser.py](file:///home/src/wishenka/items/parser.py).
- Каталог `tests/cassettes/marketplaces/` содержит 28 кассет.

## Implementation Plan

1. **Шаг 3 (сначала — красные тесты и синтетические кассеты)**:
   - Создать синтетические кассеты `tests/cassettes/marketplaces/zara_product.yaml` (200 OK, OG + JSON-LD `Product` с ценой в `EUR`, без сигнатур из `CHALLENGE_SIGNATURES`) и `tests/cassettes/marketplaces/zara_antibot.yaml` (403 Forbidden).
   - Создать `tests/test_zara_support.py` с пер-хостовым офлайн-стабом DNS (`_offline_dns`), сбросом реестра (`_reset_registry`) и `pytestmark = pytest.mark.timeout(15)`.
2. **Шаг 4 (реализация до зелёных тестов)**:
   - Добавить `ZaraRule` в [wishenka/items/marketplaces.py](file:///home/src/wishenka/items/marketplaces.py), зарегистрировать в `_BUILTIN_RULES` (после `IkeaRule`) и экспортировать в `__all__`.
   - Не изменять `parser.py`, `service.py`, `fetcher.py`, `rules_config.py`, `schemas.py`, `models.py` и правила других магазинов.
3. **Шаги 5–8**:
   - Очистка кода и статический анализ (`make check`), проверка наблюдаемости (`marketplace_url_cleaned`, `marketplace_rule_matched`, `strict_price_dropped`), фиксация остаточных рисков в `60-tech-debt.md` (включая проверку реальных ответов `zara.com/es`, `go.zara` и `zara.com/share/` без обхода anti-bot), обновление `doc/dev/items.md`.

**Mandatory — Failing Repro (next Step 3):**
- **Где**: `tests/test_zara_support.py` + синтетические кассеты `tests/cassettes/marketplaces/zara_product.yaml` и `tests/cassettes/marketplaces/zara_antibot.yaml`.
- **Как форсируется падение без внешних зависимостей**: пер-хостовый DNS-стаб (`wishenka.items.fetcher.resolve_and_validate_host` возвращает `["8.8.8.8"]` только для разрешённых тестовых хостов, литеральные IP идут в реальный `resolve_and_validate_host` для проверки SSRF) + `offline_replay_route` / `cassette_replay_routes`.
- **Что проверяет красный тест (до реализации `ZaraRule`)**:
  1. **Хосты и область**: `MarketplaceRegistry.get_rule` для `zara.com` и `www.zara.com` не `None`, `store_name == "Zara"` (`derive_store_name` и `parser.derive_store_name`); out-of-scope guard для `m.zara.com`, `static.zara.net`, `zara.fr`, `zara.co.uk`, `www.www.zara.com`, `zara.com.evil.example` (зелёный до и после).
  2. **Распознавание товарных ссылок и `clean_url`**: товарные ссылки `/es/es/<slug>-p<id>.html`, `/es/en/<slug>-p<id>.html` (и без slug `p<id>.html`); нормализация к `https://www.zara.com/es/<lang>/<slug>-p<id>.html` с сохранением `/es/<lang>/`, идентификатора товара и разрешённых параметров варианта (`v1`, `variant`, `color`, `colour`, `size`, `talla`, `sku`, `sku_id`) в каноническом порядке `_ZARA_VARIANT_KEYS`; удаление `v2`, трекинга (`utm_*`, `gclid`, `fbclid`, `ref`, `src`, `from`, `q`, `sort`, `page`) и фрагментов; идемпотентность; логирование `marketplace_url_cleaned` с `url_domain="zara"`.
  3. **Нетоварные, внерегиональные и небезопасные ссылки**: `/`, `/es/`, `/es/es/`, `/es/es/woman-dresses-l1066.html`, `/es/es/search?searchTerm=camisa`, `/es/es/shop/cart`, `/fr/fr/chemise-p01234567.html`, `/us/en/shirt-p01234567.html`, `/es/es/solo-slug.html`, `..`, `%00`, кривой порт, userinfo -> `product_identity is None`, `service` деградирует с `fallback_reason="not_a_product_link"` без обращения к сети.
  4. **Строгое извлечение цен и испанский формат (`strict_pricing=True`)**: `29,95 €`, `1.234,56 €`, `1 234,56 €`, `€ 9,99`, `29,95 EUR`, `EUR 29,95` -> корректный `float`/`int` + `EUR`; цена без валюты, `"$29.95"`, `AggregateOffer` с разными ценами, список разных `Offer` -> `price is None` и `currency is None`; `og:site_name` не перезаписывает `"Zara"`.
  5. **Редиректы, SSRF и anti-bot**: редирект с короткой внешней ссылки (`go.zara/...`) или того же товара (с/без трекинга) успешен; редирект на главную, категорию, другой товар (`p09999999` vs `p01234567`), другой регион (`/fr/fr/...`) или `m.zara.com` -> `redirected_off_product`; редирект на `http://127.0.0.1/` -> `ssrf_blocked`; кассета `zara_antibot` (403) и 200 OK с общей сигнатурой -> `anti_bot_challenge` с `store_name="Zara"`; кассета `zara_product` -> `is_fallback=False`, `currency="EUR"`, `store_name="Zara"`.
  6. **Совместимость**: все существующие маркетплейсы и `_BUILTIN_RULES` работают без регрессий; `test_marketplace_cassettes.py --verify` проходит.
- **Последовательность**: исследование (Шаг 2) → красные тесты и кассеты (Шаг 3) → реализация `ZaraRule` до зелёного состояния (Шаг 4).

## Architecture

### Схема взаимодействия модулей

```mermaid
flowchart LR
  UI["Wish Form / API"] --> SVC["service.ItemPreviewService"]
  SVC -->|"clean_url / get_rule"| REG["marketplaces.MarketplaceRegistry"]
  REG -->|"builtin rules (always-on)"| ZARA["ZaraRule (NEW)"]
  REG -->|"builtin rules"| OTHER["AmazonEs / AliExpress / Temu / Miravia / ElCorteIngles / PcComponentes / MediaMarkt / Decathlon / IKEA"]
  REG -->|"snapshot rules"| SNAP["Ozon / WB / YM / Avito / Megamarket"]
  ZARA -->|"base helpers + _parse_safe_path_url"| BASE["BaseMarketplaceRule"]
  SVC -->|"requires_product_url: product_identity"| ZARA
  SVC -->|"SSRF-safe HTTP fetch (incl. go.zara redirects)"| FET["fetcher"]
  SVC -->|"challenge check (403/429/503 + existing signatures)"| SIG["CHALLENGE_SIGNATURES"]
  SVC -->|"extract metadata"| PAR["parser.HtmlMetadataExtractor"]
  PAR -->|"strict_pricing & store_name_overrides_page"| ZARA
  PAR -->|"JSON-LD -> OG -> Microdata -> HTML"| CASC["parse_decimal_price / explicit_currency"]
```

### Модули и ответственность

| Модуль | Статус | Ответственность |
| ------ | ------ | --------------- |
| [wishenka/items/marketplaces.py](file:///home/src/wishenka/items/marketplaces.py) | **Изменяется** | Новый класс `ZaraRule`, константы `_ZARA_*`, регистрация в `_BUILTIN_RULES`, экспорт в `__all__`. Переиспользует хелперы `BaseMarketplaceRule` и `_parse_safe_path_url`. |
| [wishenka/items/parser.py](file:///home/src/wishenka/items/parser.py) | **Не изменяется** | Обобщённо читает `strict_pricing` и `store_name_overrides_page`; уже поддерживает испанский формат цен и `EUR`. |
| [wishenka/items/service.py](file:///home/src/wishenka/items/service.py) | **Не изменяется** | Обобщённо читает `requires_product_url` и `product_identity` до и после редиректов; обрабатывает `403/429/503` и `CHALLENGE_SIGNATURES`; пропускает безопасные внешние редиректы (включая короткие ссылки `go.zara`). |
| `fetcher.py`, `ssrf.py`, `rules_config.py`, `schemas.py`, `models.py` | **Не изменяются** | Действуют существующие SSRF-проверки, таймауты, лимиты размера и кэширование. |
| `tests/test_zara_support.py`, `tests/cassettes/marketplaces/zara_{product,antibot}.yaml` | **Новые (Шаг 3)** | Офлайн-тесты и синтетические кассеты (всего кассет в каталоге: 28 → 30). |

### Детальный дизайн `ZaraRule`

`ZaraRule` наследует `BaseMarketplaceRule`:

- **Атрибуты политики**:
  - `domains = ("zara.com",)`
  - `store_name = "Zara"`
  - `store_icon_url = None`
  - `store_name_overrides_page = True`
  - `strict_pricing = True`
  - `requires_product_url = True`
  - `exact_domain_match = True`
  - `allowed_hosts = _ZARA_HOSTS = frozenset({"zara.com", "www.zara.com"})`
- **Идентификация и валидация пути (`_identify(url)`)**:
  - Вызывает `_parse_safe_path_url(self, url)` (проверяет длину `<= 4096`, допустимые ASCII-символы, `_parse_allowed_url`, `http`/`https`, отсутствие порта/params/userinfo, непустые сегменты без `..`/`.`/`\`/`%2e`).
  - Проверяет формат товарного пути испанской витрины:
    - `len(segments) == 3 and segments[0].lower() == "es" and segments[1].lower() in _ZARA_ES_LANGS`, где `_ZARA_ES_LANGS = frozenset({"es", "en", "ca", "gl", "eu"})`;
    - последний сегмент `segments[2]` соответствует `_ZARA_PRODUCT_RE = re.compile(r"(?:[A-Za-z0-9_.~%-]+-)?p(?P<id>\d{6,12})\.html")` → `pid = f"zara:{match.group('id')}"`.
  - Нормализует путь с каноническим префиксом `/es/{lang}/`: `normalized_path = f"/es/{segments[1].lower()}/{segments[2]}"`.
  - Возвращает `(pid, normalized_path, parse_qsl(query_str, keep_blank_values=True))` или `None`.
- **Фильтрация параметров вариантов (`_filter_variants(query)`)**:
  - Использует `self._filter_variant_params(query, variant_keys=_ZARA_VARIANT_KEYS, value_validator=_ZARA_VARIANT_VAL_RE.fullmatch, dedup_as_removed=True)`, где:
    - `_ZARA_VARIANT_KEYS = ("v1", "variant", "color", "colour", "size", "talla", "sku", "sku_id")` (в нижнем регистре; `_filter_variant_params` возвращает сохранённые параметры в порядке объявления `_ZARA_VARIANT_KEYS`);
    - `_ZARA_VARIANT_VAL_RE = re.compile(r"[A-Za-z0-9_. -]{1,64}")`.
- **Очистка URL (`clean_url`)**:
  - Если `_identify(url)` вернул `None`: делегирует `super().clean_url(url)`.
  - Если `_identify(url)` успешен: собирает `urlunsplit(("https", "www.zara.com", normalized_path, urlencode(kept), ""))` и вызывает `self._log_url_cleaned(removed, url_domain="zara")`.
- **Идентичность товара (`product_identity`)**:
  - Возвращает `f"{pid}?{urlencode(kept)}"` при наличии сохранённых параметров варианта, иначе `pid`.

### Принятые решения и риски

1. **Ограничение области доменом `zara.com` / `www.zara.com` и префиксом `/es/<lang>/`**: поддомены (`m.zara.com`, `static.zara.net`) и другие региональные витрины (`/fr/fr/`, `/us/en/`, `/uk/en/`) исключены через `exact_domain_match=True`, `allowed_hosts` и проверку префикса `/es/<lang>/`, что соответствует границам задачи.
2. **Короткие ссылки (`go.zara` и `zara.com/share/`)**: внешние короткие ссылки `go.zara` обрабатываются штатно как внешние редиректы в `service.py` + `fetcher.py` без добавления отдельного домена коротких ссылок в `ZaraRule`. *Принятый риск*: ссылки `zara.com/share/...` без `/es/` отклоняются `ZaraRule` как `not_a_product_link`, а возможные JS-редиректы или дополнительные домены коротких ссылок не проверялись на живом трафике (риск Шага 7).
3. **Параметры `v1` и `v2`**: `v1` сохраняется как идентификатор варианта/цвета, а `v2` (навигационный/категорийный контекст) удаляется при очистке. *Принятый риск*: если в редких сценариях `v2` влияет на отображение цены/варианта на живой странице, это фиксируется к проверке на Шаге 7.
4. **Синтетические кассеты вместо живых запросов**: из-за возможной WAF/anti-bot защиты на `zara.com` и запрета на обход CAPTCHA/anti-bot тесты используют синтетические кассеты. Проверка реальной HTML-разметки, формата JSON-LD/OG и возможных 200-OK challenge-страниц выносится в остаточный риск на Шаге 7.

## Q&A

- **Q: Требуется ли изменение `parser.py` или `service.py`?**
  A: Нет. `BaseMarketplaceRule` уже предоставляет все необходимые хуки, `service.py` штатно обрабатывает внешние редиректы на целевой товар, а `parse_decimal_price` корректно разбирает испанский формат цен в евро.
- **Q: Почему поддерживаются `/es/es/` и `/es/en/` (и другие языки `/es/<lang>/`)?**
  A: Пользователи испанской витрины `zara.com/es` могут просматривать каталог как на испанском (`/es/es/`), так и на английском (`/es/en/`) или региональных языках Испании (`/es/ca/`, `/es/gl/`, `/es/eu/`). Проверка `segments[0] == "es"` и `segments[1] in _ZARA_ES_LANGS` покрывает испанскую витрину без открытия других стран (`/fr/fr/`, `/us/en/`).
- **Q: Почему `v1` сохраняется, а `v2` удаляется?**
  A: `v1` кодирует выбранный вариант/цвет товара, тогда как `v2` отражает категорию/навигационный путь, с которого пользователь перешёл на карточку. Сохранение `v1` (вместе с `color`, `size`, `talla`, `sku` и др.) удерживает нужный вариант в `product_identity`, а удаление `v2` делает канонический URL стабильным.
