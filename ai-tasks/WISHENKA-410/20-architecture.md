# WISHENKA-410: Поддержка Amazon.es при автозаполнении карточки желания по ссылке

## Research

### Проверка допущений Шага 1 по реальному коду

Допущение «Amazon известен только как название магазина для нескольких доменов, правил очистки нет» **подтверждено и уточнено** (выполнено на текущем коде, `.venv/bin/python`):

| Факт | Источник | Вывод для задачи |
| ---- | -------- | ---------------- |
| `amazon.com/.co.uk/.de/.co.jp` есть только в статическом `KNOWN_STORES` (`wishenka/items/parser.py:158-161`); `amazon.es` нет нигде. | `parser.py` | Сейчас `derive_store_name("https://www.amazon.es/dp/X")` возвращает `"amazon.es"` (имя домена), а не «Amazon». |
| В реестре `MarketplaceRegistry` (`_DEFAULT_RULES` — Ozon, WB, Яндекс Маркет, Авито, Мегамаркет) Amazon отсутствует; `get_rule("https://www.amazon.es/...")` -> `None`. | `marketplaces.py:183` | Нужно новое правило. |
| **`ItemPreviewService.fetch_preview` вызывает модульную функцию `clean_url` (общая чистка трекинга), а не `MarketplaceRegistry.clean_url`** (`service.py:25`, `:165`). `MarketplaceRegistry.clean_url` / `rule.clean_url` в production-коде нигде не вызываются (только определены). | `service.py`, grep по `wishenka/` | Недостаточно добавить правило в реестр: без смены вызова в сервисе рулевая очистка ссылок Amazon.es не сработает. Для существующих правил `rule.clean_url == clean_url`, поэтому переход на реестр поведения других магазинов не меняет. |
| `BaseMarketplaceRule.matches` совпадает не только с доменом, но и с **любым поддоменом** (`endswith("." + d)`). Для `m.amazon.es`, `smile.amazon.es` правило сработало бы. | `marketplaces.py:103-112` | Требование DoD 1 (ровно `amazon.es` и `www.amazon.es`) требует переопределить `matches` на точное совпадение. |
| Добавление `"amazon.es"` в `KNOWN_STORES` тоже ловит поддомены (`domain.endswith("." + known)`, `parser.py:387`). | `parser.py:387-389` | `KNOWN_STORES` для `.es` **не трогаем**: иначе изменится поведение `m.amazon.es` (вне области). |
| Внешний YAML/JSON с правилами (`marketplace_rules_path`) при загрузке **заменяет** встроенные правила (`_load_and_apply_locked`: `rules = config.marketplaces`), а `ConfiguredMarketplaceRule` не умеет специальной очистки и матчит поддомены. | `rules_config.py:340-350`, `marketplaces.py:119` | Правило Amazon.es не должно зависеть от внешнего файла (иначе в окружении с файлом поддержка молча пропадёт). См. решение ниже. |
| Общая `clean_url` сейчас оставляет у Amazon-ссылок `tag`, `pd_rd_*`, `pf_rd_*`, `keywords`, `crid`, `sprefix`, `qid`, `sr`, `th`, `psc`, а `ref` удаляет (он в `DEFAULT_TRACKING_KEYS`), `/ref=...` в пути не трогает. | запуск на синтетической ссылке | Нужна Amazon-специфичная каноникализация по allowlist. |
| Парсинг цен уже корректен для испанского формата: `1.299,99 €`->1299.99 EUR, `29,99€`->29.99 EUR, `EUR 29,99`->29.99 EUR, `1.299 €`->1299.0 EUR; `€1,299.99`->1299.99. Без символа валюты (`29,99`) `extract_currency` -> `None`, `normalize_currency` берёт `DEFAULT_CURRENCY`. | `parser.py`, `parse_decimal_price` | Новый разбор цен не нужен. Валюта: явная со страницы побеждает; иначе дефолт. Но `DEFAULT_CURRENCY = "RUB"`, поэтому для Amazon.es EUR нужно задавать явно (см. «Извлечение данных»). |
| Каскад извлечения: JSON-LD `Product` -> OpenGraph -> Microdata -> `<title>`. Amazon-специфичных селекторов (`#productTitle`, `span.a-price .a-offscreen`, `#landingImage`) нет. | `parser.py:424-600` | См. «Извлечение данных». |
| Сетевая часть (SSRF, лимиты 2.0 с connect / 4.0 с read, лимит размера, DNS-кэш, отказ от cookies) универсальна и не зависит от домена; заголовки: мобильный iPhone UA, `Accept-Language: ru-RU`. | `fetcher.py` | Для Amazon.es изменений не нужно, значения не меняем. |
| Определение anti-bot — подстроки в `CHALLENGE_SIGNATURES` (`service.py:36-63`), в HTML и по 403/429/503. Подстроки Amazon (`validatecaptcha`, `api-services-support@amazon`) отсутствуют. | `service.py:527` | Капча Amazon часто приходит как 200 OK и сейчас не распознаётся -> в карточку попал бы мусорный заголовок. Нужны сигнатуры (см. «Anti-bot»). |
| Тестовая инфраструктура — cassettes (`tests/cassettes/marketplaces/<marketplace>_<scenario>.yaml`, `python -m wishenka.items.cassettes --verify` обходит все `*.yaml`, `product` -> `is_fallback=False`, `antibot` -> `True`). Сопоставление запроса: `sanitize_uri`/`clean_url` (общая). | `cassettes.py:443-460,754`, `doc/dev/items.md` | Добавляем `amazon_es_product.yaml` и `amazon_es_antibot.yaml`; verify подхватит автоматически. |

### Какие данные ссылки несут вариант товара (вопрос Шага 1)

Без доступа к реальной сети (anti-bot, запрет обхода) вывод основан на общеизвестной структуре URL Amazon и подлежит фиксации в тестах как контракт, а не как проверенный на проде факт:

- **ASIN в пути уже идентифицирует конкретный вариант**: у вариантов (цвет/размер) собственные дочерние ASIN; пользователь, выбравший вариант, получает ссылку `/dp/<дочерний ASIN>`.
- Параметры `th=1` и `psc=1` Amazon добавляет, чтобы сохранить выбранный вариант при открытии страницы (особенно для родительских ASIN). Теряя их, можно получить другой вариант по умолчанию и другую цену. **Решение: `th` и `psc` сохраняются независимо друг от друга: каждый параметр остаётся, если присутствует во входной ссылке, — по одному или вместе (`?psc=1` без `th` даёт `?psc=1`, `?th=1` без `psc` даёт `?th=1`).**
- Остальное (`ref`, `ref_`, `tag`, `linkCode`, `linkId`, `ascsubtag`, `pd_rd_*`, `pf_rd_*`, `qid`, `sr`, `keywords`, `crid`, `sprefix`, `dib`, `dib_tag`, `content-id`, `smid`/`m` (продавец), `language` и т.п.) — реклама, поиск, сессия, партнёрка; идентификацию товара не определяют и удаляются. Явная оговорка: `smid`/`m` меняют продавца, но не товар/вариант — это не вариант.
- Подход **allowlist** (оставляем только `th`, `psc`), а не blocklist: Amazon постоянно добавляет новые трекинговые параметры; требование DoD — «сохраняется только то, что идентифицирует товар».

### Нужен ли браузерный рендеринг / отдельный механизм получения страницы

Нет. Существующий пайплайн (`httpx` + SSRF-транспорт) достаточен; отдельного механизма не вводим (Шаг 1: рендеринг не предполагается, обход anti-bot out of scope). При anti-bot штатно срабатывает деградация.

### Достаточно ли структурированной разметки

Не проверяемо без реальных ответов. Известно: у Amazon нет надёжного JSON-LD `Product` на страницах товара; чаще доступны `<title>`, иногда `og:title`/`og:image`, а цена и главное изображение — только в HTML (`span.a-price span.a-offscreen`, `#productTitle`, `#landingImage[data-old-hires|src]`). Поэтому каскад необходимо расширить Amazon-специфичным **fallback-слоем**, который включается только для правила Amazon.es и только когда общий каскад не нашёл поле (см. архитектуру). Фикстуры формируются по документированным/синтетическим образцам (Q&A Шага 1): живой запрос в Шагах 3-4 не делается, и это явно фиксируется в заголовке cassette.

## Implementation Plan

Применяются конвенции скилла `lsr-python` (стиль, типизация, тесты, логирование).

Порядок (малые вертикальные срезы, каждый — с тестами):

1. **Правило и каноникализация ссылок** (`marketplaces.py`): класс `AmazonEsRule` (точное совпадение `amazon.es`/`www.amazon.es`, `store_name="Amazon"`, `clean_url` по allowlist), always-on встроенное правило, консультируемое реестром до правил снимка.
2. **Подключение в preview** (`service.py`): `clean_url(raw_link)` -> `MarketplaceRegistry.clean_url(raw_link)` (поведение остальных магазинов не меняется, т.к. их `rule.clean_url` делегирует общей функции); `cassettes.py` остаётся на общей `clean_url` для сопоставления (канонические URI в cassette уже «чистые»).
3. **Anti-bot** (`service.py`): добавить в `CHALLENGE_SIGNATURES` Amazon-специфичные подстроки.
4. **Извлечение данных** (`parser.py`): Amazon-fallback-слой для названия, цены, изображения, включаемый по домену; валюта EUR по умолчанию для Amazon.es.
5. **Cassettes и тесты** (`tests/cassettes/marketplaces/amazon_es_product.yaml`, `amazon_es_antibot.yaml`, новые тесты).
6. **Документация** (`doc/dev/items.md`, Шаг 8): список магазинов, правила очистки, anti-bot, ограничения.

**Mandatory — Failing Repro (Шаг 3).** Красные автоматические тесты, написанные до production-кода, без сети:

- Файл: `tests/test_amazon_es_support.py` (по образцу `tests/test_international_currency_parsing.py` и `tests/test_marketplace_cassettes.py`; `pytestmark = pytest.mark.timeout(15)`, DNS подменяется `monkeypatch.setattr("wishenka.items.fetcher.resolve_and_validate_host", ...)`, `ItemPreviewService` получает explicit non-network routes через `cassette_replay_routes`).
- Утверждения (желаемое поведение), падающие на текущем коде:
  1. `MarketplaceRegistry.derive_store_name("https://www.amazon.es/dp/B0ABCD1234") == "Amazon"` и то же для `https://amazon.es/...` (сейчас `None`/`"amazon.es"`).
  2. Таблица `MarketplaceRegistry.clean_url(...)`: `/dp/ASIN`, `/gp/product/ASIN`, `/<slug>/dp/ASIN`, `/-/en/<slug>/dp/ASIN`, `/dp/ASIN/ref=sr_1_1`, с `www`/без, с `tag`, `ref`, `pd_rd_*`, `keywords`, `crid`, `qid`, `sr`, `linkCode`, `smid`, `language` -> `https://www.amazon.es/dp/ASIN`; со входом `?th=1&psc=1&tag=x` -> `https://www.amazon.es/dp/ASIN?th=1&psc=1`; со входом `?psc=1&tag=x` (`psc` без `th`) -> `https://www.amazon.es/dp/ASIN?psc=1`; со входом `?th=1&tag=x` -> `https://www.amazon.es/dp/ASIN?th=1`; идемпотентность `clean(clean(u)) == clean(u)`.
  3. Через `ItemPreviewService.fetch_preview` на ссылке с трекингом: `dto.url` — каноническая ссылка (проверяет подключение реестра в сервисе, а не только правило).
  4. Cassette `amazon_es_product`: `is_fallback=False`, название, цена (число), `currency == "EUR"`, изображение, `store_name == "Amazon"`.
  5. Cassette `amazon_es_antibot` (200 OK с `validateCaptcha`, плюс вариант 503): `is_fallback=True`, `fallback_reason="anti_bot_challenge"`, `store_name == "Amazon"`, `url` очищенная, заголовок капчи не попал в карточку.
  6. Регрессия «вне области»: `m.amazon.es`, `smile.amazon.es`, `amazon.fr`, `amazon.com` -> `get_rule(...) is None` (`.es`-поддомены), `derive_store_name` и `clean_url` дают то же, что до задачи (значения зафиксированы в тесте).
  7. Цены: параметризованная таблица `1.299,99 €`, `29,99€`, `EUR 29,99` в Amazon-разметке (`a-offscreen`), диапазон цен/несколько цен -> цена `None`.
  8. Валюта по умолчанию: цена без символа и кода валюты (`29,99`) в Amazon.es-разметке -> `currency == "EUR"`; та же цена на не-Amazon магазине по-прежнему получает `DEFAULT_CURRENCY` (guard); явная валюта на странице (например `USD`) побеждает EUR.
  9. Параметры варианта по отдельности: `?psc=1` (без `th`) -> `https://www.amazon.es/dp/ASIN?psc=1`; `?th=1` (без `psc`) -> `?th=1`; оба -> `?th=1&psc=1` (порядок фиксирован `th`, `psc`; значения копируются как есть).
  10. Нормализация схемы/хоста: `http://www.amazon.es/dp/ASIN`, `http://amazon.es/dp/ASIN`, `https://amazon.es/dp/ASIN`, `HTTPS://WWW.AMAZON.ES/dp/ASIN` -> `https://www.amazon.es/dp/ASIN`; то же с хвостом `?tag=x#frag` (query-трекинг и fragment удалены).
  11. Приоритет названия магазина: страница Amazon.es с `og:site_name="Amazon.es"` и/или `brand` -> `store_name == "Amazon"` (через `HtmlMetadataExtractor.extract`); для не-Amazon магазина (например, Ozon с `og:site_name`) `og:site_name` по-прежнему побеждает (guard).
- Как форсировать падение без внешних зависимостей: cassettes и inline-HTML в самих тестах; пока правила нет, п.1-3,4(store),5(store) падают ассертами, а cassette-файлы создаются на Шаге 3 вместе с тестами (тест-данные — не production-код).
- Последовательность: research (этот документ) -> красные тесты + cassettes (Шаг 3) -> реализация до зелёного (Шаг 4). Тесты п.6 зелёные «до» и должны остаться зелёными (guard-тесты).

## Architecture

### Модули и ответственность

```mermaid
flowchart LR
  UI[Wish form / API] --> SVC[service.ItemPreviewService]
  SVC -->|clean_url| REG[marketplaces.MarketplaceRegistry]
  REG -->|builtin first| AMZ[AmazonEsRule]
  REG -->|snapshot rules| SNAP[Ozon/WB/... + external config]
  REG -->|fallback| GEN[marketplaces.clean_url generic]
  AMZ -->|non-product path| GEN
  SVC -->|fetch| FET[fetcher: SSRF, limits, cassettes transport]
  SVC -->|is_challenge| SIG[CHALLENGE_SIGNATURES + amazon]
  SVC -->|extract| PAR[parser.HtmlMetadataExtractor]
  PAR -->|generic cascade| CASC[JSON-LD / OG / Microdata / title]
  PAR -->|only amazon.es, gaps only| AFB[amazon fallback layer]
  PAR -->|store name| REG
```

| Модуль | Изменение | Ответственность |
| ------ | --------- | --------------- |
| `wishenka/items/marketplaces.py` | **Изменяется**: `AmazonEsRule`, always-on `_BUILTIN_RULES`, поиск в `get_rule` | распознавание домена и каноникализация ссылки |
| `wishenka/items/service.py` | **Изменяется**: вызов `MarketplaceRegistry.clean_url`; новые сигнатуры в `CHALLENGE_SIGNATURES` | интеграция очистки и anti-bot |
| `wishenka/items/parser.py` | **Изменяется**: Amazon-fallback-слой извлечения, валюта по умолчанию | извлечение полей |
| `wishenka/items/rules_config.py`, `fetcher.py`, `ssrf.py`, `preview_cache.py`, `models.py`, `schemas.py`, БД/миграции, UI | **Не меняются** | — |
| `tests/cassettes/marketplaces/amazon_es_{product,antibot}.yaml`, `tests/test_amazon_es_support.py` | **Новые** | регрессионные тесты и фикстуры |
| `doc/dev/items.md` | Обновляется на Шаге 8 | документация |

Зависимости: `service -> marketplaces -> parser.extract_domain` (как сейчас); `parser -> marketplaces` лениво (как сейчас, в `derive_store_name`). Новых зависимостей между пакетами и внешних библиотек нет (используются `re`, `urllib.parse`, `BeautifulSoup`).

### Паттерны и обоснование

- **Strategy/Registry** (существующий `MarketplaceRule` Protocol) — Amazon.es добавляется как ещё одно правило; интерфейс не меняется.
- **Always-on встроенные правила** (`_BUILTIN_RULES`) консультируются в `get_rule` **до** правил снимка. Обоснование: внешний файл заменяет базовые правила и `ConfiguredMarketplaceRule` не умеет специальную очистку/точное совпадение; без этого поддержка Amazon.es исчезала бы в окружениях с `marketplace_rules_path`. Не затрагивает `register()`/`reset_to_defaults()`. Альтернативы отвергнуты: (а) добавить в `_DEFAULT_RULES` — пропадает при внешнем файле; (б) расширить схему `MarketplaceRuleConfig` полем «тип очистки» — изменение публичной схемы конфигурации вне области.
- **Allowlist-каноникализация** вместо blocklist — устойчиво к новым трекинг-параметрам.
- **Fallback-слой по домену, а не новый каскад для всех** — исключает риск регрессии для остальных магазинов и скорости их превью.

### `AmazonEsRule` (`marketplaces.py`)

```python
class AmazonEsRule(BaseMarketplaceRule):
    domains = ("amazon.es",)
    store_name = "Amazon"
    store_icon_url = None
    def matches(self, domain: str) -> bool: ...   # ровно amazon.es после срезания www.; поддомены НЕ матчатся
    def clean_url(self, url: str) -> str: ...
```

Правила `clean_url`:

1. Разобрать `urlsplit`; если хост (без `www.`, без порта/userinfo, lower) не ровно `amazon.es`, либо путь не содержит товарную форму, либо любой сбой разбора -> `return super().clean_url(url)` (т.е. текущая общая очистка; ничего не теряем).
2. Товарная форма — регэксп по пути (регистронезависимо для `dp`/`gp/product`): `^/(?:[^/]+/)*?(?:dp|gp/product)/(?P<asin>[A-Za-z0-9]{10})(?=/|$)`. Покрывает `/dp/A`, `/gp/product/A`, `/<slug>/dp/A`, `/-/en/<slug>/dp/A`, `/dp/A/ref=...`. ASIN копируется как есть (регистр не меняется — «не искажается»).
3. Результат: `https://www.amazon.es/dp/<ASIN>` + (если во входной query есть `th` и/или `psc`) `?th=<v>&psc=<v>` в фиксированном порядке `th`, `psc`; значения копируются как есть; fragment удаляется. Идемпотентность: канонический вход проходит те же шаги и даёт ту же строку.
4. Схема приводится к `https` (канонический единый вид), хост — к `www.amazon.es`.
5. Логирование: событие `marketplace_url_cleaned` (как в общей `clean_url`) с именами удалённых параметров, **без значений** и без полной ссылки (нефункциональное требование).

`MarketplaceRegistry.get_rule`: сначала перебор `_BUILTIN_RULES`, затем правила снимка. Остальной код (`MarketplaceRegistry.derive_store_name`, `clean_url`) работает без изменений.

**Приоритет названия магазина (механизм).** Проверено по коду: `derive_store_name(base_url, og_site_name, brand)` (`parser.py:363`) сейчас возвращает `og_site_name`, затем `brand`, затем реестр, затем `KNOWN_STORES`. С `og_site_name`/`brand` она вызывается **только** из `HtmlMetadataExtractor.extract` (`parser.py:600`); остальные вызовы (`service.py:168,335,429`, `fetcher.py:521`) передают лишь URL и идут через реестр, поэтому для них приоритет не важен и они сразу дают «Amazon». Для Amazon.es `og:site_name` обычно «Amazon.es», а требование US-1 — всегда «Amazon». Решение: **маркер-атрибут на правиле**. В `BaseMarketplaceRule` добавляется класс-атрибут `store_name_overrides_page: bool = False` (для всех существующих и конфигурируемых правил остаётся `False`), `AmazonEsRule` ставит `True`. В начале `parser.derive_store_name` (до проверки `og_site_name`) выполняется ленивый (как сейчас) вызов `MarketplaceRegistry.get_rule(base_url)`; если правило найдено и `getattr(rule, "store_name_overrides_page", False)` истинно, возвращается `rule.store_name`; иначе выполняется прежняя логика без изменений (`og_site_name` -> brand -> реестр -> `KNOWN_STORES`). Сигнатура `derive_store_name` и контракт `MarketplaceRule` Protocol не меняются (`getattr` с дефолтом, внешние/сторонние правила без атрибута ведут себя как раньше). Для других маркетплейсов (Ozon, WB, Яндекс Маркет, Авито, Мегамаркет, `ConfiguredMarketplaceRule`, Amazon.com/.de/.co.uk/.co.jp через `KNOWN_STORES`) naming не меняется: `og_site_name` по-прежнему побеждает; guard-тест п.11 это фиксирует. `m.amazon.es`/`smile.amazon.es` правилом не матчатся, значит и у них прежнее поведение.

### Подключение в сервисе (`service.py`)

`target_url = clean_url(raw_link)` -> `target_url = MarketplaceRegistry.clean_url(raw_link)`. Для всех существующих правил результат идентичен (их `clean_url` делегирует общей функции); для неизвестных доменов реестр также вызывает общую `clean_url`. Кэш-ключ, SSRF-проверка credentials и `sanitize_link` остаются как есть; порядок «fail closed до очистки» не меняется. Импорт `clean_url` в `service.py` остаётся при необходимости/удаляется по результату линтера; `cassettes.py` на общей `clean_url` не переводится (ему нужна только нормализация для сопоставления, канонические URI cassette одинаковы в обеих функциях).

### Извлечение данных (`parser.py`)

Общий каскад остаётся первым. Для домена `amazon.es` (определяется через `extract_domain(base_url)` и правило реестра, не по подстроке) добавляется шаг **после** Microdata и **до** стандартного HTML-fallback, заполняющий только пустые поля:

- **title**: `#productTitle` (текст), затем `og:title`/`<title>` (общий путь). Суффикс «Amazon.es: ...» из `<title>` очищается; если остался только «Amazon.es»/пусто — title не подставляется.
- **price**: основная цена — первый элемент `span.a-price:not(.a-text-price) span.a-offscreen` внутри основного блока цены (`#corePrice_feature_div`, `#corePriceDisplay_desktop_feature_div`, `#apex_desktop`), текст парсится существующим `parse_decimal_price`. Если найдено несколько **разных** значений в основном блоке или это диапазон (две цены через « - »/«–»), цена не подставляется (`None`) — требование DoD 2.4. Зачёркнутые/«precio recomendado» (`a-text-price`, `data-a-strike`), рассрочка («al mes») и цены из рекомендаций/блоков «Otros vendedores» не учитываются.
- **image**: `#landingImage` (`data-old-hires`, затем `src`), иначе `og:image`; проходит через `urljoin`. Значение с `data:`-схемой отбрасывается.
- **currency**: явная валюта со страницы (`priceCurrency`, символ в тексте цены) побеждает; при отсутствии — `EUR` для Amazon.es (без пересчёта чужой валюты).

Селекторы — это **допущения о разметке**, т.к. реальные ответы недоступны без обхода anti-bot; они фиксируются синтетическими cassettes. **Явно: селекторы рассчитаны на desktop-разметку**, а общие заголовки fetcher (мобильный iPhone UA, `Accept-Language: ru-RU`) могут отдавать Amazon.es мобильную разметку/другой язык, где `#corePrice_feature_div`, `#apex_desktop` и т.п. отсутствуют. **Выбрано: не расширять fallback мобильными контейнерами цены, а зафиксировать ограничение** — записью в техдолг Шага 7 (проверить разметку на реальных ответах, при необходимости добавить мобильные селекторы или Amazon-специфичные заголовки) и заметкой в `doc/dev/items.md` (Шаг 8). Следствие при несовпадении разметки: поля остаются пустыми (деградация), неверная цена не подставляется. Любое исключение внутри fallback-слоя перехватывается и логируется (`event: amazon_fallback_skipped`), результат — поля остаются пустыми (деградация, не ошибка).

Валюта по умолчанию: **проверено, `DEFAULT_CURRENCY = "RUB"`** (`wishenka/currency.py:3`), поэтому без явной валюты на странице карточка Amazon.es получила бы RUB (неверно). Для Amazon.es EUR передаётся явно как значение по умолчанию (необязательный параметр `default_currency` в `normalize_currency`/месте вызова в `extract`, для остальных магазинов остаётся `DEFAULT_CURRENCY`); глобальный дефолт не меняется. Красный тест: цена без символа/кода валюты на Amazon.es -> `EUR`.

### Anti-bot

В `CHALLENGE_SIGNATURES` добавляются Amazon-специфичные подстроки (в нижнем регистре): `validatecaptcha`, `api-services-support@amazon`, `/errors/validatecaptcha`, `enter the characters you see below`, `introduce los caracteres` (набор уточняется по синтетической фикстуре Шага 3). Они появляются только на страницах проверки Amazon, поэтому на других магазинах не срабатывают. Статусы 403/429/503 уже обрабатываются штатно; деградация сохраняет `store_name="Amazon"` и очищенную ссылку (магазин и ссылка определяются без получения страницы, т.к. `store_name`/`safe_target_url` вычисляются до сети).

Известный существующий риск, **вне области**: подстрока `"waf"` в `CHALLENGE_SIGNATURES` совпадает со словами `waffle`/`wafer` и т.п. в HTML обычной товарной страницы -> ложный `anti_bot_challenge`. Для Amazon.es это вероятнее из-за объёма HTML и каталога товаров. Не меняем (расширение/сужение влияет на все магазины и сигнатуры других магазинов). **Явно принятый остаточный риск для этой задачи** (автономный прогон, подтверждение пользователя недоступно): ложные срабатывания `waf` на Amazon.es допускаются; на Шаге 7 обязательно создаётся запись техдолга (сужение сигнатуры `waf`, например до границ слова/контекста challenge-страницы, с регрессионной проверкой всех магазинов). Для других магазинов ничего не меняется. Дополнительно добавляем в тест товарной cassette проверку, что фикстура не содержит ни одной сигнатуры.

### Безопасность и ограничения (без ослабления)

Не изменяются: SSRF-политика и DNS-проверки, лимиты `DEFAULT_TIMEOUT` (4.0/2.0 с), лимит размера ответа, отказ от cookies/authorization, `PreviewCache`, обработка редиректов (редирект на другой хост проходит ту же `validate_url`). Канонический хост всегда `www.amazon.es` — открытых пользователем ссылок на другие хосты правило не создаёт (иной хост -> общая очистка). В журналах нет значений query и полных ссылок.

### Интерфейсы

Публичный контракт `MarketplaceRule` и сигнатуры `MarketplaceRegistry.get_rule/clean_url/derive_store_name`, `ItemPreviewService.fetch_preview`, `ExtractedMetadata`, `ItemPreviewDTO` — **без изменений**. Новое публичное: `AmazonEsRule` (экспорт в `__all__` `marketplaces.py`). Формат конфигурации правил, API, UI, модель данных и миграции — не меняются.

### Влияние на другие магазины и риски

| Риск | Митигация |
| ---- | --------- |
| Смена `clean_url` -> `MarketplaceRegistry.clean_url` в сервисе затронет все магазины | Для существующих правил `clean_url` делегирует общей функции; guard-тест сравнивает результат до/после на таблице ссылок Ozon/WB/Яндекс/Авито/Мегамаркет/Amazon.com/.de/.co.uk/.co.jp и неизвестных доменов. Дополнительная стоимость — один перебор 6 правил (O(n), незначима). |
| Поддомены `.amazon.es` | Точное совпадение в `matches`; тесты `m.amazon.es`/`smile.amazon.es`. `KNOWN_STORES` не расширяется. |
| Потеря варианта | Сохраняются `th`, `psc`; ASIN в пути не меняется; тесты на ссылки с вариантом. |
| Неверная цена (диапазон, несколько предложений) | Консервативное правило: неоднозначно -> `None`. |
| Anti-bot с 200 OK без сигнатуры | Новые сигнатуры + тест; если сигнатуры нет, а полезных полей нет — карточка остаётся с пустыми полями (деградация). |
| Ложное срабатывание `waf` | Принятый остаточный риск этой задачи; запись техдолга на Шаге 7; другие магазины не затрагиваются. |
| Хрупкость селекторов Amazon | Fallback только заполняет пустые поля, деградирует тихо; ограничение в документации. |
| Accept-Language `ru-RU` и мобильный UA могут давать другую разметку/язык | Заголовки общие, не меняются (требование «не менять ограничения»); desktop-селекторы могут не совпасть с мобильной разметкой — принятое ограничение, техдолг Шага 7 + заметка в `doc/dev/items.md`; фиксируется в документации; фикстуры не завязаны на язык интерфейса, кроме сигнатур капчи на en/es. |

## Q&A

- **Q: Достаточно ли добавить Amazon.es в реестр маркетплейсов (рекомендация Jira)?**
  A: Нет. Реестр добавляется, но `ItemPreviewService` вызывает общую `clean_url`, а не `MarketplaceRegistry.clean_url`, поэтому на том же шаге меняется вызов в сервисе. Без этого правило очистки не сработало бы в production.
- **Q: Почему не `KNOWN_STORES`/`ConfiguredMarketplaceRule`?**
  A: Оба механизма матчат поддомены (`m.amazon.es`), что нарушает DoD п.1/4; `ConfiguredMarketplaceRule` ещё и не умеет специальную очистку и пропадает при внешнем файле правил.
- **Q: Какие данные ссылки несут вариант?**
  A: Дочерний ASIN в пути и параметры `th`/`psc`; они сохраняются, остальное удаляется (allowlist). Основано на публичной структуре URL Amazon, без реальных ответов; закрепляется тестами.
- **Q: Нужен ли браузерный рендеринг/отдельный fetcher?**
  A: Нет; текущий SSRF-транспорт и лимиты не меняются, anti-bot -> штатная деградация.
- **Q: Достаточно ли JSON-LD/OG?**
  A: Для Amazon нельзя рассчитывать; добавлен ограниченный Amazon-fallback-слой для пустых полей. Достоверно подтвердить разметку на реальных ответах нельзя (anti-bot, обход вне области), фикстуры синтетические по документированным образцам и помечаются как такие.
- **Q: Какое каноническое имя магазина?**
  A: «Amazon» (в `KNOWN_STORES` оно уже такое для других доменов); для Amazon.es приоритет над `og:site_name` («Amazon.es»).
- **Q: Какая валюта по умолчанию?**
  A: Явная со страницы; иначе EUR для Amazon.es без пересчёта.
- **Q: Что с http-ссылками и `smile.amazon.es`/`m.amazon.es`?**
  A: `http://(www.)amazon.es` приводится к `https://www.amazon.es`; поддомены вне области, поведение прежнее.
- **Q: Открытые вопросы для ревью.**
  A: (1) always-on встроенное правило, не отключаемое внешним файлом — подтвердить; (2) приведение к `https://www.amazon.es/dp/<ASIN>` как единой канонической формы; (3) допустимость Amazon-селекторов fallback-слоя без проверки на живой странице; (4) ложное срабатывание сигнатуры `waf` явно принято как остаточный риск этой задачи (автономный прогон, без подтверждения пользователя) с обязательной записью техдолга на Шаге 7 — подтвердить; (5) desktop-селекторы Amazon при мобильном UA — ограничение фиксируется как техдолг Шага 7 + заметка в `doc/dev/items.md`, мобильные селекторы не добавляются — подтвердить.
- Ссылки: `ai-tasks/WISHENKA-410/10-requirements.md`, `ai-tasks/WISHENKA-98/10-requirements.md`, `doc/dev/items.md` (разделы 2, Cassette Testbench), `wishenka/items/{marketplaces,parser,service,rules_config,cassettes,fetcher}.py`.
