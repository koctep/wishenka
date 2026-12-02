# WISHENKA-423: Поддержка ссылок на товары LEGO (`lego.com/es-es`)

## Research

Применяются стандарты `lsr-python` (типизация, `pytest.mark.timeout`, структурированное логирование) и архитектурный паттерн задач WISHENKA-410–420 (`AmazonEsRule`, `AliExpressRule`, `TemuRule`, `MiraviaRule`, `ElCorteInglesRule`, `PcComponentesRule`, `MediaMarktRule`, `DecathlonRule`, `IkeaRule`, `ZaraRule`, `ZalandoRule`).

В [marketplaces.py](file:///home/src/wishenka/items/marketplaces.py#L108-L250) класс `BaseMarketplaceRule` предоставляет общие хелперы `exact_domain_match`, `allowed_hosts`, `_parse_allowed_url`, `_filter_variant_params` (возвращающий сохранённые ключи в порядке объявления `variant_keys`) и `_log_url_cleaned`, а также модуль содержит общий валидатор пути [`_parse_safe_path_url`](file:///home/src/wishenka/items/marketplaces.py#L646-L674). Модули `parser.py` и `service.py` обобщённо читают политики правила (`store_name_overrides_page`, `strict_pricing`, `requires_product_url`), поэтому поддержка `lego.com/es-es` реализуется добавлением `LegoRule` в [wishenka/items/marketplaces.py](file:///home/src/wishenka/items/marketplaces.py) **без изменения** `parser.py`, `service.py`, `fetcher.py`, `rules_config.py`, `schemas.py`, `models.py` и правил других магазинов.

### Веб-исследование структуры URL и защиты `lego.com/es-es`

По результатам открытого веб-поиска (без обхода anti-bot защиты и без прямых запросов к защищённым страницам):

1. **Основные типы товарных URL на `lego.com/es-es` / `www.lego.com/es-es`**:
   - **Стандартная товарная страница**:
     `https://www.lego.com/es-es/product/<product-slug>-<set-number>` (три сегмента пути: `es-es`, `product`, `<slug>-<set-number>`), например:
     - `https://www.lego.com/es-es/product/t-rex-skull-76964`
     - `https://www.lego.com/es-es/product/the-lord-of-the-rings-rivendell-10316`
     - `https://www.lego.com/es-es/product/millennium-falcon-75192`
     - `https://www.lego.com/es-es/product/house-of-the-world-4-40599`
     где:
     - `es-es` — обязательный префикс испанской витрины LEGO;
     - `product` — сегмент карточки товара;
     - `<product-slug>` — человекочитаемое название набора в URL, разделённое дефисами (необязательный префикс);
     - `<set-number>` — номер набора LEGO (в современных наборах 4–7 цифр, например `10316`, `75192`, `40599`, или алфавитно-цифровой идентификатор с цифрами).
   - **Короткие ссылки и ссылки «Поделиться» (`lego.build` и внешние редиректы)**:
     Официальный сокращатель ссылок LEGO — **`lego.build`** (используется в инструкциях, QR-кодах и промо-материалах). Также возможны партнёрские/маркетинговые ссылки с переадресациями.
     - Внешние короткие ссылки (`lego.build/...`) обрабатываются штатно в `service.py` + `fetcher.py`: до редиректа `MarketplaceRegistry.get_rule` возвращает `None`, `fetcher` проходит безопасный HTTP-редирект до `www.lego.com/es-es/product/...`, после чего `service.py` определяет `store_name="LEGO"` по конечному URL и извлекает метаданные.
     - *Принятый риск*: живые редиректы `lego.build` (включая возможные промежуточные трекинговые домены или переадресацию на не-`es-es` витрину по GeoIP) не проверялись на живом трафике и фиксируются как риск Шага 7.
   - **Нетоварные и внеобластные страницы**:
     Корень `/`, `/es-es`, `/es-es/categories/products`, `/es-es/themes/star-wars`, `/es-es/cart`, `/es-es/wishlist`, другие региональные разделы (`/en-us/product/...`, `/de-de/product/...`, `/fr-fr/product/...`), а также поддомены (`shop.lego.com`, `ideas.lego.com`, `education.lego.com`, `www.www.lego.com`, `lego.com.evil.example`).

2. **Параметры вариантов и параметры отслеживания**:
   - Основной идентификатор набора LEGO содержится в пути (`<set-number>`). При наличии query-параметров выбора варианта/предложения в ссылках шаринга используется allowlist `_LEGO_VARIANT_KEYS = ("variant", "sku", "id", "offer", "offer_id", "color", "colour")`.
   - Маркетинговые, партнёрские и навигационные параметры (`utm_*`, `gclid`, `fbclid`, `cmp`, `icmp`, `ef_id`, `s_kwcid`, `ref`, `src`, `from`, `q`, `sort`, `page` и др.) и фрагменты (`#...`) удаляются при нормализации.
   - *Принятый риск*: точный набор query-параметров выбора варианта на живой витрине `lego.com/es-es` не проверялся (возможные дополнительные ключи фиксируются как риск Шага 7).

3. **Защита от ботов и разметка**:
   - `lego.com` может применять WAF / anti-bot защиту; обход anti-bot/CAPTCHA и браузерный рендеринг **не применяются**. При срабатывании защиты (`403`/`429`/`503` или challenge-сигнатуры) сервис штатно деградирует к ручному заполнению с сохранением `store_name="LEGO"` и нормализованной ссылки.
   - Живая HTTP-разметка `lego.com/es-es` (JSON-LD `Product` / `Offer`, OpenGraph, порядок полей, возможные 200-OK challenge-страницы) не проверялась из-за ограничений среды и политики запрета обхода anti-bot; для офлайн-тестирования используются синтетические YAML-кассеты, а проверка реальных ответов магазина фиксируется как принятый риск для Шага 7.

### Базовые измерения на текущем коде (до изменений)

- В [wishenka/items/marketplaces.py](file:///home/src/wishenka/items/marketplaces.py#L1264-L1276) `_BUILTIN_RULES` содержит 11 правил (`AmazonEsRule`..`ZalandoRule`); `LegoRule` отсутствует (`MarketplaceRegistry.get_rule("https://www.lego.com/es-es/product/the-lord-of-the-rings-rivendell-10316")` возвращает `None`).
- Каталог `tests/cassettes/marketplaces/` содержит 32 кассеты.
- Испанский формат цен (`12,34 €`, `1.234,56 €`, `1 234,56 €`, `€ 9,99`, `12,34 EUR`, `EUR 12,34`) уже поддерживается в `parse_decimal_price` и `normalize_currency` в `wishenka/items/parser.py`.

## Implementation Plan

1. **Шаг 3 (сначала — красные тесты и синтетические кассеты)**:
   - Создать синтетические кассеты `tests/cassettes/marketplaces/lego_product.yaml` (200 OK, OG + JSON-LD `Product` с испанской ценой в `EUR`, без сигнатур из `CHALLENGE_SIGNATURES`) и `tests/cassettes/marketplaces/lego_antibot.yaml` (403 Forbidden).
   - Создать `tests/test_lego_support.py` с пер-хостовым офлайн-стабом DNS (`_offline_dns`), сбросом реестра (`_reset_registry`) и `pytestmark = pytest.mark.timeout(15)`.
2. **Шаг 4 (реализация до зелёных тестов)**:
   - Добавить `LegoRule` в [wishenka/items/marketplaces.py](file:///home/src/wishenka/items/marketplaces.py), зарегистрировать в `_BUILTIN_RULES` (после `ZalandoRule`) и экспортировать в `__all__`.
   - Не изменять `parser.py`, `service.py`, `fetcher.py`, `rules_config.py`, `schemas.py`, `models.py` и правила других магазинов.
3. **Шаги 5–8**:
   - Очистка кода и статический анализ (`make check`), проверка наблюдаемости (`marketplace_url_cleaned`, `marketplace_rule_matched`, `strict_price_dropped`), фиксация остаточных рисков в `60-tech-debt.md` (проверка живой разметки `lego.com/es-es`, параметров вариантов и редиректов `lego.build` без обхода anti-bot), обновление `doc/dev/items.md`.

**Mandatory — Failing Repro (next Step 3):**
- **Где**: `tests/test_lego_support.py` + синтетические кассеты `tests/cassettes/marketplaces/lego_product.yaml` и `tests/cassettes/marketplaces/lego_antibot.yaml`.
- **Как форсируется падение без внешних зависимостей**: пер-хостовый DNS-стаб (`wishenka.items.fetcher.resolve_and_validate_host` возвращает `["8.8.8.8"]` только для разрешённых тестовых хостов, литеральные IP идут в реальный `resolve_and_validate_host` для проверки SSRF) + `offline_replay_route` / `cassette_replay_routes`.
- **Что проверяет красный тест (до реализации `LegoRule`)**:
  1. **Хосты и область**: `MarketplaceRegistry.get_rule` для `lego.com` и `www.lego.com` не `None`, `store_name == "LEGO"` (`derive_store_name` и `parser.derive_store_name`); out-of-scope guard для `shop.lego.com`, `ideas.lego.com`, `www.www.lego.com`, `lego.com.evil.example` (зелёный до и после).
  2. **Распознавание товарных ссылок и `clean_url`**: товарные ссылки `/es-es/product/<slug>-<set_number>` (например, `/es-es/product/the-lord-of-the-rings-rivendell-10316`, `/es-es/product/millennium-falcon-75192`, `/es-es/product/house-of-the-world-4-40599`, а также со слешем на конце или в верхнем регистре `/ES-ES/PRODUCT/...`); нормализация к `https://www.lego.com/es-es/product/<slug>-<set_number>` с сохранением идентификатора набора (`lego:<set_number>`) и разрешённых параметров варианта (`_LEGO_VARIANT_KEYS`) в каноническом порядке; удаление трекинга (`utm_*`, `gclid`, `fbclid`, `cmp`, `icmp`, `ef_id`, `s_kwcid`, `ref`, `src`, `from`, `q`, `sort`, `page`) и фрагментов; идемпотентность; логирование `marketplace_url_cleaned` с `url_domain="lego"`.
  3. **Нетоварные и небезопасные ссылки**: `/`, `/es-es`, `/es-es/categories/products`, `/es-es/themes/star-wars`, `/es-es/product/star-wars` (без номера набора), `/en-us/product/millennium-falcon-75192`, `/de-de/product/millennium-falcon-75192`, `/es-es/cart`, `/es-es/wishlist`, лишние сегменты `/es-es/product/a/b-10316`, `..`, `%00`, кривой порт, userinfo -> `product_identity is None`, `service` деградирует с `fallback_reason="not_a_product_link"` без обращения к сети.
  4. **Строгое извлечение цен и испанский формат (`strict_pricing=True`)**: `499,99 €`, `1.234,56 €`, `1 234,56 €`, `€ 9,99`, `499,99 EUR`, `EUR 499,99` -> корректный `float`/`int` + `EUR`; цена без валюты, `"$499.99"`, `AggregateOffer` с разными ценами, список разных `Offer` -> `price is None` и `currency is None`; `og:site_name` не перезаписывает `"LEGO"`.
  5. **Редиректы, SSRF и anti-bot**: редирект с короткой внешней ссылки (`lego.build/...`) или того же набора (с/без трекинга) на `www.lego.com/es-es/product/...` успешен; редирект на главную, категорию, другой набор (`75192` vs `10316`), другую локаль (`/en-us/product/...`) или поддомен (`shop.lego.com`) -> `redirected_off_product`; редирект на `http://127.0.0.1/` -> `ssrf_blocked`; кассета `lego_antibot` (403) и 200 OK с общей сигнатурой -> `anti_bot_challenge` с `store_name="LEGO"`; кассета `lego_product` -> `is_fallback=False`, `currency="EUR"`, `store_name="LEGO"`.
  6. **Совместимость**: все существующие маркетплейсы и `_BUILTIN_RULES` работают без регрессий; `test_marketplace_cassettes.py --verify` проходит.
- **Последовательность**: исследование (Шаг 2) → красные тесты и кассеты (Шаг 3) → реализация `LegoRule` до зелёного состояния (Шаг 4).

## Architecture

### Схема взаимодействия модулей

```mermaid
flowchart LR
  UI["Wish Form / API"] --> SVC["service.ItemPreviewService"]
  SVC -->|"clean_url / get_rule"| REG["marketplaces.MarketplaceRegistry"]
  REG -->|"builtin rules (always-on)"| LEGO["LegoRule (NEW)"]
  REG -->|"builtin rules"| OTHER["AmazonEs / AliExpress / Temu / Miravia / ElCorteIngles / PcComponentes / MediaMarkt / Decathlon / IKEA / Zara / Zalando"]
  REG -->|"snapshot rules"| SNAP["Ozon / WB / YM / Avito / Megamarket"]
  LEGO -->|"base helpers + _parse_safe_path_url"| BASE["BaseMarketplaceRule"]
  SVC -->|"requires_product_url: product_identity"| LEGO
  SVC -->|"SSRF-safe HTTP fetch (incl. lego.build redirects)"| FET["fetcher"]
  SVC -->|"challenge check (403/429/503 + existing signatures)"| SIG["CHALLENGE_SIGNATURES"]
  SVC -->|"extract metadata"| PAR["parser.HtmlMetadataExtractor"]
  PAR -->|"strict_pricing & store_name_overrides_page"| LEGO
  PAR -->|"JSON-LD -> OG -> Microdata -> HTML"| CASC["parse_decimal_price / explicit_currency"]
```

### Модули и ответственность

| Модуль | Статус | Ответственность |
| ------ | ------ | --------------- |
| [wishenka/items/marketplaces.py](file:///home/src/wishenka/items/marketplaces.py) | **Изменяется** | Новый класс `LegoRule`, константы `_LEGO_*`, регистрация в `_BUILTIN_RULES`, экспорт в `__all__`. Переиспользует хелперы `BaseMarketplaceRule` и `_parse_safe_path_url`. |
| `wishenka/items/parser.py` | **Не изменяется** | Обобщённо читает `strict_pricing` и `store_name_overrides_page`; уже поддерживает испанский формат цен и `EUR`. |
| `wishenka/items/service.py` | **Не изменяется** | Обобщённо читает `requires_product_url` и `product_identity` до и после редиректов; обрабатывает `403/429/503` и `CHALLENGE_SIGNATURES`; пропускает безопасные внешние редиректы (включая короткие ссылки `lego.build`). |
| `fetcher.py`, `ssrf.py`, `rules_config.py`, `schemas.py`, `models.py` | **Не изменяются** | Действуют существующие SSRF-проверки, таймауты, лимиты размера и кэширование. |
| `tests/test_lego_support.py`, `tests/cassettes/marketplaces/lego_{product,antibot}.yaml` | **Новые (Шаг 3)** | Офлайн-тесты и синтетические кассеты (всего кассет в каталоге: 32 → 34). |

### Детальный дизайн `LegoRule`

`LegoRule` наследует `BaseMarketplaceRule`:

- **Атрибуты политики**:
  - `domains = ("lego.com",)`
  - `store_name = "LEGO"`
  - `store_icon_url = None`
  - `store_name_overrides_page = True`
  - `strict_pricing = True`
  - `requires_product_url = True`
  - `exact_domain_match = True`
  - `allowed_hosts = _LEGO_HOSTS = frozenset({"lego.com", "www.lego.com"})`
- **Идентификация и валидация пути (`_identify(url)`)**:
  - Вызывает `_parse_safe_path_url(self, url)` (проверяет длину `<= 4096`, допустимые ASCII-символы, `_parse_allowed_url`, `http`/`https`, отсутствие порта/params/userinfo, непустые сегменты без `..`/`.`/`\`/`%2e`).
  - Проверяет формат товарного пути `lego.com/es-es`:
    - `len(segments) == 3 and segments[0].lower() == "es-es" and segments[1].lower() == "product"`;
    - сегмент `segments[2]` соответствует `_LEGO_PRODUCT_RE = re.compile(r"(?:[A-Za-z0-9_.~%-]+-)?(?P<id>(?=[A-Za-z0-9]*[0-9])[A-Za-z0-9]{4,8})")` → `pid = f"lego:{match.group('id').lower()}"`.
    - Наличие хотя бы одной цифры в `id` отсекает обычные текстовые страницы без номера набора (например, `/es-es/product/star-wars`).
  - Нормализует путь с сохранением испанской локали и номера набора: `normalized_path = f"/es-es/product/{segments[2]}"`.
  - Возвращает `(pid, normalized_path, parse_qsl(query_str, keep_blank_values=True))` или `None`.
- **Фильтрация параметров вариантов (`_filter_variants(query)`)**:
  - Использует `self._filter_variant_params(query, variant_keys=_LEGO_VARIANT_KEYS, value_validator=_LEGO_VARIANT_VAL_RE.fullmatch, dedup_as_removed=True)`, где:
    - `_LEGO_VARIANT_KEYS = ("variant", "sku", "id", "offer", "offer_id", "color", "colour")` (в нижнем регистре; `_filter_variant_params` возвращает сохранённые параметры в порядке объявления `_LEGO_VARIANT_KEYS`);
    - `_LEGO_VARIANT_VAL_RE = re.compile(r"[A-Za-z0-9_. -]{1,64}")`.
- **Очистка URL (`clean_url`)**:
  - Если `_identify(url)` вернул `None`: делегирует `super().clean_url(url)`.
  - Если `_identify(url)` успешен: собирает `urlunsplit(("https", "www.lego.com", normalized_path, urlencode(kept), ""))` и вызывает `self._log_url_cleaned(removed, url_domain="lego")`.
- **Идентичность товара (`product_identity`)**:
  - Возвращает `f"{pid}?{urlencode(kept)}"` при наличии сохранённых параметров варианта, иначе `pid`.

### Принятые решения и риски

1. **Ограничение области доменом `lego.com` / `www.lego.com` и префиксом `/es-es/`**: поддомены (`shop.lego.com`, `ideas.lego.com`) исключены через `exact_domain_match=True` и `allowed_hosts`, а другие региональные витрины (`/en-us/product/...`, `/de-de/product/...`) отклоняются проверкой `segments[0].lower() == "es-es"`, что соответствует границам задачи.
2. **Короткие ссылки (`lego.build`)**: обрабатываются штатно как внешние редиректы в `service.py` + `fetcher.py` без добавления отдельного домена коротких ссылок в `LegoRule`. *Принятый риск*: реальные редиректы `lego.build` (включая возможные промежуточные трекеры или GeoIP-перенаправление на другую локаль) не проверялись на живом трафике (риск Шага 7).
3. **Параметры вариантов и номера наборов**: номер набора извлекается из последнего сегмента пути (`lego:<set_number>`), а возможные параметры варианта сохраняются через allowlist `_LEGO_VARIANT_KEYS` с удалением трекинга (`utm_*`, `cmp`, `icmp`, `ef_id`, `s_kwcid` и т.д.). *Принятый риск*: возможные дополнительные query-ключи вариантов на живом сайте фиксируются к проверке на Шаге 7.
4. **Синтетические кассеты вместо живых запросов**: из-за возможной WAF/anti-bot защиты и запрета на обход CAPTCHA/anti-bot тесты используют синтетические кассеты. Проверка реальной HTML-разметки, формата JSON-LD/OG и возможных 200-OK challenge-страниц выносится в остаточный риск на Шаге 7.

## Q&A

- **Q: Требуется ли изменение `parser.py` или `service.py`?**
  A: Нет. `BaseMarketplaceRule` уже предоставляет все необходимые хуки, `service.py` штатно обрабатывает внешние редиректы (`lego.build` → `www.lego.com/es-es/product/...`), а `parse_decimal_price` корректно разбирает испанский формат цен в евро.
- **Q: Как отличаем товарный URL `lego.com/es-es` от категорий и других локалей?**
  A: Товарные URL имеют ровно три сегмента пути, начинаются с `/es-es/product/` и заканчиваются кодом набора (4–8 алфавитно-цифровых символов с обязательной цифрой, например `10316`, `75192`, `40599`). Категории (`/es-es/categories/products`), темы (`/es-es/themes/...`), другие локали (`/en-us/product/...`) и текстовые сегменты без номера набора отклоняются.
- **Q: Как сохраняются испанская локализация и номер набора при нормализации?**
  A: `clean_url` канонизирует путь к `https://www.lego.com/es-es/product/<slug>-<set_number>`, сохраняя префикс `/es-es/` и номер набора, а `product_identity` возвращает `lego:<set_number>` (с сохранёнными параметрами варианта при наличии).
