# WISHENKA-415: Поддержка PcComponentes при автозаполнении карточки желания

## Research

Применяются стандарты `lsr-python` (типизация, `pytest.mark.timeout`, структурированное логирование) и архитектурный паттерн задач WISHENKA-410–414 (`AmazonEsRule`, `AliExpressRule`, `TemuRule`, `MiraviaRule`, `ElCorteInglesRule`). После рефакторинга WISHENKA-465 класс `BaseMarketplaceRule` в [marketplaces.py](file:///home/src/wishenka/items/marketplaces.py#L108-L250) предоставляет хелперы `exact_domain_match`, `allowed_hosts`, `_parse_allowed_url`, `_filter_variant_params` и `_log_url_cleaned`, а [parser.py](file:///home/src/wishenka/items/parser.py) и [service.py](file:///home/src/wishenka/items/service.py) обобщённо читают флаги правила (`store_name_overrides_page`, `strict_pricing`, `requires_product_url`). Это позволяет реализовать поддержку PcComponentes добавлением `PcComponentesRule` в `wishenka/items/marketplaces.py` **без изменения** `parser.py`, `service.py`, `fetcher.py`, `rules_config.py`, `schemas.py`, `models.py` и других правил.

### Веб-исследование структуры URL и защиты `pccomponentes.com`

По результатам открытого веб-поиска (без обхода anti-bot защиты и без прямых запросов к защищённым страницам):

1. **Основные типы товарных URL на `pccomponentes.com` / `www.pccomponentes.com`**:
   - **Стандартная товарная страница**:
     `https://www.pccomponentes.com/<product-slug>[/]` (односегментный SEO-slug без расширения `.html`, например `https://www.pccomponentes.com/portatil-alurin-flex-advance-amd-ryzen-5-7430-15-6-16-gb-512gb-windows-11-home`).
   - **Конфигуратор ПК (`/configurador/<id>`)**:
     Раздел `/configurador` (или `/configurador/`) является инструментом сборки, а сохранённая/расшаренная конфигурация имеет вид `https://www.pccomponentes.com/configurador/<config_id>`.
   - **Нетоварные страницы**:
     Корень `/`, поиск `/buscar` (или `/buscar?...`), односегментные категории и служебные разделы (`/portatiles`, `/tarjetas-graficas`, `/monitores`, `/ofertas`, `/carrito`, `/configurador`, `/mi-cuenta`, `/ayuda`, `/contacto`, `/blog`, `/aviso-legal`, `/black-friday` и т.д.), а также многосегментные разделы (`/blog/...`, `/ayuda/...`, `/marcas/...`).
2. **Варианты, конфигурации и предложения маркетплейса**:
   - На маркетплейсе PcComponentes (платформа Mirakl) сторонние продавцы и предложения могут различаться как отдельным slug, так и query-параметрами (`offer`, `offer_id`, `seller`, `seller_id`, `variant`, `sku`, `sku_id`, `color`, `size`, `talla`, `config`, `id`).
   - Рекламные и навигационные параметры (`utm_*`, `gclid`, `fbclid`, `campa`, `ref`, `src`, `from`, `q`, `sort`, `page` и др.) должны удаляться.
3. **Защита от ботов (anti-bot)**:
   - `pccomponentes.com` использует **Cloudflare** (WAF / защита от ботов), который при автоматических запросах может возвращать `403 Forbidden`, JS-challenge или CAPTCHA.
   - По требованиям задачи обход anti-bot/CAPTCHA и браузерный рендеринг **не применяются**; при получении защитной страницы сервис штатно деградирует к ручному заполнению (`anti_bot_challenge` / `http_error` / `redirected_off_product`), сохраняя `store_name="PcComponentes"` и очищенную ссылку.
   - Для офлайн-тестирования используются синтетические YAML-кассеты `tests/cassettes/marketplaces/pccomponentes_product.yaml` и `pccomponentes_antibot.yaml`. Проверка реальных HTTP-ответов магазина фиксируется как остаточный риск на Шаге 7.

### Базовые измерения на текущем коде (до изменений)

Проверено локальным прогоном `.venv/bin/python` (без сети):

| Проверка | Текущее поведение (до) | Источник |
| -------- | ------------------------ | -------- |
| `MarketplaceRegistry.get_rule(url)` для `pccomponentes.com` и `www.pccomponentes.com` | `None` | `marketplaces.py` |
| `MarketplaceRegistry.derive_store_name(url)` | `None` | `marketplaces.py` |
| `parser.derive_store_name(url)` | `"pccomponentes.com"` | `parser.py` |
| `clean_url("https://www.pccomponentes.com/portatil-alurin-flex-advance-amd-ryzen-5-7430-15-6-16-gb-512gb-windows-11-home?utm_source=x&gclid=y&offer=123")` | Удаляет только `utm_source` и `gclid`; хост не нормализуется, нетоварные/шумовые параметры не фильтруются по allowlist | `marketplaces.py` |
| Испанские цены (`12,34 €`, `1.234,56 €`, `1 234,56 €`, `€ 9,99`, `12,34 EUR`, `EUR 12,34`) | `parse_decimal_price` + `normalize_currency` уже разбирают корректно в `EUR` | `parser.py` |
| `CHALLENGE_SIGNATURES` | 30 записей; новые сигнатуры не добавляются без живых образцов | `service.py` |

## Implementation Plan

1. **Шаг 3 (сначала — красные тесты и синтетические кассеты)**:
   - Создать синтетические кассеты `tests/cassettes/marketplaces/pccomponentes_product.yaml` и `tests/cassettes/marketplaces/pccomponentes_antibot.yaml`.
   - Создать `tests/test_pccomponentes_support.py` с офлайн-стабом DNS (`_offline_dns`), сбросом реестра (`_reset_registry`) и `pytestmark = pytest.mark.timeout(15)`.
2. **Шаг 4 (реализация до зелёных тестов)**:
   - Добавить `PcComponentesRule` в [wishenka/items/marketplaces.py](file:///home/src/wishenka/items/marketplaces.py), зарегистрировать в `_BUILTIN_RULES` (после `ElCorteInglesRule`) и экспортировать в `__all__`.
   - Не изменять `parser.py`, `service.py`, `fetcher.py`, `rules_config.py`, `schemas.py`, `models.py` и правила других магазинов.
3. **Шаги 5–8**:
   - Очистка кода и статический анализ (`make check`), проверка наблюдаемости (`marketplace_url_cleaned`, `marketplace_rule_matched`, `strict_price_dropped`), фиксация остаточных рисков в `60-tech-debt.md` (включая проверку реальных ответов `pccomponentes.com` без обхода anti-bot), обновление `doc/dev/items.md`.

**Mandatory — Failing Repro (next Step 3):**
- **Где**: `tests/test_pccomponentes_support.py` + синтетические кассеты `tests/cassettes/marketplaces/pccomponentes_product.yaml` (200 OK, OG + JSON-LD `Product` с ценой в `EUR`, без сигнатур из `CHALLENGE_SIGNATURES`) и `tests/cassettes/marketplaces/pccomponentes_antibot.yaml` (403 Forbidden).
- **Как форсируется падение без внешних зависимостей**: пер-хостовый DNS-стаб (`wishenka.items.fetcher.resolve_and_validate_host` возвращает `["8.8.8.8"]` только для разрешённых тестовых хостов, литеральные IP идут в реальный `resolve_and_validate_host` для проверки SSRF) + `offline_replay_route` / `cassette_replay_routes`.
- **Что проверяет красный тест (до реализации `PcComponentesRule`)**:
  1. Хосты и область: `MarketplaceRegistry.get_rule` для `pccomponentes.com` и `www.pccomponentes.com` не `None`, `store_name == "PcComponentes"` (`derive_store_name` и `parser.derive_store_name`); out-of-scope guard для `m.pccomponentes.com`, `blog.pccomponentes.com`, `www.www.pccomponentes.com`, `pccomponentes.pt`, `pccomponentes.com.evil.example` (зелёный до и после).
  2. Распознавание товарных ссылок и `clean_url`: товарный slug (`/portatil-alurin-flex-advance-amd-ryzen-5-7430`), сохранённая конфигурация (`/configurador/AaBbCc123`), сохранение параметров варианта/конфигурации/продавца (`offer`, `offer_id`, `seller`, `seller_id`, `variant`, `sku`, `sku_id`, `color`, `size`, `talla`, `config`, `id`), удаление трекинга (`utm_*`, `gclid`, `fbclid`, `campa`, `ref`, `src`, `from`, `q`), нормализация к `https://www.pccomponentes.com/...`, идемпотентность, логирование `marketplace_url_cleaned` с `url_domain="pccomponentes"`.
  3. Нетоварные и небезопасные ссылки: `/`, `/portatiles`, `/tarjetas-graficas`, `/buscar?q=rtx`, `/configurador`, `/blog/guia-compra-pc`, `..`, `%00`, кривой порт, userinfo -> `product_identity is None`, `service` деградирует с `fallback_reason="not_a_product_link"` без обращения к сети.
  4. Строгое извлечение цен и испанский формат (`strict_pricing=True`): `12,34 €`, `1.234,56 €`, `1 234,56 €`, `€ 9,99`, `12,34 EUR`, `EUR 12,34` -> корректный `float`/`int` + `EUR`; цена без валюты, `"$12.34"`, `AggregateOffer` с разными ценами, список разных `Offer` -> `price is None` и `currency is None`; `og:site_name` не перезаписывает `"PcComponentes"`.
  5. Редиректы, SSRF и anti-bot: редирект на тот же товар (с/без трекинга) успешен; редирект на главную, категорию, другой товар, другой вариант/предложение или `m.pccomponentes.com` -> `redirected_off_product`; редирект на `http://127.0.0.1/` -> `ssrf_blocked`; кассета `pccomponentes_antibot` (403) и 200 OK с общей сигнатурой -> `anti_bot_challenge` с `store_name="PcComponentes"`; кассета `pccomponentes_product` -> `is_fallback=False`, `currency="EUR"`, `store_name="PcComponentes"`.
  6. Совместимость: все существующие маркетплейсы (`ozon`, `wildberries`, `yandex_market`, `avito`, `megamarket`, `amazon_es`, `aliexpress`, `temu`, `miravia`, `elcorteingles`) и `_BUILTIN_RULES` работают без регрессий; `test_marketplace_cassettes.py --verify` проходит.
- **Последовательность**: исследование (Шаг 2) → красные тесты и кассеты (Шаг 3) → реализация `PcComponentesRule` до зелёного состояния (Шаг 4).

## Architecture

### Схема взаимодействия модулей

```mermaid
flowchart LR
  UI["Wish Form / API"] --> SVC["service.ItemPreviewService"]
  SVC -->|"clean_url / get_rule"| REG["marketplaces.MarketplaceRegistry"]
  REG -->|"builtin rules (always-on)"| PCC["PcComponentesRule (NEW)"]
  REG -->|"builtin rules"| OTHER["AmazonEs / AliExpress / Temu / Miravia / ElCorteIngles"]
  REG -->|"snapshot rules"| SNAP["Ozon / WB / YM / Avito / Megamarket"]
  PCC -->|"base helpers"| BASE["BaseMarketplaceRule"]
  SVC -->|"requires_product_url: product_identity"| PCC
  SVC -->|"SSRF-safe HTTP fetch"| FET["fetcher"]
  SVC -->|"challenge check (403/429/503 + existing signatures)"| SIG["CHALLENGE_SIGNATURES"]
  SVC -->|"extract metadata"| PAR["parser.HtmlMetadataExtractor"]
  PAR -->|"strict_pricing & store_name_overrides_page"| PCC
  PAR -->|"JSON-LD -> OG -> Microdata -> HTML"| CASC["parse_decimal_price / explicit_currency"]
```

### Модули и ответственность

| Модуль | Статус | Ответственность |
| ------ | ------ | --------------- |
| [wishenka/items/marketplaces.py](file:///home/src/wishenka/items/marketplaces.py) | **Изменяется** | Новый класс `PcComponentesRule`, константы `_PCCOMPONENTES_*`, регистрация в `_BUILTIN_RULES`, экспорт в `__all__`. Использует хелперы `BaseMarketplaceRule`. |
| [wishenka/items/parser.py](file:///home/src/wishenka/items/parser.py) | **Не изменяется** | Обобщённо читает `strict_pricing` и `store_name_overrides_page`; уже поддерживает испанский формат цен и `EUR`. |
| [wishenka/items/service.py](file:///home/src/wishenka/items/service.py) | **Не изменяется** | Обобщённо читает `requires_product_url` и `product_identity` до и после редиректов; обрабатывает `403/429/503` и `CHALLENGE_SIGNATURES`. |
| `fetcher.py`, `ssrf.py`, `rules_config.py`, `schemas.py`, `models.py` | **Не изменяются** | Действуют существующие SSRF-проверки, таймауты, лимиты размера и кэширование. |
| `tests/test_pccomponentes_support.py`, `tests/cassettes/marketplaces/pccomponentes_{product,antibot}.yaml` | **Новые (Шаг 3)** | Офлайн-тесты и синтетические кассеты (всего кассет в каталоге: 20 → 22). |

### Детальный дизайн `PcComponentesRule`

`PcComponentesRule` наследует `BaseMarketplaceRule`:

- **Атрибуты политики**:
  - `domains = ("pccomponentes.com",)`
  - `store_name = "PcComponentes"`
  - `store_name_overrides_page = True`
  - `strict_pricing = True`
  - `requires_product_url = True`
  - `exact_domain_match = True`
  - `allowed_hosts = frozenset({"pccomponentes.com", "www.pccomponentes.com"})`
- **Идентификация и валидация пути (`_identify(url)`)**:
  - Проверяет длину URL (`<= 4096`), отсутствие пробелов/управляющих символов/не-ASCII, вызывает `self._parse_allowed_url(url, parse_fn=urlparse)` и проверяет `parts.scheme in {"http", "https"}` и `parts.port is None`.
  - Валидирует сегменты пути: непустой путь, нет `..`, `.` (включая percent-encoded `%2e`), `;params`, `\\`, `%00`-`%1f`, `%7f`, некорректных `%XX`.
  - Матчит два товарных формата:
    1. **Сохранённая конфигурация ПК**: ровно 2 сегмента, `segments[0].lower() == "configurador"` и `segments[1]` соответствует `^(?P<id>[A-Za-z0-9_-]{4,64})\Z` → `pid = f"cfg:{id}"`.
    2. **Товарная карточка**: ровно 1 сегмент `slug`, не входящий в `_PCCOMPONENTES_NON_PRODUCT_SLUGS` (например, `buscar`, `search`, `configurador`, `ofertas`, `carrito`, `checkout`, `login`, `registro`, `mi-cuenta`, `ayuda`, `soporte`, `contacto`, `blog`, `quienes-somos`, `condiciones`, `privacidad`, `cookies`, `aviso-legal`, `marcas`, `vendedores`, `outlet`, `reacondicionados`, `black-friday`, `pc-days`), не имеющий статического расширения (`.html`, `.xml`, `.json`, `.txt`, `.png`, `.jpg`, `.css`, `.js` и т.п.) и содержащий не менее двух дефисов (`^[A-Za-z0-9]+(?:-[A-Za-z0-9]+){2,}\Z`) → `pid = f"slug:{slug.lower()}"`.
  - Возвращает `(pid, normalized_path, query_tuples)` или `None`.
- **Очистка URL (`clean_url`)**:
  - Если `_identify(url)` вернул `None`: делегирует `super().clean_url(url)`.
  - Если `_identify(url)` успешен:
    - Фильтрует `query_tuples` через `self._filter_variant_params(query, variant_keys=_PCCOMPONENTES_VARIANT_KEYS, value_validator=_PCCOMPONENTES_VARIANT_VAL_RE.fullmatch, dedup_as_removed=True)`, где `_PCCOMPONENTES_VARIANT_KEYS = ("offer", "offer_id", "seller", "seller_id", "variant", "sku", "sku_id", "color", "size", "talla", "config", "id")` и `_PCCOMPONENTES_VARIANT_VAL_RE = re.compile(r"[A-Za-z0-9_.-]{1,64}")`.
    - Собирает канонический URL: `urlunsplit(("https", "www.pccomponentes.com", normalized_path, urlencode(kept), ""))`.
    - Логирует удалённые ключи через `self._log_url_cleaned(removed, url_domain="pccomponentes")`.
- **Идентичность товара (`product_identity`)**:
  - Возвращает `f"{pid}?{urlencode(kept)}"` если есть сохранённые параметры варианта/конфигурации/продавца, иначе `pid`.

### Принятые решения и риски

1. **Эвристика односегментных slug (`>= 2` дефисов + denylist нетоварных разделов)**: на `pccomponentes.com` товарные URL не содержат числового префикса или `.html`, поэтому односегментные категории с 0–1 дефисом (`/portatiles`, `/tarjetas-graficas`, `/buscar`, `/mi-cuenta`) отсекаются статически. *Принятый риск*: многословные категории из 3+ слов (например, `/placas-base-amd`) без сетевого запроса могут пройти эвристику как slug; при фактическом запросе страница категории без `Product` JSON-LD / цены безопасно деградирует к ручному заполнению. Фиксируется как риск Шага 7.
2. **Allowlist параметров варианта/конфигурации/продавца**: гарантирует удаление трекинга (`utm_*`, `gclid`, `campa`, `ref`, `q`) и сохранение параметров выбора. *Принятый риск*: нестандартный query-ключ для варианта или отдельный короткий домен «Поделиться» (если используется) могут потребовать расширения списка после проверки живых URL (риск Шага 7).
3. **Синтетические кассеты вместо живых запросов**: из-за Cloudflare anti-bot защиты на `pccomponentes.com` и запрета на обход CAPTCHA/anti-bot тесты используют синтетические кассеты. Проверка реальной HTML-разметки и возможных 200-OK challenge-страниц выносится в остаточный риск на Шаге 7.

## Q&A

- **Q: Требуется ли изменение `parser.py` или `service.py`?**
  A: Нет. `BaseMarketplaceRule` уже предоставляет все необходимые хуки, а `parse_decimal_price` корректно разбирает испанский формат цен в евро.
- **Q: Почему `require_bound_offer` оставлен `False`?**
  A: Чтобы не отбрасывать валидные цены из OpenGraph/Microdata или JSON-LD, когда `Offer.url` не совпадает буквально с URL с query-параметрами варианта/продавца. Защита от неоднозначных цен обеспечивается `strict_pricing = True`.
