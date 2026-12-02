# WISHENKA-425: Поддержка ссылок на товары Carrefour (`carrefour.es`)

## Research

Применяются стандарты `lsr-python` (типизация, `pytest.mark.timeout`, структурированное логирование) и архитектурный паттерн задач WISHENKA-410–424 (`AmazonEsRule`..`AppleRule`).

В [marketplaces.py](file:///home/src/wishenka/items/marketplaces.py#L108-L250) класс `BaseMarketplaceRule` предоставляет общие хелперы `exact_domain_match`, `allowed_hosts`, `_parse_allowed_url`, `_filter_variant_params` (возвращающий сохранённые ключи в порядке объявления `variant_keys`) и `_log_url_cleaned`, а также модуль содержит общий валидатор пути [`_parse_safe_path_url`](file:///home/src/wishenka/items/marketplaces.py#L646-L674). Модули [parser.py](file:///home/src/wishenka/items/parser.py) и [service.py](file:///home/src/wishenka/items/service.py) обобщённо читают политики правила (`store_name_overrides_page`, `strict_pricing`, `requires_product_url`), поэтому поддержка `carrefour.es` реализуется добавлением `CarrefourRule` в [wishenka/items/marketplaces.py](file:///home/src/wishenka/items/marketplaces.py) **без изменения** `parser.py`, `service.py`, `fetcher.py`, `ssrf.py`, `rules_config.py`, `schemas.py`, `models.py` и правил других магазинов.

### Веб-исследование структуры URL и особенностей `carrefour.es`

По результатам открытого веб-поиска (без обхода anti-bot защиты и без прямых запросов к защищённым страницам):

1. **Основные типы товарных URL на `carrefour.es` / `www.carrefour.es`**:
   - **Карточки товаров основного каталога, маркетплейса и супермаркета (`.../<id>/p`)**:
     Товарные страницы на `carrefour.es` (включая раздел `/supermercado/`, категории вроде `/bodega/`, `/electrodomesticos/` и карточки сторонних продавцов маркетплейса, работающего на базе Mirakl) оканчиваются терминальным сегментом `/p` и содержат идентификатор товара непосредственно перед `/p`:
     - `https://www.carrefour.es/<category-or-slug>/R-<id>/p` (например, `/bodega/aperol-licores/R-VC4AECOMM-432352b/p`, `/supermercado/aceite-de-oliva/R-521004268/p`);
     - `https://www.carrefour.es/<slug>/VC4A-<id>/p` (или `VC4A...` без префикса `R-`);
     - `https://www.carrefour.es/<slug>/<id>/p` (числовой или буквенно-цифровой SKU с цифрой, например `/supermercado/producto-ejemplo/521004268/p`).
   - **Короткие ссылки и внешние редиректы**:
     Короткие ссылки из мобильного приложения, поиска и рассылок с переадресацией на `www.carrefour.es/.../p` обрабатываются штатно в `service.py` + `fetcher.py`: до редиректа `MarketplaceRegistry.get_rule` возвращает `None` (для внешнего домена), `fetcher` проходит SSRF-безопасные HTTP-редиректы до `www.carrefour.es/.../p`, после чего `service.py` определяет `store_name="Carrefour"` по конечному URL и извлекает метаданные.
     - *Принятый риск*: точные домены коротких ссылок и цепочки живых редиректов не проверялись на живом трафике и фиксируются как риск для Шага 7.
   - **Нетоварные и внеобластные страницы**:
     Корень `/`, категории без `/p` (`/supermercado`, `/electrodomesticos`, `/bodega`, `/ofertas`, `/folletos`), служебные разделы (`/carrito`, `/checkout`, `/mi-cuenta`, `/login`, `/registro`, `/buscar`, `/tiendas`, `/club-carrefour`), короткие пути `/p` или `/<category>/p` без `<slug>` и `<id>`, а также поддомены (`viajes.carrefour.es`, `pass.carrefour.es`, `serviciosfinancieros.carrefour.es`, `www.www.carrefour.es`, `carrefour.es.evil.example`).

2. **Собственные предложения Carrefour (1P) и предложения маркетплейса (3P), параметры вариантов и трекинг**:
   - На `carrefour.es` представлены как собственные товары Carrefour (1P), так и предложения сторонних продавцов маркетплейса (3P). В обоих случаях карточка товара имеет структуру `.../<id>/p`, при этом для выбора продавца/предложения или варианта товара могут использоваться query-параметры (`offer`, `offer_id`, `seller`, `seller_id`, `variant`, `sku`, `sku_id`, `color`, `colour`, `size`, `talla`, `capacity`). Для их сохранения при нормализации используется allowlist `_CARREFOUR_VARIANT_KEYS`.
   - Маркетинговые, партнёрские и навигационные параметры (`utm_*`, `gclid`, `fbclid`, `msclkid`, `ic_source`, `ic_medium`, `ic_campaign`, `ref`, `src`, `q`, `sort`, `page` и др.) и фрагменты (`#...`) удаляются при нормализации.
   - *Принятый риск*: точный перечень query-параметров выбора 3P-предложения на живом сайте `carrefour.es` не проверялся и фиксируется как риск для Шага 7.

3. **Защита от ботов и разметка**:
   - `carrefour.es` может применять WAF / anti-bot защиту (Cloudflare / Akamai и др.); обход anti-bot/CAPTCHA и браузерный рендеринг **не применяются**. При срабатывании защиты (`403`/`429`/`503` или `CHALLENGE_SIGNATURES`) сервис штатно деградирует к ручному заполнению с сохранением `store_name="Carrefour"` и нормализованной ссылки.
   - Живая HTTP-разметка `carrefour.es` (JSON-LD `Product` / `Offer`, OpenGraph, Microdata, 1P vs 3P структура и возможные 200-OK challenge-страницы) не проверялась из-за ограничений среды и политики запрета обхода anti-bot; для офлайн-тестирования используются синтетические YAML-кассеты, а проверка реальных ответов магазина выносится в остаточный риск на Шаге 7.

### Базовые измерения на текущем коде (до изменений)

- В [wishenka/items/marketplaces.py](file:///home/src/wishenka/items/marketplaces.py#L1469-L1483) `_BUILTIN_RULES` содержит 13 правил (`AmazonEsRule`..`AppleRule`); `CarrefourRule` отсутствует (`MarketplaceRegistry.get_rule("https://www.carrefour.es/bodega/aperol-licores/R-VC4AECOMM-432352b/p")` возвращает `None`).
- Каталог `tests/cassettes/marketplaces/` содержит 36 кассет.
- Испанский формат цен (`29,99 €`, `1.299,00 €`, `1 299,00 €`, `€ 29,99`, `29,99 EUR`, `EUR 29,99`) уже поддерживается в `parse_decimal_price` и `normalize_currency` в `wishenka/items/parser.py`.

## Implementation Plan

1. **Шаг 3 (сначала — красные тесты и синтетические кассеты)**:
   - Создать синтетические кассеты:
     - `tests/cassettes/marketplaces/carrefour_product_1p.yaml` (200 OK, собственное предложение Carrefour: OG + JSON-LD `Product` / `Offer` с испанской ценой в `EUR`, без сигнатур из `CHALLENGE_SIGNATURES`);
     - `tests/cassettes/marketplaces/carrefour_product_3p.yaml` (200 OK, предложение стороннего продавца маркетплейса Carrefour: OG + JSON-LD `Product` / `Offer` с указанием стороннего продавца и ценой в `EUR`, проверяет сохранение `store_name="Carrefour"` и корректной цены);
     - `tests/cassettes/marketplaces/carrefour_antibot.yaml` (403 Forbidden).
   - Создать `tests/test_carrefour_support.py` с пер-хостовым офлайн-стабом DNS (`_offline_dns`), сбросом реестра (`_reset_registry`) и `pytestmark = pytest.mark.timeout(15)`.
2. **Шаг 4 (реализация до зелёных тестов)**:
   - Добавить `CarrefourRule` в [wishenka/items/marketplaces.py](file:///home/src/wishenka/items/marketplaces.py), зарегистрировать в `_BUILTIN_RULES` (после `AppleRule`) и экспортировать в `__all__`.
   - Не изменять `parser.py`, `service.py`, `fetcher.py`, `ssrf.py`, `rules_config.py`, `schemas.py`, `models.py` и правила других магазинов.
3. **Шаги 5–8**:
   - Очистка кода и статический анализ (`make check`), проверка наблюдаемости (`marketplace_url_cleaned`, `marketplace_rule_matched`, `strict_price_dropped`), фиксация остаточных рисков в `60-tech-debt.md` (проверка живой разметки `carrefour.es` для 1P/3P, query-параметров предложений и коротких ссылок без обхода anti-bot), обновление `doc/dev/items.md`.

**Mandatory — Failing Repro (next Step 3):**
- **Где**: `tests/test_carrefour_support.py` + синтетические кассеты `tests/cassettes/marketplaces/carrefour_{product_1p,product_3p,antibot}.yaml`.
- **Как форсируется падение без внешних зависимостей**: пер-хостовый DNS-стаб (`wishenka.items.fetcher.resolve_and_validate_host` возвращает `["8.8.8.8"]` только для разрешённых тестовых хостов, литеральные IP идут в реальный `resolve_and_validate_host` для проверки SSRF) + `offline_replay_route` / `cassette_replay_routes`.
- **Что проверяет красный тест (до реализации `CarrefourRule`)**:
  1. **Хосты и область**: `MarketplaceRegistry.get_rule` для `carrefour.es` и `www.carrefour.es` не `None`, `store_name == "Carrefour"` (`derive_store_name` и `parser.derive_store_name`); out-of-scope guard для `viajes.carrefour.es`, `pass.carrefour.es`, `www.www.carrefour.es`, `carrefour.es.evil.example`.
  2. **Распознавание товарных ссылок и `clean_url`**:
     - ссылки `/<slug>/R-<id>/p`, `/<category>/<slug>/R-VC4AECOMM-432352b/p`, `/supermercado/<slug>/R-521004268/p`, `/<slug>/VC4A-<id>/p`, `/<slug>/<numeric-id>/p`, а также варианты со слешем `/p/` и верхним регистром `/P`;
     - нормализация к `https://www.carrefour.es/.../p` с сохранением идентификатора товара и allowlist-параметров вариантов/предложения (`_CARREFOUR_VARIANT_KEYS`) в каноническом порядке;
     - удаление трекинга (`utm_*`, `gclid`, `fbclid`, `ic_source`, `ic_medium`, `ic_campaign`, `ref`, `src`, `q`, `sort`, `page`) и фрагментов; идемпотентность; логирование `marketplace_url_cleaned` с `url_domain="carrefour"`.
  3. **Нетоварные и небезопасные ссылки**: `/`, `/supermercado`, `/electrodomesticos`, `/p`, `/electrodomesticos/p`, `/supermercado/aceite/p`, `/carrito/item/R-12345/p`, `..`, `%00`, кривой порт, userinfo -> `product_identity is None`, `service` деградирует с `fallback_reason="not_a_product_link"` без обращения к сети.
  4. **Строгое извлечение цен и испанский формат (`strict_pricing=True`)**: `29,99 €`, `1.299,00 €`, `1 299,00 €`, `€ 29,99`, `29,99 EUR`, `EUR 29,99` -> корректный `float`/`int` + `EUR`; цена без валюты, `"$29.99"`, `AggregateOffer` с разными ценами, список разных `Offer` -> `price is None` и `currency is None`; `og:site_name` или имя 3P-продавца не перезаписывает `"Carrefour"`.
  5. **1P/3P кассеты, редиректы, SSRF и anti-bot**:
     - кассеты `carrefour_product_1p` и `carrefour_product_3p` -> `is_fallback=False`, `currency="EUR"`, `store_name="Carrefour"`;
     - редирект с короткой внешней ссылки или того же товара (с/без трекинга) на `www.carrefour.es/.../p` успешен; редирект на главную, категорию, другой товар или поддомен (`viajes.carrefour.es`) -> `redirected_off_product`; редирект на `http://127.0.0.1/` -> `ssrf_blocked`;
     - кассета `carrefour_antibot` (403) и 200 OK с общей challenge-сигнатурой -> `anti_bot_challenge` с `store_name="Carrefour"` и сохранённой ссылкой для ручного заполнения.
  6. **Совместимость**: все существующие маркетплейсы и `_BUILTIN_RULES` работают без регрессий; `test_marketplace_cassettes.py --verify` проходит.
- **Последовательность**: исследование (Шаг 2) → красные тесты и кассеты (Шаг 3) → реализация `CarrefourRule` до зелёного состояния (Шаг 4).

## Architecture

### Схема взаимодействия модулей

```mermaid
flowchart LR
  UI["Wish Form / API"] --> SVC["service.ItemPreviewService"]
  SVC -->|"clean_url / get_rule"| REG["marketplaces.MarketplaceRegistry"]
  REG -->|"builtin rules (always-on)"| CRF["CarrefourRule (NEW)"]
  REG -->|"builtin rules"| OTHER["AmazonEs / AliExpress / Temu / Miravia / ElCorteIngles / PcComponentes / MediaMarkt / Decathlon / IKEA / Zara / Zalando / LEGO / Apple"]
  REG -->|"snapshot rules"| SNAP["Ozon / WB / YM / Avito / Megamarket"]
  CRF -->|"base helpers + _parse_safe_path_url"| BASE["BaseMarketplaceRule"]
  SVC -->|"requires_product_url: product_identity"| CRF
  SVC -->|"SSRF-safe HTTP fetch (incl. short-link redirects)"| FET["fetcher"]
  SVC -->|"challenge check (403/429/503 + existing signatures)"| SIG["CHALLENGE_SIGNATURES"]
  SVC -->|"extract metadata"| PAR["parser.HtmlMetadataExtractor"]
  PAR -->|"strict_pricing & store_name_overrides_page"| CRF
  PAR -->|"JSON-LD (1P/3P Offer) -> OG -> Microdata -> HTML"| CASC["parse_decimal_price / explicit_currency"]
```

### Модули и ответственность

| Модуль | Статус | Ответственность |
| ------ | ------ | --------------- |
| [wishenka/items/marketplaces.py](file:///home/src/wishenka/items/marketplaces.py) | **Изменяется** | Новый класс `CarrefourRule`, константы `_CARREFOUR_*`, регистрация в `_BUILTIN_RULES`, экспорт в `__all__`. Переиспользует хелперы `BaseMarketplaceRule` и `_parse_safe_path_url`. |
| `wishenka/items/parser.py` | **Не изменяется** | Обобщённо читает `strict_pricing` и `store_name_overrides_page`; извлекает 1P и 3P `Offer` из JSON-LD/OG/Microdata/HTML; уже поддерживает испанский формат цен и `EUR`. |
| `wishenka/items/service.py` | **Не изменяется** | Обобщённо читает `requires_product_url` и `product_identity` до и после редиректов; обрабатывает `403/429/503` и `CHALLENGE_SIGNATURES`; пропускает безопасные внешние редиректы (включая короткие ссылки). |
| `fetcher.py`, `ssrf.py`, `rules_config.py`, `schemas.py`, `models.py` | **Не изменяются** | Действуют существующие SSRF-проверки, таймауты, лимиты размера и кэширование по нормализованному URL. |
| `tests/test_carrefour_support.py`, `tests/cassettes/marketplaces/carrefour_{product_1p,product_3p,antibot}.yaml` | **Новые (Шаг 3)** | Офлайн-тесты и синтетические кассеты (всего кассет в каталоге: 36 → 39). |

### Детальный дизайн `CarrefourRule`

`CarrefourRule` наследует `BaseMarketplaceRule`:

- **Атрибуты политики**:
  - `domains = ("carrefour.es",)`
  - `store_name = "Carrefour"`
  - `store_icon_url = None`
  - `store_name_overrides_page = True`
  - `strict_pricing = True`
  - `requires_product_url = True`
  - `exact_domain_match = True`
  - `allowed_hosts = _CARREFOUR_HOSTS = frozenset({"carrefour.es", "www.carrefour.es"})`
- **Идентификация и валидация пути (`_identify(url)`)**:
  - Вызывает `_parse_safe_path_url(self, url)` (проверяет длину `<= 4096`, допустимые ASCII-символы, `_parse_allowed_url`, `http`/`https`, отсутствие порта/params/userinfo, непустые сегменты без `..`/`.`/`\`/`%2e`).
  - Требует `len(segments) >= 3` и `segments[-1].lower() == "p"`, а также отсутствие нетоварного префикса (`segments[0].lower() not in _CARREFOUR_NON_PRODUCT_PREFIXES`).
  - Проверяет `segments[-3]` по `_CARREFOUR_SLUG_RE = re.compile(r"[A-Za-z0-9._~%,-]{1,160}")` (и промежуточные сегменты пути при `len(segments) > 3`).
  - Проверяет `segments[-2]` как идентификатор товара:
    - `_CARREFOUR_R_ID_RE = re.compile(r"R-[A-Za-z0-9_-]{3,64}", re.IGNORECASE)` (покрывает `R-<id>` и `R-VC4AECOMM-<id>`);
    - `_CARREFOUR_VC4A_ID_RE = re.compile(r"VC4A[A-Za-z0-9_-]{1,64}", re.IGNORECASE)` (покрывает `VC4A-<id>`);
    - `_CARREFOUR_NUM_ID_RE = re.compile(r"(?=[A-Za-z0-9_-]*[0-9])[A-Za-z0-9_-]{5,32}")` (покрывает числовые и смешанные SKU в `/<slug>/<id>/p`).
  - Формирует `pid = f"carrefour:{raw_id.lower()}"` и канонический путь `normalized_path = "/" + "/".join(segments[:-1]) + "/p"`.
  - Возвращает `(pid, normalized_path, parse_qsl(query_str, keep_blank_values=True))` или `None`.
- **Фильтрация параметров вариантов (`_filter_variants(query)`)**:
  - Использует `self._filter_variant_params(query, variant_keys=_CARREFOUR_VARIANT_KEYS, value_validator=_CARREFOUR_VARIANT_VAL_RE.fullmatch, dedup_as_removed=True)`, где:
    - `_CARREFOUR_VARIANT_KEYS = ("offer", "offer_id", "seller", "seller_id", "variant", "sku", "sku_id", "color", "colour", "size", "talla", "capacity")`;
    - `_CARREFOUR_VARIANT_VAL_RE = re.compile(r"[A-Za-z0-9_.-]{1,64}")`.
- **Очистка URL (`clean_url`)**:
  - Если `_identify(url)` вернул `None`: делегирует `super().clean_url(url)`.
  - Если `_identify(url)` успешен: собирает `urlunsplit(("https", "www.carrefour.es", normalized_path, urlencode(kept), ""))` и вызывает `self._log_url_cleaned(removed, url_domain="carrefour")`.
- **Идентичность товара (`product_identity`)**:
  - Возвращает `f"{pid}?{urlencode(kept)}"` при наличии сохранённых параметров варианта/предложения, иначе `pid`.

### Принятые решения и риски

1. **Ограничение области доменом `carrefour.es` / `www.carrefour.es`**: поддомены (`viajes.carrefour.es`, `pass.carrefour.es`, `serviciosfinancieros.carrefour.es`) исключены через `exact_domain_match=True` и `allowed_hosts`, что соответствует границам задачи.
2. **Единая обработка 1P и 3P предложений**: оба типа предложений на `carrefour.es` используют структуру `.../<id>/p` (включая `R-...`, `R-VC4AECOMM-...`, `VC4A-...` и числовые SKU) и каскад извлечения метаданных в `parser.py`. `store_name_overrides_page=True` гарантирует `store_name="Carrefour"` даже при наличии имени стороннего продавца в разметке, а `strict_pricing=True` отбрасывает неоднозначные мульти-офферы.
3. **Короткие ссылки и внешние редиректы**: обрабатываются штатно как внешние редиректы в `service.py` + `fetcher.py` без добавления сторонних доменов в `CarrefourRule`. *Принятый риск*: реальные домены коротких ссылок и цепочки редиректов не проверялись на живом трафике (риск Шага 7).
4. **Синтетические кассеты вместо живых запросов**: из-за возможной WAF/anti-bot защиты и запрета на обход CAPTCHA/anti-bot тесты используют синтетические кассеты. Проверка реальной HTML-разметки 1P/3P карточек и возможных 200-OK challenge-страниц выносится в остаточный риск на Шаге 7.

## Q&A

- **Q: Требуется ли изменение `parser.py` или `service.py`?**
  A: Нет. `BaseMarketplaceRule` уже предоставляет все необходимые хуки, `service.py` штатно обрабатывает внешние редиректы и anti-bot деградацию, а `parse_decimal_price` корректно разбирает испанский формат цен в евро.
- **Q: Как отличаем товарный URL `carrefour.es` от категорий и служебных страниц?**
  A: Товарные URL обязаны иметь не менее 3 сегментов пути, не начинаться с нетоварного префикса (`/carrito`, `/checkout`, `/mi-cuenta` и т.п.), оканчиваться на `/p` и содержать перед `/p` валидный идентификатор (`R-...`, `VC4A...` или SKU с цифрой длиной от 5 символов).
- **Q: Как поддерживаются одновременно собственные товары Carrefour и сторонние продавцы маркетплейса?**
  A: Распознавание пути покрывает как каталожные ID (`R-<id>`, числовые SKU), так и маркетплейс-префиксы (`R-VC4AECOMM-...`, `VC4A-...`), allowlist `_CARREFOUR_VARIANT_KEYS` сохраняет параметры выбранного предложения (`offer`, `offer_id`, `seller`, `seller_id`), `store_name_overrides_page=True` сохраняет магазин `"Carrefour"`, а `strict_pricing=True` защищает от неоднозначных цен при нескольких предложениях.
