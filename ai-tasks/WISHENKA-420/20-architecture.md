# WISHENKA-420: Поддержка ссылок на товары Zalando (`zalando.es`)

## Research

Применяются стандарты `lsr-python` (типизация, `pytest.mark.timeout`, структурированное логирование) и архитектурный паттерн задач WISHENKA-410–419 (`AmazonEsRule`, `AliExpressRule`, `TemuRule`, `MiraviaRule`, `ElCorteInglesRule`, `PcComponentesRule`, `MediaMarktRule`, `DecathlonRule`, `IkeaRule`, `ZaraRule`).

В [marketplaces.py](file:///home/src/wishenka/items/marketplaces.py#L108-L250) класс `BaseMarketplaceRule` предоставляет общие хелперы `exact_domain_match`, `allowed_hosts`, `_parse_allowed_url`, `_filter_variant_params` (возвращающий сохранённые ключи в порядке объявления `variant_keys`) и `_log_url_cleaned`, а также модуль содержит общий валидатор пути [`_parse_safe_path_url`](file:///home/src/wishenka/items/marketplaces.py#L646-L674). Модули `parser.py` и `service.py` обобщённо читают политики правила (`store_name_overrides_page`, `strict_pricing`, `requires_product_url`), поэтому поддержка `zalando.es` реализуется добавлением `ZalandoRule` в [wishenka/items/marketplaces.py](file:///home/src/wishenka/items/marketplaces.py) **без изменения** `parser.py`, `service.py`, `fetcher.py`, `rules_config.py`, `schemas.py`, `models.py` и правил других магазинов.

### Веб-исследование структуры URL и защиты `zalando.es`

По результатам открытого веб-поиска (без обхода anti-bot защиты и без прямых запросов к защищённым страницам):

1. **Основные типы товарных URL на `zalando.es` / `www.zalando.es`**:
   - **Стандартная товарная страница**:
     `https://www.zalando.es/<product-slug>-<sku>.html` (один сегмент пути после `/`), например:
     - `https://www.zalando.es/nike-sportswear-air-max-sneakers-bajos-ni112o0bt-a11.html`
     - `https://www.zalando.es/nike-sportswear-v5-rnr-sneaker-ni112p06s-c12.html`
     где:
     - `<product-slug>` — человекочитаемое название бренда и модели, разделённое дефисами;
     - `<sku>` (код модели/цвета) — алфавитно-цифровой идентификатор вида `<config>-<color>`, например `ni112o0bt-a11` или `ni112p06s-c12` (обычно 9 символов с цифрами, дефис, 3 символа цвета с цифрами);
     - суффикс `.html` завершает URL карточки товара.
   - **Короткие ссылки и ссылки «Поделиться» (`zln.do`)**:
     Официальный сокращатель ссылок Zalando — **`zln.do`** (`https://zln.do/<hash>`, например `https://zln.do/3tdbumj`), используемый в мобильном приложении, рассылках и кнопке «Поделиться». Ссылка выполняет HTTP-редирект (301/302) на целевую страницу товара `https://www.zalando.es/<slug>-<sku>.html`.
     - Внешние короткие ссылки `https://zln.do/...` обрабатываются штатно в `service.py` + `fetcher.py`: до редиректа `MarketplaceRegistry.get_rule` возвращает `None`, `fetcher` проходит безопасный HTTP-редирект до `www.zalando.es/...-<sku>.html`, после чего `service.py` определяет `store_name="Zalando"` по конечному URL и извлекает метаданные.
     - *Принятый риск*: живые редиректы `zln.do` (включая возможные промежуточные трекинговые домены или региональные параметры) не проверялись на живом трафике и фиксируются как риск Шага 7.
   - **Нетоварные и внеобластные страницы**:
     Корень `/`, страницы категорий и каталога без `-{sku}.html` (например, `/ropa-mujer/`, `/calzado-hombre/`, `/camisas-hombre-es.html`), поиск (`/catalogo/`), корзина/избранное/аккаунт (`/cart`, `/wishlist`), а также другие региональные домены (`zalando.de`, `zalando.fr`, `zalando.co.uk`, `zalando.it`) и поддомены (`m.zalando.es`, `static.ztat.net`).

2. **Цвет, размер, предложения и параметры запроса**:
   - В базовой структуре Zalando цвет обычно кодируется в суффиксе SKU пути (например, `-a11`, `-c12`), а размер или конкретное предложение (offer) при наличии могут передаваться в query-параметрах при шаринге или глубоких ссылках.
   - Для сохранения выбранного варианта (размер, цвет, предложение, SKU) в `ZalandoRule` используется allowlist `_ZALANDO_VARIANT_KEYS = ("size", "talla", "color", "colour", "variant", "sku", "offer", "offer_id")`.
   - Маркетинговые, партнёрские и навигационные параметры (`utm_*`, `gclid`, `fbclid`, `wmc`, `opc`, `rbtc`, `ref`, `src`, `from`, `q`, `sort`, `page`, `is_retargeting` и др.) и фрагменты (`#...`) удаляются при нормализации.
   - *Принятый риск*: точный набор query-параметров выбора размера/предложения в мобильных и веб-ссылках `zalando.es` на живой витрине не проверялся (возможные дополнительные ключи фиксируются как риск Шага 7).

3. **Защита от ботов и разметка**:
   - `zalando.es` может применять WAF / anti-bot защиту; обход anti-bot/CAPTCHA и браузерный рендеринг **не применяются**. При срабатывании защиты (`403`/`429`/`503` или challenge-сигнатуры) сервис штатно деградирует к ручному заполнению с сохранением `store_name="Zalando"` и нормализованной ссылки.
   - Живая HTTP-разметка `zalando.es` (JSON-LD `Product` / `Offer`, OpenGraph, порядок полей, возможные 200-OK challenge-страницы) не проверялась из-за ограничений среды и политики запрета обхода anti-bot; для офлайн-тестирования используются синтетические YAML-кассеты, а проверка реальных ответов магазина фиксируется как принятый риск для Шага 7.

### Базовые измерения на текущем коде (до изменений)

- В [wishenka/items/marketplaces.py](file:///home/src/wishenka/items/marketplaces.py#L1187-L1198) `_BUILTIN_RULES` содержит 10 правил (`AmazonEsRule`..`ZaraRule`); `ZalandoRule` отсутствует (`MarketplaceRegistry.get_rule("https://www.zalando.es/nike-sportswear-air-max-sneakers-bajos-ni112o0bt-a11.html")` возвращает `None`).
- Каталог `tests/cassettes/marketplaces/` содержит 30 кассет.
- Испанский формат цен (`12,34 €`, `1.234,56 €`, `1 234,56 €`, `€ 9,99`, `12,34 EUR`, `EUR 12,34`) уже поддерживается в `parse_decimal_price` и `normalize_currency` в `wishenka/items/parser.py`.

## Implementation Plan

1. **Шаг 3 (сначала — красные тесты и синтетические кассеты)**:
   - Создать синтетические кассеты `tests/cassettes/marketplaces/zalando_product.yaml` (200 OK, OG + JSON-LD `Product` с ценой в `EUR`, без сигнатур из `CHALLENGE_SIGNATURES`) и `tests/cassettes/marketplaces/zalando_antibot.yaml` (403 Forbidden).
   - Создать `tests/test_zalando_support.py` с пер-хостовым офлайн-стабом DNS (`_offline_dns`), сбросом реестра (`_reset_registry`) и `pytestmark = pytest.mark.timeout(15)`.
2. **Шаг 4 (реализация до зелёных тестов)**:
   - Добавить `ZalandoRule` в [wishenka/items/marketplaces.py](file:///home/src/wishenka/items/marketplaces.py), зарегистрировать в `_BUILTIN_RULES` (после `ZaraRule`) и экспортировать в `__all__`.
   - Не изменять `parser.py`, `service.py`, `fetcher.py`, `rules_config.py`, `schemas.py`, `models.py` и правила других магазинов.
3. **Шаги 5–8**:
   - Очистка кода и статический анализ (`make check`), проверка наблюдаемости (`marketplace_url_cleaned`, `marketplace_rule_matched`, `strict_price_dropped`), фиксация остаточных рисков в `60-tech-debt.md` (проверка живой разметки `zalando.es`, параметров размера/предложения и редиректов `zln.do` без обхода anti-bot), обновление `doc/dev/items.md`.

**Mandatory — Failing Repro (next Step 3):**
- **Где**: `tests/test_zalando_support.py` + синтетические кассеты `tests/cassettes/marketplaces/zalando_product.yaml` и `tests/cassettes/marketplaces/zalando_antibot.yaml`.
- **Как форсируется падение без внешних зависимостей**: пер-хостовый DNS-стаб (`wishenka.items.fetcher.resolve_and_validate_host` возвращает `["8.8.8.8"]` только для разрешённых тестовых хостов, литеральные IP идут в реальный `resolve_and_validate_host` для проверки SSRF) + `offline_replay_route` / `cassette_replay_routes`.
- **Что проверяет красный тест (до реализации `ZalandoRule`)**:
  1. **Хосты и область**: `MarketplaceRegistry.get_rule` для `zalando.es` и `www.zalando.es` не `None`, `store_name == "Zalando"` (`derive_store_name` и `parser.derive_store_name`); out-of-scope guard для `m.zalando.es`, `zalando.de`, `zalando.fr`, `zalando.co.uk`, `www.www.zalando.es`, `zalando.es.evil.example`, `static.ztat.net` (зелёный до и после).
  2. **Распознавание товарных ссылок и `clean_url`**: товарные ссылки `/<slug>-<sku>.html` (например, `/nike-sportswear-air-max-sneakers-bajos-ni112o0bt-a11.html`, `/ni112p06s-c12.html`); нормализация к `https://www.zalando.es/<slug>-<sku>.html` с сохранением идентификатора товара (`zalando:<sku>`) и разрешённых параметров варианта (`size`, `talla`, `color`, `colour`, `variant`, `sku`, `offer`, `offer_id`) в каноническом порядке `_ZALANDO_VARIANT_KEYS`; удаление трекинга (`utm_*`, `gclid`, `fbclid`, `wmc`, `opc`, `rbtc`, `ref`, `src`, `from`, `q`, `sort`, `page`) и фрагментов; идемпотентность; логирование `marketplace_url_cleaned` с `url_domain="zalando"`.
  3. **Нетоварные и небезопасные ссылки**: `/`, `/ropa-mujer/`, `/camisas-hombre-es.html`, `/solo-slug.html`, `/cart`, `/wishlist/123`, многосегментные пути `/es/ropa/item-ni112o0bt-a11.html`, `..`, `%00`, кривой порт, userinfo -> `product_identity is None`, `service` деградирует с `fallback_reason="not_a_product_link"` без обращения к сети.
  4. **Строгое извлечение цен и испанский формат (`strict_pricing=True`)**: `79,95 €`, `1.234,56 €`, `1 234,56 €`, `€ 9,99`, `79,95 EUR`, `EUR 79,95` -> корректный `float`/`int` + `EUR`; цена без валюты, `"$79.95"`, `AggregateOffer` с разными ценами, список разных `Offer` -> `price is None` и `currency is None`; `og:site_name` не перезаписывает `"Zalando"`.
  5. **Редиректы, SSRF и anti-bot**: редирект с короткой внешней ссылки (`zln.do/...`) или того же товара (с/без трекинга) успешен; редирект на главную, категорию, другой товар (`ni112p06s-c12` vs `ni112o0bt-a11`) или `m.zalando.es` -> `redirected_off_product`; редирект на `http://127.0.0.1/` -> `ssrf_blocked`; кассета `zalando_antibot` (403) и 200 OK с общей сигнатурой -> `anti_bot_challenge` с `store_name="Zalando"`; кассета `zalando_product` -> `is_fallback=False`, `currency="EUR"`, `store_name="Zalando"`.
  6. **Совместимость**: все существующие маркетплейсы и `_BUILTIN_RULES` работают без регрессий; `test_marketplace_cassettes.py --verify` проходит.
- **Последовательность**: исследование (Шаг 2) → красные тесты и кассеты (Шаг 3) → реализация `ZalandoRule` до зелёного состояния (Шаг 4).

## Architecture

### Схема взаимодействия модулей

```mermaid
flowchart LR
  UI["Wish Form / API"] --> SVC["service.ItemPreviewService"]
  SVC -->|"clean_url / get_rule"| REG["marketplaces.MarketplaceRegistry"]
  REG -->|"builtin rules (always-on)"| ZAL["ZalandoRule (NEW)"]
  REG -->|"builtin rules"| OTHER["AmazonEs / AliExpress / Temu / Miravia / ElCorteIngles / PcComponentes / MediaMarkt / Decathlon / IKEA / Zara"]
  REG -->|"snapshot rules"| SNAP["Ozon / WB / YM / Avito / Megamarket"]
  ZAL -->|"base helpers + _parse_safe_path_url"| BASE["BaseMarketplaceRule"]
  SVC -->|"requires_product_url: product_identity"| ZAL
  SVC -->|"SSRF-safe HTTP fetch (incl. zln.do redirects)"| FET["fetcher"]
  SVC -->|"challenge check (403/429/503 + existing signatures)"| SIG["CHALLENGE_SIGNATURES"]
  SVC -->|"extract metadata"| PAR["parser.HtmlMetadataExtractor"]
  PAR -->|"strict_pricing & store_name_overrides_page"| ZAL
  PAR -->|"JSON-LD -> OG -> Microdata -> HTML"| CASC["parse_decimal_price / explicit_currency"]
```

### Модули и ответственность

| Модуль | Статус | Ответственность |
| ------ | ------ | --------------- |
| [wishenka/items/marketplaces.py](file:///home/src/wishenka/items/marketplaces.py) | **Изменяется** | Новый класс `ZalandoRule`, константы `_ZALANDO_*`, регистрация в `_BUILTIN_RULES`, экспорт в `__all__`. Переиспользует хелперы `BaseMarketplaceRule` и `_parse_safe_path_url`. |
| `wishenka/items/parser.py` | **Не изменяется** | Обобщённо читает `strict_pricing` и `store_name_overrides_page`; уже поддерживает испанский формат цен и `EUR`. |
| `wishenka/items/service.py` | **Не изменяется** | Обобщённо читает `requires_product_url` и `product_identity` до и после редиректов; обрабатывает `403/429/503` и `CHALLENGE_SIGNATURES`; пропускает безопасные внешние редиректы (включая короткие ссылки `zln.do`). |
| `fetcher.py`, `ssrf.py`, `rules_config.py`, `schemas.py`, `models.py` | **Не изменяются** | Действуют существующие SSRF-проверки, таймауты, лимиты размера и кэширование. |
| `tests/test_zalando_support.py`, `tests/cassettes/marketplaces/zalando_{product,antibot}.yaml` | **Новые (Шаг 3)** | Офлайн-тесты и синтетические кассеты (всего кассет в каталоге: 30 → 32). |

### Детальный дизайн `ZalandoRule`

`ZalandoRule` наследует `BaseMarketplaceRule`:

- **Атрибуты политики**:
  - `domains = ("zalando.es",)`
  - `store_name = "Zalando"`
  - `store_icon_url = None`
  - `store_name_overrides_page = True`
  - `strict_pricing = True`
  - `requires_product_url = True`
  - `exact_domain_match = True`
  - `allowed_hosts = _ZALANDO_HOSTS = frozenset({"zalando.es", "www.zalando.es"})`
- **Идентификация и валидация пути (`_identify(url)`)**:
  - Вызывает `_parse_safe_path_url(self, url)` (проверяет длину `<= 4096`, допустимые ASCII-символы, `_parse_allowed_url`, `http`/`https`, отсутствие порта/params/userinfo, непустые сегменты без `..`/`.`/`\`/`%2e`).
  - Проверяет формат товарного пути `zalando.es`:
    - `not trailing_slash and len(segments) == 1`;
    - сегмент `segments[0]` соответствует `_ZALANDO_PRODUCT_RE = re.compile(r"(?:[A-Za-z0-9_.~%-]+-)?(?P<id>(?=[A-Za-z0-9]*[0-9])[A-Za-z0-9]{6,12}-(?=[A-Za-z0-9]*[0-9])[A-Za-z0-9]{2,4})\.html")` → `pid = f"zalando:{match.group('id').lower()}"`.
    - Наличие цифр в обеих частях `id` отсекает обычные текстовые `.html`-страницы (например, `camisas-hombre-es.html`).
  - Нормализует путь: `normalized_path = f"/{segments[0]}"`.
  - Возвращает `(pid, normalized_path, parse_qsl(query_str, keep_blank_values=True))` или `None`.
- **Фильтрация параметров вариантов (`_filter_variants(query)`)**:
  - Использует `self._filter_variant_params(query, variant_keys=_ZALANDO_VARIANT_KEYS, value_validator=_ZALANDO_VARIANT_VAL_RE.fullmatch, dedup_as_removed=True)`, где:
    - `_ZALANDO_VARIANT_KEYS = ("size", "talla", "color", "colour", "variant", "sku", "offer", "offer_id")` (в нижнем регистре; `_filter_variant_params` возвращает сохранённые параметры в порядке объявления `_ZALANDO_VARIANT_KEYS`);
    - `_ZALANDO_VARIANT_VAL_RE = re.compile(r"[A-Za-z0-9_. -]{1,64}")`.
- **Очистка URL (`clean_url`)**:
  - Если `_identify(url)` вернул `None`: делегирует `super().clean_url(url)`.
  - Если `_identify(url)` успешен: собирает `urlunsplit(("https", "www.zalando.es", normalized_path, urlencode(kept), ""))` и вызывает `self._log_url_cleaned(removed, url_domain="zalando")`.
- **Идентичность товара (`product_identity`)**:
  - Возвращает `f"{pid}?{urlencode(kept)}"` при наличии сохранённых параметров варианта, иначе `pid`.

### Принятые решения и риски

1. **Ограничение области доменом `zalando.es` / `www.zalando.es`**: поддомены (`m.zalando.es`, `static.ztat.net`) и другие региональные домены (`zalando.de`, `zalando.fr`, `zalando.co.uk`) исключены через `exact_domain_match=True` и `allowed_hosts`, что соответствует границам задачи.
2. **Короткие ссылки (`zln.do`)**: обрабатываются штатно как внешние редиректы в `service.py` + `fetcher.py` без добавления отдельного домена коротких ссылок в `ZalandoRule`. *Принятый риск*: реальные редиректы `zln.do` (включая возможные промежуточные трекеры) не проверялись на живом трафике (риск Шага 7).
3. **Параметры вариантов (`size`, `talla`, `color`, `offer`, `offer_id`)**: на витрине Zalando цвет обычно входит в код SKU в пути (`-a11`), а размер/предложение могут передаваться параметрами запроса; allowlist `_ZALANDO_VARIANT_KEYS` сохраняет эти параметры и отсекает трекинг (`utm_*`, `wmc`, `opc`, `rbtc` и т.д.). *Принятый риск*: возможные дополнительные query-ключи вариантов на живом сайте фиксируются к проверке на Шаге 7.
4. **Синтетические кассеты вместо живых запросов**: из-за возможной WAF/anti-bot защиты и запрета на обход CAPTCHA/anti-bot тесты используют синтетические кассеты. Проверка реальной HTML-разметки, формата JSON-LD/OG и возможных 200-OK challenge-страниц выносится в остаточный риск на Шаге 7.

## Q&A

- **Q: Требуется ли изменение `parser.py` или `service.py`?**
  A: Нет. `BaseMarketplaceRule` уже предоставляет все необходимые хуки, `service.py` штатно обрабатывает внешние редиректы (`zln.do` → `www.zalando.es`), а `parse_decimal_price` корректно разбирает испанский формат цен в евро.
- **Q: Как отличаем товарный URL `zalando.es` от обычных `.html`-страниц?**
  A: Товарные URL имеют один сегмент пути и заканчиваются кодом `<config>-<color>.html`, где обе части идентификатора содержат цифры (например, `ni112o0bt-a11`). Обычные текстовые страницы без такого SKU (например, `camisas-hombre-es.html` или `ropa-mujer/`) отклоняются.
- **Q: Как учитываются цвет, размер и цена выбранного предложения?**
  A: Цвет является частью SKU в пути (`zalando:<sku>`), параметры `size`/`talla`/`color`/`offer`/`offer_id` сохраняются в `clean_url` и `product_identity`, а `strict_pricing=True` гарантирует извлечение только однозначной цены выбранного предложения в `EUR`.
