# WISHENKA-411: Поддержка парсинга AliExpress при автозаполнении карточки желания

## Research

Применяются `lsr-python` (типизация, `pytest.mark.timeout`, логирование) и паттерн соседней задачи WISHENKA-410 (Amazon.es, коммит `1c83047`, `ai-tasks/WISHENKA-410/20-architecture.md`). Все утверждения ниже проверены на текущем коде (`.venv/bin/python`, чтение файлов) и привязаны к местам в коде.

### Проверка допущений Шага 1 по текущему коду

| Допущение / факт | Результат проверки | Источник |
| ---------------- | ------------------ | -------- |
| AliExpress известен только как имя магазина для `aliexpress.ru` и `aliexpress.com`, правил очистки нет | **Подтверждено и уточнено.** `KNOWN_STORES` содержит `aliexpress.ru`, `aliexpress.com`; сопоставление идёт по `domain == known or domain.endswith("." + known)`, поэтому «AliExpress» получают ВСЕ поддомены (`ru.`, `www.ru.`, `m.`, `a.`, `es.`...). В реестре маркетплейсов правила нет (`get_rule` -> `None`). | `parser.py:156-157`, `parser.py:398-400`, `marketplaces.py:306-333` |
| Ссылки не приводятся к чистому виду | **Подтверждено.** Общая `clean_url` удаляет только известный трекинг (`utm_*`, `clid`, ...); `spm`, `pdp_npi`, `gatewayAdapt`, `algo_pvid`, `aff_fcid` и `sku_id` остаются, хост и путь не нормализуются, `ru.aliexpress.com/item/ID.html` и `aliexpress.ru/item/ID.html` остаются разными ссылками. Прогон на синтетической ссылке: результат отличается от входа только удалением `utm_source`. | прогон `MarketplaceRegistry.clean_url`, `marketplaces.py:34-77` |
| Автозаполнение работает «в общем виде» | **Частично.** Общий каскад JSON-LD -> OpenGraph -> Microdata -> `<title>` работает для любого домена. Синтетическая страница с `og:title`, `og:image`, `product:price:amount=12.34` даёт title/image/price, но `currency="RUB"` (подставлен `DEFAULT_CURRENCY`, `wishenka/currency.py:3`): число без валюты с «чужой» валютой по умолчанию, это нарушает DoD п. 2. | `parser.py:554-672`, `parser.py:723-727`, прогон `HtmlMetadataExtractor.extract` |
| `service.fetch_preview` использует реестр для очистки | Да (после 410): `target_url = MarketplaceRegistry.clean_url(raw_link)`. Отдельно вызывать/менять очистку в сервисе не нужно. | `service.py:169` |
| Правило реестра матчит только точные хосты | Не для `BaseMarketplaceRule.matches` (матчит любые поддомены, `marketplaces.py:106-115`). `get_rule` к тому же **срезает `www.`** перед `matches` (`marketplaces.py:317-318`, `extract_domain` тоже, `parser.py:358`). Следствие: `www.ru.aliexpress.com` после среза превращается в `ru.aliexpress.com` и совпал бы с правилом для `ru.aliexpress.com`, хотя по DoD п. 1 он вне области. Для Amazon.es такой проблемы не было. Нужен механизм различения «сырого» хоста (см. Архитектуру). | `marketplaces.py:306-333` |
| Редиректы | `_stream_and_read` вызывает `client.stream(..., follow_redirects=True)`; каждый запрос и редирект проходит `_validate_request` -> `validate_url` (SSRF, запрет credentials, отбрасывание cookie). Но **итоговая страница после редиректа извлекается безусловно**: если `aliexpress.com/item/ID.html` редиректит на `login.aliexpress.com`, главную, страницу ошибки или `/_____tmd_____/punish`, `HtmlMetadataExtractor.extract` разбирает ту страницу (с `base_url=response_url`), а `derive_store_name(response_url)` и `DEFAULT_CURRENCY` дают «AliExpress»/RUB. Сейчас нет проверки «мы остались на том же товаре». | `fetcher.py:102-110`, `fetcher.py:~394`, `service.py:~433-482` |
| Anti-bot | `CHALLENGE_SIGNATURES` — подстроки по всему HTML (`service.py:40-69`) плюс статусы 403/429/503 (`service.py:341-345`). Сигнатур AliExpress нет. Широкая `waf` даёт ложные срабатывания (WISHENKA-444). | `service.py` |
| Валюта в DTO | `ExtractedMetadata.currency: str = DEFAULT_CURRENCY` и `ItemPreviewDTO.currency: str = DEFAULT_CURRENCY` — не `Optional`. Значение «пустая валюта» сейчас невыразимо. Шаблон `item_preview_card.html` показывает цену и валюту только при `preview.price is not none` (`:49-51`), скрытое поле `currency` использует `preview.currency or DEFAULT_CURRENCY` (`:8`, уже безопасно для `None`). `gifted_view.py:69` тоже использует `item.currency or DEFAULT_CURRENCY`. | `models.py:34`, `schemas.py:20`, шаблон |
| Разбор валюты | `extract_currency` для `$`: `US $12.34`, `R$ 12`, `A $12`, `C$12`, `12,34 $` все дают `USD` (через цикл по символам); `¥ 100` даёт `CNY`; `$` и `¥` присутствуют и в `CURRENCY_MAP` как точные совпадения. Значит «`$` без однозначного кода» сейчас молча превращается в USD. DoD п. 2 требует считать такую валюту неоднозначной. | `parser.py:273-303`, `parser.py:131-141`, прогон |
| Цены форматов RU/INT | `1 234,56 руб.` -> 1234.56 RUB, `₽ 1 234` -> 1234.0 RUB, `US $12.34` -> 12.34, `12,34 €` -> 12.34 EUR. Новый разбор чисел не нужен. | прогон `parse_decimal_price`, `extract_currency` |
| Агрегированные/множественные офферы | `_extract_offer_pricing` берёт **первую** валидную цену списка офферов и `lowPrice` у `AggregateOffer`. Для DoD «несколько цен/диапазон -> цена пустая» этого недостаточно. | `parser.py:762-860` |
| Тестовая инфраструктура | `python -m wishenka.items.cassettes --verify` обходит все `*.yaml` каталога, `product` не должен деградировать и должен иметь `title`, `antibot` обязан деградировать; цель — `interactions[0].request.uri` через полный `ItemPreviewService.fetch_preview`. Тест `tests/test_marketplace_cassettes.py:72` запускает `--verify` по реальному каталогу, т.е. каждая новая cassette влияет на уже существующий тест. | `cassettes.py:735-790`, `tests/test_marketplace_cassettes.py:72` |
| Потребители `fallback_reason` | Нигде в `wishenka/web` (шаблоны/роуты) значение `fallback_reason` не ветвится; это свободная строка в `ItemPreviewDTO` (`schemas.py:24`). Новые значения не ломают UI. | grep по `wishenka/` |

### Какие данные ссылки несут товар и вариант (вопрос Шага 1)

Реальные страницы AliExpress получить без обхода защиты нельзя (требование Шага 1: обход вне области), поэтому вывод основан на общеизвестной структуре ссылок и подтверждён поиском по открытым источникам лишь частично (формат `https://<региональный-хост>/item/<id>.html`; `sku_id` описывается как идентификатор SKU, то есть цвета/размера, отдельно от идентификатора товара; существует региональный параметр шлюза). Источники: документация сторонних API/скрейперов (`developers.oxylabs.io/api-targets/e-commerce/aliexpress`, `brightdata.com/products/insights/sku-tracker/aliexpress`, `browserless.io/skills/aliexpress.com`). Это **допущение, фиксируемое тестами как контракт**, а не проверенный на проде факт.

- **Товар**: числовой идентификатор в пути `/item/<id>.html`. Известные формы: `/item/<id>.html` (современная; идентификаторы вида `1005…`, 13-16 цифр; legacy `32…`, `40…`), `/item/<slug>/<id>.html` (устаревшая), `/i/<id>.html`. Идентификатор — единственная часть, определяющая товар; он общий для региональных хостов (допущение).
- **Вариант (предложение)**: параметр `sku_id` (числовой). Принимается и алиас `skuId` (регистронезависимо), в канонической форме всегда `sku_id`. Параметр `skuAttr` (старый формат со строкой `14:200003528#...`) **не поддерживается** (непроверяемый формат значения, риск искажения при копировании): ссылка с `skuAttr` теряет выбор варианта; это принятое ограничение с записью техдолга Шага 7 (см. «Остаточные риски»).
- **Регион/язык**: региональный хост и параметры вроде `gatewayAdapt` (`glo2esp`, `glo2rus`...) — язык/регион, а не товар/вариант; в каноническую форму не входят.
- **Шум** (удаляется): `spm`, `pdp_npi`, `pdp_ext_f`, `algo_pvid`, `algo_exp_id`, `aem_p4p_detail`, `aff_*`, `sk`, `sourceType`, `channel`, `pvid`, `scm`, `_t`, `src`, `curPageLogUid`, `utparam-url`, `afSmartRedirect`, `dp_` и любые другие, кроме `sku_id`. Подход **allowlist** (оставляем только `sku_id`), как для `th`/`psc` в Amazon.es: список мусора у AliExpress открыт и растёт.
- **Нетоварные ссылки** на разрешённых хостах (главная, `/w/wholesale-*.html`, `/category/...`, `/store/<id>`, `/gcp/...`, `/af/...`, `/p/...`): не совпадают с регэкспом товарного пути.

### Каноническая форма и региональный коллапс

Решение: каноническая форма `https://www.aliexpress.com/item/<id>.html[?sku_id=<n>]`. Все пять хостов (`aliexpress.com`, `www.aliexpress.com`, `ru.aliexpress.com`, `aliexpress.ru`, `www.aliexpress.ru`), любая форма пути (`/item/<id>.html`, `/item/<slug>/<id>.html`, `/i/<id>.html`) и любая схема (`http`/`https`, регистр хоста) сводятся к ней. Обоснование выбора хоста `www.aliexpress.com`: международный домен, идентификатор товара в пути общий; расхождения по региону (валюта, доступность) определяет сам магазин по геолокации посетителя и перенаправлением на хост из разрешённого перечня (см. «Редиректы»), а не нашей очисткой. **Остаточный риск, на подтверждение ревью:** часть товаров, возможно, существует только на `aliexpress.ru` (отдельный каталог), тогда каноническая ссылка может вести на другой/отсутствующий товар. Альтернатива (канонический хост `aliexpress.ru`) симметрична и не лучше обоснована; требование DoD п. 1 допускает только ОДНУ каноническую форму, поэтому делается явный выбор и фиксируется техдолг (проверить на реальных данных).

Идемпотентность: канонический вход проходит те же шаги и даёт ту же строку (проверка — тест).

### Нужен ли браузерный рендеринг / отдельный fetcher

Нет. Пайплайн `httpx` + SSRF-транспорт не меняется (Шаг 1: рендеринг и обход защиты вне области).

### Достаточно ли структурированной разметки и нужен ли AliExpress-fallback-слой (решение)

Без реальных ответов выбор разметки непроверяем. Известно по открытым описаниям скрейперов, что товарные страницы AliExpress в основном рендерятся скриптом, а данные лежат во встроенном JSON приложения; стабильные HTML-селекторы (как `#productTitle` у Amazon) мне не известны и проверить их нельзя. **Решение: слой разметки (аналог `_amazon_fallback`) для AliExpress НЕ добавляется.** Используется только существующий общий каскад (JSON-LD, OpenGraph, Microdata). Причины: (1) выдуманные селекторы дали бы недостоверный «контракт» и ложное чувство поддержки; (2) 410 уже оставил отдельный техдолг по Amazon-ветвлениям в общем извлекателе (WISHENKA-450), не наращиваем его; (3) деградация безопасна: если общий каскад не нашёл поле, оно остаётся пустым для ручного ввода (DoD п. 2). Оценка встроенного JSON страницы — отдельная задача после появления реальных ответов (техдолг Шага 7).

**Фикстуры синтетические.** Реальные ответы AliExpress, вероятно, защищены от автоматических запросов; обход не предпринимается, живой запрос в Шагах 3-4 не делается. Cassettes пишутся вручную по задокументированным типовым структурам (OpenGraph + JSON-LD `Product`) и по ожидаемому виду защитных ответов, что явно фиксируется комментарием в заголовке каждого файла.

## Implementation Plan

Малые вертикальные срезы, каждый с тестами:

1. **Правило и каноникализация ссылок** (`marketplaces.py`): класс `AliExpressRule` в `_BUILTIN_RULES`; в `BaseMarketplaceRule` добавляются только нужные AliExpress декларативные атрибуты/хуки (`strict_pricing`, `requires_product_url`, `matches_host`, `product_identity`); точное сопоставление хоста по «сырому» хосту в `get_rule`. `AmazonEsRule` и `_is_amazon_es` не трогаются.
2. **Валюта и цена** (`parser.py`, `models.py`, `schemas.py`): `extract_currency(..., allow_ambiguous_symbols)`, `explicit_currency`, `_offers_price_is_ambiguous`, режим `strict_pricing`; `currency` становится `str | None`; один новый хелпер `_lookup_rule` в парсере только для получения `strict_pricing` (код и тесты WISHENKA-410 не меняются).
3. **Нетоварные ссылки и редиректы** (`service.py`): проверка идентичности товара до и после получения страницы по хуку правила.
4. **Anti-bot** (`service.py`): сигнатуры AliExpress в `CHALLENGE_SIGNATURES`.
5. **Cassettes и тесты** (`tests/cassettes/marketplaces/aliexpress_{product,antibot}.yaml`, `tests/test_aliexpress_support.py`) — **пишутся ПЕРВЫМИ, на Шаге 3** (порядок: Шаг 3 красные тесты и cassettes -> Шаг 4 срезы реализации 1-4); номер «срез 5» — лишь позиция в списке, а не «тесты после реализации».
6. **Документация** (`doc/dev/items.md`, Шаг 8).

**Mandatory — Failing Repro (Шаг 3).** Красные автоматические тесты до production-кода, без сети. Все значения «до задачи», которыми закрепляются guard-утверждения (п. 2, 11, 24), автор Шага 3 измеряет на НЕИЗМЕНЁННОМ коде и записывает в тест литералами, а не выводит из желаемого поведения.

- **Файл**: `tests/test_aliexpress_support.py`, по образцу `tests/test_amazon_es_support.py` (`pytestmark = pytest.mark.timeout(15)`, автофикстура `_offline_dns` подменяет `wishenka.items.fetcher.resolve_and_validate_host` и вызывает `clear_dns_cache()`, хелперы `_service_for(html, url)`, `cassette_replay_routes`, `offline_replay_route`, `PreviewTransportConfig`). Тесты правила, очистки и парсера работают на уровне реестра/экстрактора (`MarketplaceRegistry`, `HtmlMetadataExtractor.extract`), где сервисная проводка не является предметом проверки; сервис включается только там, где проверяется именно проводка (пункты 3, 16-22).
- **Константы**: `PID = "1005005123456789"`, `SKU = "12000032123456"`, `CANON = f"https://www.aliexpress.com/item/{PID}.html"`, `CANON_SKU = f"{CANON}?sku_id={SKU}"`, пять разрешённых хостов `IN_SCOPE_HOSTS`.
- **Нумерованные утверждения** (желаемое поведение; падают на текущем коде, если не помечено «guard»):

  **Хосты и область**
  1. Для каждого из пяти хостов (`aliexpress.com`, `www.aliexpress.com`, `ru.aliexpress.com`, `aliexpress.ru`, `www.aliexpress.ru`) `MarketplaceRegistry.get_rule(f"https://{host}/item/{PID}.html")` не `None`, `MarketplaceRegistry.derive_store_name(url) == "AliExpress"`; `get_rule("aliexpress.ru")` (голый домен) тоже находит правило.
  2. Guard области (зелёный до и после; закрепляются ТОЧНЫЕ ТЕКУЩИЕ значения, измеренные автором Шага 3 на неизменённом коде; ниже приведены значения, измеренные при проектировании через `.venv/bin/python` на `https://<host>/item/1005005123456789.html?spm=x`). Для всех хостов ниже `get_rule(url) is None` (для `www.ru.aliexpress.com` — также голым доменом) и `MarketplaceRegistry.clean_url(url)` равен общей очистке (на этом входе — без изменений входной строки, `spm` общая очистка не удаляет). Хосты делятся на две группы по `derive_store_name(url)` из `wishenka.items.parser`:
     - **(A) сейчас «AliExpress» по суффиксному совпадению `KNOWN_STORES`** (`domain.endswith("." + known)`): `www.ru.aliexpress.com`, `www.www.aliexpress.com` (измерено: `get_rule(url) is None`, `clean_url(url)` возвращает вход без изменений `https://www.www.aliexpress.com/item/1005005123456789.html?spm=x`), `m.aliexpress.com`, `a.aliexpress.com`, `es.aliexpress.com`, `fr.aliexpress.com`, `login.aliexpress.com`, `star.aliexpress.com`. Утверждение: `derive_store_name(url) == "AliExpress"` (литерал, поведение не меняется), т.е. вне-областные поддомены по-прежнему получают имя магазина, но не правило.
     - **(B) сейчас сырой домен** (в `KNOWN_STORES` не совпадают): `aliexpress.us` -> `"aliexpress.us"`, `notaliexpress.com` -> `"notaliexpress.com"`, `aliexpress.com.evil.example` -> `"aliexpress.com.evil.example"`. Утверждение: значение равно этому литералу (НЕ «AliExpress»), поведение не меняется.
     Дополнительно для обеих групп: `HtmlMetadataExtractor.extract(html, base_url=url)` для страницы с ценой без валюты возвращает `currency == "RUB"` (измерить на неизменённом коде), и `ItemPreviewService.fetch_preview` не вызывает проверку идентичности (страница обрабатывается как раньше; для `m.aliexpress.com/item/{PID}.html` ожидается `is_fallback is False` при нормальной странице). Автор Шага 3 обязан зафиксировать литералы именно по неизменённому коду, а не по желаемому результату; формулировка «все вне-областные хосты дают AliExpress» была бы неверна.

  **Каноническая форма и очистка**
  3. Таблица `MarketplaceRegistry.clean_url` -> `CANON` для: `/item/{PID}.html`, `/item/{PID}.html/`, `/item/some-slug/{PID}.html`, `/i/{PID}.html`, с любым из пяти хостов, с добавками `spm=a2g0o.productlist`, `pdp_npi=4`, `gatewayAdapt=glo2esp`, `algo_pvid=x`, `aff_fcid=y`, `utm_source=z`, `_t=1`, `sk=1`, `sourceType=2`, `channel=c`, а также с фрагментом `#reviews`.
  4. Вариант: вход с `?sku_id={SKU}&spm=x&gatewayAdapt=glo2rus` -> `CANON_SKU`; вход с `?skuId={SKU}` и `?SKU_ID={SKU}` -> `CANON_SKU` (алиас, регистр); для каждого из пяти хостов один и тот же результат; нечисловое или пустое значение (`sku_id=abc`, `sku_id=`) -> `CANON` без параметра; несколько `sku_id` -> берётся первое числовое.
  5. Региональный коллапс: ссылки на один товар с разных хостов из п. 1 и с разными шумовыми параметрами дают РОВНО ОДНУ строку (множество результатов из одного элемента), для варианта и без.
  6. Идемпотентность: `clean(clean(u)) == clean(u)` для всех строк таблиц п. 3-5; `clean(CANON) == CANON`, `clean(CANON_SKU) == CANON_SKU`.
  7. Нормализация схемы/хоста: `http://aliexpress.ru/item/{PID}.html`, `HTTPS://WWW.ALIEXPRESS.COM/item/{PID}.html`, `https://ru.aliexpress.com/item/{PID}.html?x=1#f` -> `CANON`; идентификатор не искажается (цифры копируются как есть, нет усечения и нет преобразования в число; `0`-префиксы сохраняются).
  8. Нетоварные ссылки на разрешённых хостах (`/`, `/wholesale?SearchText=x`, `/w/wholesale-phone.html`, `/category/100003109/dresses.html`, `/store/1234567`, `/p/foo/index.html`, `/item/abc.html`, `/item/{PID}.txt`, `/gcp/campaign?productIds={PID}`, `/af/x.html`): `clean_url` не превращает их в `CANON` (результат равен общей очистке, пригодной для ручного заполнения), `HtmlMetadataExtractor` не вызывается (см. п. 18).
  9. Ссылка с credentials/портом/кривым портом (`https://user:pw@www.aliexpress.com/item/{PID}.html`, `https://www.aliexpress.com:bad/item/{PID}.html`) не падает: `clean_url` возвращает результат общей очистки, исключение не выбрасывается; в логах очистки значений параметров нет (проверка `caplog`: только имена удалённых ключей, события `marketplace_url_cleaned`).

  **Цена и валюта (на уровне `HtmlMetadataExtractor.extract` с `base_url=CANON`)**
  10. JSON-LD `Product` с `offers: {"price": "12.34", "priceCurrency": "USD"}` -> `price == 12.34`, `currency == "USD"`; то же через OpenGraph `product:price:amount`/`product:price:currency`; `"1 234,56 руб."` -> `1234.56`/`RUB`; `"12,34 €"` -> `12.34`/`EUR`; `"₽ 1 234"` -> `1234`/`RUB`; `"US $12.34"` -> `12.34`/`USD`.
  11. Неоднозначная валюта -> ОБА поля пусты: цена без валюты (`"12.34"` без `priceCurrency`), `"$12.34"`, `"12,34 $"`, `"R$ 12"`, `"A $12"`, `"¥ 100"`, нераспознанный код (`priceCurrency="???"`) -> `price is None` и `currency is None`. Guard: тот же ввод на базе `https://www.ozon.ru/...` по-прежнему даёт цену и `currency == "RUB"`/`"USD"` как до задачи (значения зафиксированы в тесте).
  12. Цена без валюты не попадает в карточку на уровне сервиса: `ItemPreviewService.fetch_preview` для такой страницы -> `preview.price is None` и `preview.currency is None`.
  13. Несколько цен -> цена пуста (и валюта пуста): JSON-LD `AggregateOffer` с `lowPrice != highPrice`; `offers` — список из двух разных цен; `priceSpecification` с двумя разными ценами без типа списочной цены. Не считается неоднозначностью: список офферов с одинаковой ценой; `AggregateOffer` с `lowPrice == highPrice`; `priceSpecification` с `priceType` `.../ListPrice`, `.../StrikethroughPrice` или `.../SRP` рядом с актуальной ценой (берётся актуальная, зачёркнутая игнорируется).
  14. Неоднозначность в JSON-LD блокирует цену и из OpenGraph/Microdata (флаг `price_blocked`): страница с `AggregateOffer` (диапазон) и `product:price:amount=9.99` -> `price is None`.
  15. Currency без цены: страница без цены, но с `priceCurrency="USD"` -> `price is None`, `currency is None` (валюта без цены бессмысленна в режиме strict); название/изображение при этом заполняются.

  **Название магазина**
  16. `HtmlMetadataExtractor.extract` для страницы с `og:site_name="AliExpress.ru"` или `brand` на любом из пяти хостов -> `store_name == "AliExpress"` (правило побеждает). Guard: на `https://www.ozon.ru/...` `og:site_name` по-прежнему побеждает; на `m.aliexpress.com` с `og:site_name="AliExpress Mobile"` тоже побеждает `og:site_name` (прежнее поведение).

  **Сервис: проводка, нетоварные ссылки, редиректы, anti-bot**
  17. `fetch_preview` на ссылке с трекингом (`https://ru.aliexpress.com/item/slug/{PID}.html?sku_id={SKU}&spm=x`) возвращает `preview.url == CANON_SKU` и `store_name == "AliExpress"` (запрос идёт на каноническую ссылку: `offline_replay_route` содержит только её).
  18. Нетоварная ссылка на разрешённом хосте (`https://www.aliexpress.com/category/100003109/dresses.html`, `https://aliexpress.ru/`) -> сеть не вызывается (маршрут пуст, обращение дало бы `unknown_route`/`CassetteMissError`; тест проверяет, что исключения нет), `preview.is_fallback is True`, `fallback_reason == "not_a_product_link"`, `store_name == "AliExpress"`, `preview.url` — очищенная ссылка, `title` равен остаточному тексту (не данным страницы), `price is None`, `image_url is None`.
  19. Редиректы. Механизм: `offline_replay_route(responses)`, где `responses: Mapping[str, tuple[int, Mapping[str, str], bytes]]` (`wishenka/items/fetcher.py:203-210`) — словарь «URL -> (статус, заголовки, тело)». Редирект задаётся двумя (и более) записями: `CANON: (302, {"location": "<цель>"}, b"")` и `<цель>: (200, {"content-type": "text/html; charset=utf-8"}, html)`; следование — штатный `follow_redirects=True` транспорта. Каждый хост на пути (исходный и все цели) получает DNS-подмену (см. п. 20). Положительный контроль (зелёный сразу после реализации, красный до неё из-за отсутствия канонизации/правила): `CANON` -> 302 на `https://aliexpress.ru/item/{PID}.html` (разрешённый хост, тот же товар; вариант с хвостовым слешем и трекингом `?spm=x` в `location`) -> `is_fallback is False`, данные извлечены, цена/валюта по п. 10-11. Отрицательные случаи (302 с `CANON` на каждую цель; целевая страница содержит нормальную OG-разметку с ценой): (a) `https://www.aliexpress.com/` (главная / нетоварная страница); (b) `https://login.aliexpress.com/...`; (c) `https://m.aliexpress.com/item/{PID}.html` (хост вне перечня, тот же `PID`); (d) `https://www.aliexpress.com/item/{OTHER_PID}.html` (другой товар); (e) `https://www.aliexpress.com/_____tmd_____/punish` (нетоварная страница защиты) -> `is_fallback is True`, `fallback_reason == "redirected_off_product"`, `url == CANON`, `store_name == "AliExpress"`, данные целевой страницы в карточку не попали, исключения нет. Редирект на `127.0.0.1` — в п. 20.
  20. SSRF на редиректе не ослаблен (guard, зелёный до и после): `CANON` -> 302 с `location: http://127.0.0.1/` завершается `fallback_reason == "ssrf_blocked"` (как для других магазинов); маршрут для `http://127.0.0.1/` в `responses` НЕ добавляется (обращение к цели недопустимо, её запись означала бы, что тест не проверяет блокировку). DNS-подмена по образцу `_offline_dns` из `tests/test_amazon_es_support.py:30-36` (`monkeypatch.setattr("wishenka.items.fetcher.resolve_and_validate_host", resolve)` + `clear_dns_cache()`), но делается РАЗНОСТНОЙ по хосту: подмена `resolve(host, port)` возвращает `["8.8.8.8"]` для КАЖДОГО публичного хоста любого теста редиректов (`www.aliexpress.com`, `aliexpress.ru`, `login.aliexpress.com`, `m.aliexpress.com`) и не маскирует блокировку: для `127.0.0.1` подмена не должна возвращать публичный адрес (литерал-IP отклоняется `validate_url` до разрешения; если разрешение всё же вызвано — возвращается `127.0.0.1`, чтобы SSRF-проверка сработала). Автор Шага 3 проверяет, что именно подмена не превращает случай `127.0.0.1` в «разрешённый», и что красный/зелёный статус теста не зависит от неё.
  21. Anti-bot: (a) cassette `aliexpress_antibot` (403) -> `is_fallback=True`, `fallback_reason="anti_bot_challenge"`, `store_name="AliExpress"`, `url` канонический, заголовок защитной страницы в карточке отсутствует; (b) inline 200 OK с телом, содержащим `x5secdata`/`_____tmd_____`/`baxia-dialog` (каждый вариант отдельно), -> то же; (c) 503 -> `is_fallback=True`. Сигнатуры присутствуют в `CHALLENGE_SIGNATURES` (проверка членства) и не присутствуют в теле product-cassette (`[sig for sig in CHALLENGE_SIGNATURES if sig in body.lower()] == []`, образец из теста 410).
  22. Неполный/пустой ответ: страница с `og:title` без цены -> `is_fallback is False`, `title` есть, `price is None`, `currency is None`; пустое тело `<html></html>` -> без исключения, поля пусты, `store_name == "AliExpress"`.

  **Cassette и совместимость**
  23. Cassette `aliexpress_product` через `cassette_replay_routes`: `is_fallback=False`, `title`, `price` (число), `currency` (из JSON-LD, например `USD`), `image_url`, `store_name == "AliExpress"`, `url == CANON_SKU` для грязного входа с другого хоста.
  24. Совместимость (guard, зелёный до и после): все тесты WISHENKA-410 (`tests/test_amazon_es_support.py`) и тесты прочих магазинов проходят БЕЗ единой правки; таблица `MarketplaceRegistry.clean_url`/`derive_store_name`/`get_rule` для Ozon, Wildberries, Яндекс Маркет, Авито, Мегамаркет, Amazon.es (`https://www.amazon.es/dp/B0ABCD1234?tag=x`), Amazon.com и неизвестного домена совпадает со значениями, измеренными до задачи; `ItemPreviewService` не вызывает проверку идентичности для правил без `requires_product_url` (мок-правило без атрибута, `getattr`-совместимость). Код WISHENKA-410 и его тесты не изменяются.
  25. `ExtractedMetadata()` и `ItemPreviewDTO()` по умолчанию по-прежнему `currency == DEFAULT_CURRENCY` (guard изменения типа); fallback-ответы других магазинов не меняют `currency`.
  26. Валюта на деградированном DTO (зафиксированное и подтверждённое ревью решение, см. «Остаточные риски» п. 4): для AliExpress в сценарии anti-bot (cassette `aliexpress_antibot`, 403) и для `not_a_product_link`/`redirected_off_product`: `preview.price is None` (цена не показывается) и `preview.currency == DEFAULT_CURRENCY` (значение по умолчанию схемы, литерал `"RUB"`, как у всех магазинов; НЕ `None`). Контраст: для разобранной страницы без однозначной валюты (п. 11-12) `preview.currency is None`.

- **Как форсировать падение без внешних зависимостей**: inline-HTML и cassettes, DNS подменён; пока правила нет, п. 1, 3-8, 10-19, 21-23, 26 падают ассертами (`get_rule is None`, нет канонизации, `currency == "RUB"`), п. 2, 20, 24, 25 зелёные «до» и должны остаться зелёными (п. 26 красный до реализации: цена/валюта проверяются на AliExpress-DTO; часть «`currency == DEFAULT_CURRENCY`» уже зелёная).
- **Cassette-план (согласован с `--verify`, `tests/test_marketplace_cassettes.py:72`)**: на Шаге 3 создаются два файла в `tests/cassettes/marketplaces/`: `aliexpress_product.yaml` (`marketplace: aliexpress`, `scenario: product`, `interactions[0].request.uri = CANON_SKU`, ответ 200 с `og:title`, `og:image`, JSON-LD `Product` с одним оффером `price` + `priceCurrency`, без сигнатур anti-bot, без слова из `CHALLENGE_SIGNATURES` вроде `waf`) и `aliexpress_antibot.yaml` (`scenario: antibot`, `uri = CANON`, **статус 403** с телом защитной страницы). Статус 403 выбран намеренно: `--verify` и текущий код (до реализации) уже деградируют на 403 (`service.py:341-345`), поэтому существующий тест `--verify` остаётся зелёным на Шаге 3 (иначе красный тест из-за нового файла был бы вне нашего файла тестов). Вариант 200 OK с `x5secdata`, редиректы и неоднозначные цены проверяются inline в `test_aliexpress_support.py`, а не cassette. Урлы в cassette уже каноничны, поэтому сопоставление через общую `clean_url` (`cassettes.py:449-457`, WISHENKA-453) не ломается. В заголовке файлов: `# Synthetic fixture (WISHENKA-411): hand-written, not recorded from the live site`.
- **Последовательность**: research (этот документ) -> красные тесты + cassettes (Шаг 3, ПЕРВЫМИ, до любого production-кода) -> реализация до зелёного (Шаг 4), срезами 1-4 из списка выше. Закрепляемые п. 2/11/24 значения берутся с неизменённого кода.

## Architecture

### Модули и ответственность

```mermaid
flowchart LR
  UI[Wish form / API] --> SVC[service.ItemPreviewService]
  SVC -->|clean_url| REG[marketplaces.MarketplaceRegistry]
  REG -->|builtin first, raw-host check| ALI[AliExpressRule]
  REG -->|builtin| AMZ[AmazonEsRule]
  REG -->|snapshot rules| SNAP[Ozon/WB/... + external config]
  REG -->|fallback| GEN[generic clean_url]
  ALI -->|non-product or foreign host| GEN
  SVC -->|rule.requires_product_url: product_identity before and after fetch| ALI
  SVC -->|fetch, every redirect SSRF-validated| FET[fetcher]
  SVC -->|is_challenge| SIG[CHALLENGE_SIGNATURES + aliexpress]
  SVC -->|extract| PAR[parser.HtmlMetadataExtractor]
  PAR -->|_lookup_rule: strict_pricing only| REG
  PAR -->|generic cascade only| CASC[JSON-LD / OG / Microdata / title]
  PAR -->|strict_pricing| PRC[price and currency policy]
```

| Модуль | Изменение | Ответственность |
| ------ | --------- | --------------- |
| `wishenka/items/marketplaces.py` | **Изменяется**: `AliExpressRule`, декларативные атрибуты `BaseMarketplaceRule`, проверка «сырого» хоста в `get_rule`, регистрация в `_BUILTIN_RULES`; `AmazonEsRule` НЕ меняется | распознавание хостов, каноникализация, идентичность товара |
| `wishenka/items/parser.py` | **Изменяется**: `extract_currency(allow_ambiguous_symbols)`, `explicit_currency`, `_offers_price_is_ambiguous`, один новый хелпер `_lookup_rule` (только для `strict_pricing`), режим `strict_pricing`; `_is_amazon_es` и Amazon-ветки НЕ меняются | извлечение цены/валюты |
| `wishenka/items/service.py` | **Изменяется**: проверка идентичности товара (источник и итоговый URL), сигнатуры AliExpress | интеграция, деградация |
| `wishenka/items/models.py`, `schemas.py` | **Изменяются**: `currency: str | None = DEFAULT_CURRENCY` (расширение типа; значения по умолчанию прежние) | выражение «валюта пуста» |
| `rules_config.py`, `fetcher.py`, `ssrf.py`, `preview_cache.py`, `cassettes.py`, БД/миграции, шаблоны, UI | **Не меняются** | — |
| `tests/test_aliexpress_support.py`, `tests/cassettes/marketplaces/aliexpress_{product,antibot}.yaml` | **Новые** | регрессионные тесты и фикстуры |
| `doc/dev/items.md` | Обновляется на Шаге 8 | документация |

Зависимости пакетов не меняются: `service -> marketplaces -> parser`, `parser -> marketplaces` лениво (уже существует). **Новых Amazon-подобных особых случаев в общем извлекателе не добавляется; добавляется ровно один ленивый импорт (`MarketplaceRegistry` внутри `_lookup_rule`).** Новая логика подключается через декларативные атрибуты правила (см. ниже); `_is_amazon_es` остаётся как есть; новый хелпер `_lookup_rule` добавляет в `parser.py` ещё один ленивый импорт `MarketplaceRegistry` (с тем же `ImportError` -> `None`), это принятый компромисс (остаточный риск 5, WISHENKA-450; не решается здесь, вклад минимален).

### Паттерны и обоснование

- **Strategy/Registry + always-on встроенные правила** (как в 410): внешний файл правил заменяет базовые правила и `ConfiguredMarketplaceRule` не умеет ни точное сопоставление хоста, ни специальную очистку; правило AliExpress не должно пропадать при `marketplace_rules_path`.
- **Декларативные атрибуты правила вместо ветвлений по имени магазина в экстракторе.** Парсер/сервис читают атрибуты через `getattr(rule, name, default)` (как `store_name_overrides_page` в 410): внешние/сторонние правила без атрибутов ведут себя как раньше, контракт `MarketplaceRule` Protocol не меняется. Альтернативы отвергнуты: (а) ещё одна ветка `is_aliexpress` в `extract` — копит Amazon-стиль особых случаев (WISHENKA-450); (б) расширение схемы `MarketplaceRuleConfig` внешнего файла — публичный формат, вне области.
- **Allowlist** (`sku_id`) вместо blocklist — устойчиво к новому трекингу.
- **Строгий режим цены (`strict_pricing`)** — единый переключатель «неоднозначно => пусто», включающий два поведения (цена-диапазон/несколько цен и «валюта только явная»). Не вводит значения по умолчанию для валюты.
- **Пропорциональность (решение ревью): AmazonEsRule и `_is_amazon_es` не рефакторятся**; весь код и тесты WISHENKA-410 остаются без изменений. В `BaseMarketplaceRule` добавляется только то, что нужно AliExpress. Цена: Amazon.es-логика (EUR по умолчанию, слой разметки) продолжает жить в экстракторе, как до задачи (WISHENKA-450).

### `AliExpressRule` и расширение `BaseMarketplaceRule` (`marketplaces.py`)

Новые необязательные атрибуты и методы `BaseMarketplaceRule` (значения по умолчанию сохраняют поведение всех существующих и конфигурируемых правил):

```python
class BaseMarketplaceRule:
    store_name_overrides_page: bool = False      # существует (410)
    strict_pricing: bool = False                 # неоднозначная цена/валюта => оба поля пусты
    requires_product_url: bool = False           # сервис проверяет, что и исходная, и итоговая ссылка - ТОВАР

    def matches_host(self, host: str) -> bool:   # «сырой» хост (с www, как в ссылке); по умолчанию True
    def product_identity(self, url: str) -> str | None:   # идентификатор товара; по умолчанию None
```

`AmazonEsRule` и все остальные правила **не изменяются**: значения по умолчанию (`strict_pricing=False`, `requires_product_url=False`, `matches_host -> True`, `product_identity -> None`) сохраняют их поведение.

```python
class AliExpressRule(BaseMarketplaceRule):
    domains = ("aliexpress.com", "ru.aliexpress.com", "aliexpress.ru")
    store_name = "AliExpress"
    store_name_overrides_page = True
    strict_pricing = True
    requires_product_url = True

    def matches(self, domain) -> bool       # после среза www.: домен ровно из domains (поддомены НЕ матчатся)
    def matches_host(self, host) -> bool    # host.lower() ровно в {aliexpress.com, www.aliexpress.com, ru.aliexpress.com, aliexpress.ru, www.aliexpress.ru}
    def product_identity(self, url) -> str | None
    def clean_url(self, url) -> str
```

Конкретно:

- `_ALIEXPRESS_HOSTS = frozenset({...пять...})`; `_ALIEXPRESS_PRODUCT_PATH_RE = re.compile(r"^/(?:item|i)/(?:[^/]+/)?(?P<pid>\d{8,20})\.html/?$", re.IGNORECASE)`; `_ALIEXPRESS_VARIANT_KEYS = ("sku_id", "skuid")` (ключ сравнивается в нижнем регистре, `skuid` — алиас `skuId`); значение варианта должно соответствовать `^\d{1,20}$`, иначе игнорируется.
- `product_identity(url)`: `urlsplit`; любое `ValueError` (в т.ч. кривой порт, `_ = parts.port`), credentials (`username`/`password`) или хост вне `_ALIEXPRESS_HOSTS` -> `None`; иначе `pid` из регэкспа или `None`.
- `clean_url(url)`: если `product_identity(url)` не `None` -> `https://www.aliexpress.com/item/<pid>.html` плюс `?sku_id=<n>` для первого валидного значения варианта; fragment удаляется; иначе -> `super().clean_url(url)` (общая очистка, ничего не теряется). Логирование как в `AmazonEsRule.clean_url`: событие `marketplace_url_cleaned` с **именами** удалённых ключей без значений и полной ссылки.
- **Различение `www.ru.aliexpress.com`** (проблема среза `www.`): в `MarketplaceRegistry.get_rule` после вычисления `domain` берётся «сырой» хост из исходной строки (`urlsplit(...).hostname` в нижнем регистре; для голого домена — сама строка в нижнем регистре, обрезанная пробелами) и правило принимается только если `rule.matches(domain)` И `getattr(rule, "matches_host", None)` либо отсутствует, либо возвращает истину для сырого хоста. Остальные правила `matches_host` не определяют (в базе `True`), поведение не меняется; изменение - несколько строк в одном цикле `get_rule`.
- `_BUILTIN_RULES = (AmazonEsRule(), AliExpressRule())`.
- Экспорт `AliExpressRule` в `__all__`.

### Парсер (`parser.py`): цена и валюта без новых особых случаев

1. **Один хелпер поиска правила для строгой обработки.** Добавляется `_lookup_rule(base_url) -> MarketplaceRule | None` (ленивый импорт `MarketplaceRegistry`, `ImportError` -> `None`) и в `extract` один раз: `strict = bool(getattr(_lookup_rule(base_url), "strict_pricing", False))` (по `base_url` — итоговому URL ответа). Обоснование: строгий режим зависит от правила, а парсер уже получает правило через реестр (как `_is_amazon_es`); альтернатива — передавать флаг параметром из сервиса — меняет публичную сигнатуру `extract`, чего избегаем. Цена: ещё одно место вызова `get_rule` (WISHENKA-451, множественный поиск правила; принято, одно дополнительное обращение, порядок не меняется). `_is_amazon_es`, `is_amazon`, строка `parser.py:707`, `"EUR" if is_amazon` и слой 3b не меняются; тесты 410 проходят без правок.
2. **`extract_currency(raw_text, *, allow_ambiguous_symbols: bool = True)`**: по умолчанию поведение не меняется. При `False`: (a) значение, равное `$`, `¥`, `￥` (точное совпадение), -> `None`; (b) до разбора текст нормализуется `re.sub(r"(?i)\bus\s*\$", "USD ", text)` (чтобы `US $12.34` оставалось явным USD); (c) цикл `_INLINE_SYMBOL_CURRENCIES` пропускает `$`, `¥`, `￥`. Остальные ветви (`CURRENCY_MAP`, префиксы `cn¥`/`jp¥`/`us$`, словесные токены, ISO-коды) работают как раньше. Следствие: `R$ 12`, `A $12`, `C$12`, `12,34 $`, `$12.34`, `¥ 100` неоднозначны; `US $12.34`, `US$12.34`, `USD 12.34`, `CN¥100`, `€`, `₽`, `руб` явные.
3. **`explicit_currency(raw_currency, *, fallback_text) -> str | None`**: для каждого из `(raw_currency, fallback_text)` вызывает `extract_currency(..., allow_ambiguous_symbols=False)`, возвращает первое непустое, иначе `None`. Подстановки по умолчанию нет. `normalize_currency` не меняется (его особая ветка для `¥` остаётся только для нестрогого пути).
4. **`_offers_price_is_ambiguous(offers_node) -> bool`** (чистая функция, ограниченный обход: глубина <= 16, не более 200 узлов, как существующие ограничения): собирает различные значения `parse_decimal_price` из полей `price`, `lowPrice`, `highPrice`, `minPrice`, `maxPrice` по дереву `offers`/`priceSpecification`/`offers`, пропуская `priceSpecification` с `priceType` (строка), оканчивающимся на `ListPrice`, `StrikethroughPrice`, `SRP`, `MSRP`; неоднозначно, если различных значений больше одного. `_extract_offer_pricing` не меняется.
5. **Применение в `extract`** (только если `strict`):
   - в JSON-LD цикле: если `_offers_price_is_ambiguous(prod["offers"])`, цена из этого узла не берётся и ставится `price_blocked = True`; шаги OpenGraph/Microdata для цены выполняются только при `price_raw is None and not price_blocked`;
   - при нормализации: `curr = explicit_currency(currency_raw, fallback_text=price_raw)`; если `parsed_price is None` или `curr is None` -> `parsed_price = None`, `normalized_curr = None` (ОБА пусты); иначе `normalized_curr = curr`;
   - без `strict` путь прежний, бит в бит (`normalize_currency(..., default_currency=...)` с прежним выбором `EUR` для Amazon.es / `DEFAULT_CURRENCY`).
6. Тип: `ExtractedMetadata.currency: str | None = DEFAULT_CURRENCY`, `ItemPreviewDTO.currency: str | None = DEFAULT_CURRENCY`; все прочие конструкторы остаются как были (значение по умолчанию прежнее). Потребители уже `None`-безопасны (`item_preview_card.html:8,51`, `gifted_view.py:69`); `service.py` просто пробрасывает `extracted.currency`. Остаётся проверка `mypy` на местах присваивания.

**Что остаётся вне**: слой разметки для AliExpress не добавляется (см. Research). Если JSON-LD/OG/Microdata не отдали поле, оно пусто.

### Сервис (`service.py`): нетоварные ссылки, редиректы, anti-bot

После вычисления `target_url`, `safe_target_url`, `store_name` (строки около 169-173) один раз: `rule = MarketplaceRegistry.get_rule(target_url)`; если `getattr(rule, "requires_product_url", False)`:

1. `source_id = rule.product_identity(target_url)`. Если `None` (в-scope хост, но не товарная ссылка): без сети вернуть `ItemPreviewDTO(input_type=..., url=safe_target_url, store_name=store_name, title=classification.residual_text, is_fallback=True, fallback_reason="not_a_product_link")`; событие `item_preview_non_product_link` (WARNING не нужен, INFO/DEBUG), только домен.
2. После получения ответа (и на кеш-пути, где `response_url = cached.urls[-1]`) и **до** проверки сигнатур и извлечения: `if rule.product_identity(response_url) != source_id:` вернуть деградированный DTO с `url=safe_target_url`, `store_name=store_name` (имя берётся от исходной ссылки, а не от итоговой), `title=classification.residual_text`, `is_fallback=True`, `fallback_reason="redirected_off_product"`, событие `item_preview_redirect_rejected` с доменами исходной и итоговой ссылки (без путей и параметров). Эта проверка закрывает: редирект на хост вне перечня (включая `m.`, `login.`), на главную/страницу ошибки/`punish`, на другой товар (идентификатор отличается). Редирект между разрешёнными хостами на тот же товар проходит.
3. Ветка `httpx.HTTPStatusError` (4xx/5xx) не меняется: деградирует штатно (`anti_bot_challenge`/`http_error`).

Сетевая безопасность не меняется: `follow_redirects=True` и `_validate_request` (SSRF для каждого запроса и редиректа, лимиты 2.0/4.0 с, лимит размера, DNS-кэш, отказ от cookie) остаются как есть. Принятая особенность: целевая страница редиректа вне перечня всё же запрашивается (после SSRF-проверки, с теми же лимитами) и затем отбрасывается; прерывание редиректа «на лету» потребовало бы изменений `fetcher.py` и вне области. Кэш: деградировавший ответ не кэшируется (`cache.put` происходит только после извлечения).

Новые значения `fallback_reason`: `not_a_product_link`, `redirected_off_product` (потребители ветвления по ним не имеют, проверено). Сервис знает о «товарных» правилах только через атрибут `requires_product_url`, без упоминания AliExpress.

### Anti-bot

В `CHALLENGE_SIGNATURES` (нижний регистр) добавляются узкие сигнатуры AliExpress: `_____tmd_____`, `x5secdata`, `baxia-dialog`. Они основаны на общеизвестных описаниях защиты AliExpress, **не проверены на реальных ответах** (поиск их не подтвердил; обход защиты вне области) и фиксируются синтетической фикстурой. Статусы 403/429/503 и редирект на страницу `punish` (не товарный путь) уже ведут к деградации. Широкая подстрока `waf` и пр. остаются как есть (WISHENKA-444, **принятый остаточный риск**); новые сигнатуры её не усугубляют (специфичные токены).

### Безопасность и ограничения (без ослабления)

Не меняются: SSRF-политика, DNS-проверки, `DEFAULT_TIMEOUT`, лимит размера, отказ от cookies/authorization, `PreviewCache`, `sanitize_link`. Каноническая ссылка всегда `https://www.aliexpress.com/...`: правило не создаёт ссылок на посторонние хосты (чужой хост -> общая очистка, и `get_rule` его не отдаёт). В логах нет значений query, полных ссылок и идентификаторов (только имена ключей и домены). Идентификатор товара — число из пути; строится только из `\d{8,20}`.

### Интерфейсы

Публичный контракт `MarketplaceRule` Protocol и сигнатуры `MarketplaceRegistry.get_rule/clean_url/derive_store_name`, `ItemPreviewService.fetch_preview`, `HtmlMetadataExtractor.extract` — **без изменений**. Добавляются: `AliExpressRule` (в `__all__`), необязательные атрибуты/методы `BaseMarketplaceRule`, `extract_currency(..., allow_ambiguous_symbols=True)`, `explicit_currency`, расширение типа `currency` (`str | None`), два новых значения `fallback_reason`. Формат внешней конфигурации правил, REST API-схема (кроме допустимого `currency: null` в предпросмотре), UI, модель данных желания и миграции не меняются.

### Влияние на другие магазины и риски

| Риск | Митигация |
| ---- | --------- |
| Смена `get_rule` (сырой хост) затронет все правила | `matches_host` по умолчанию `True`, определён только у AliExpress; guard-тест п. 24 на таблице ссылок существующих магазинов |
| Влияние на WISHENKA-410 | Код 410 (`AmazonEsRule`, `_is_amazon_es`) и его тесты не изменяются (решение ревью); п. 24. Остаётся один дополнительный вызов `get_rule` из `_lookup_rule` (WISHENKA-451, принято) |
| Расширение `currency` до `str | None` | Значения по умолчанию прежние; потребители `None`-безопасны; п. 25 + `mypy` |
| Поддомены/другие хосты AliExpress | `matches` + `matches_host`; п. 2; `KNOWN_STORES` не трогаем. Текущее поведение вне области различается: поддомены `www.ru.`, `m.`, `a.`, `es.`, `fr.`, `login.`, `star.` остаются «AliExpress» (суффиксное совпадение `KNOWN_STORES`), а `aliexpress.us`, `notaliexpress.com`, `aliexpress.com.evil.example` остаются сырым доменом; п. 2 закрепляет литералы, измеренные на неизменённом коде |
| Потеря варианта | `sku_id` (и алиас `skuId`) сохраняется; `skuAttr` не поддерживается (техдолг) |
| Неверная цена (диапазон/несколько) | Строгий режим: неоднозначно -> пусто (п. 13-14) |
| Валюта «по умолчанию» | Для AliExpress в строгом режиме нет подстановки; неоднозначные `$`/`¥` -> пусто (п. 11); на деградированном DTO `currency` = значение схемы по умолчанию при `price is None` (принято, п. 26) |
| Редирект на постороннюю страницу | Сверка идентичности товара (п. 19); остаточное: страница редиректа запрашивается и отбрасывается |
| Ложное срабатывание anti-bot (`waf`) | Принятый остаточный риск, WISHENKA-444 |
| Ложные/непроверенные сигнатуры AliExpress | Узкие токены; не усугубляют; запись техдолга на проверку по реальным данным |
| Кэш предпросмотра | Деградировавшие ответы не кэшируются; кэшированные метаданные AliExpress проходят ту же сверку по `cached.urls[-1]` |

### Остаточные риски и решения (для Шага 7 — записи техдолга)

Принятые решения (автономный прогон, подтверждение пользователя недоступно; на ревью подтвердить):

1. **Реальная разметка AliExpress не проверена** (защита, обход вне области): фикстуры синтетические; извлечение ограничено общим каскадом; техдолг: проверить на реальных ответах, оценить встроенный JSON страницы/мобильную разметку, заголовки (`Accept-Language: ru-RU`, мобильный UA — см. WISHENKA-445), заменить синтетические cassettes.
2. **Канонический хост `www.aliexpress.com`**: возможное расхождение каталогов `.com`/`.ru`; техдолг: проверка на реальных данных.
3. **`skuAttr` и иные старые форматы варианта, короткие ссылки «Поделиться», `m.`/`a.`**: вне поддержки; техдолг (по аналогии с WISHENKA-446).
4. **Валюта на деградированных DTO — принятое отклонение (подтверждено ревью).** При полном fallback DTO (anti-bot, нетоварная ссылка, внеперечневый редирект) `currency` сохраняет значение схемы по умолчанию `DEFAULT_CURRENCY`, а `price is None`, поэтому ничего не показывается; скрытое поле формы `currency` отправляется с `DEFAULT_CURRENCY`, когда `currency is None` (`item_preview_card.html:8`; UI вне области). Формулировка DoD «валюта пуста» выполнена для разобранных страниц (`None`) и на уровне интерфейса. Закреплено п. 26. Статус: **accepted**; запись техдолга Шага 7 обязательна (единообразное выражение «валюта пуста» на деградированных DTO).
5. **Ссылки на WISHENKA-444..453 не переделываются**: 444 (`waf`), 445 (desktop-селекторы/заголовки), 446, 447, 448 (price в INFO-логе, не усугубляем: новых логов с ценой нет), 449, 450 (parser<->marketplaces ленивые импорты и Amazon-ветки: почти не наращиваем: новый `_lookup_rule` добавляет один ленивый импорт, `_is_amazon_es` не трогается), 451 (множественный поиск правила: сервис добавляет один `get_rule`, парсер через `_lookup_rule` ещё один; в сумме поиск остаётся неоптимальным, не хуже 410 по порядку), 452 (захардкоженные allowlist: хосты и ключи AliExpress тоже константы в коде, переносить в конфигурацию вместе с 452), 453 (инструмент cassette использует общую `clean_url`: наши cassette уже в канонической форме).
6. **Непроверенные сигнатуры anti-bot `_____tmd_____`, `x5secdata`, `baxia-dialog`.** Решение: **accepted** (ложноотрицательное/ложноположительное срабатывание малоопасно: узкие токены, итог — ручной ввод; проверить на реальных ответах позже). Статус: техдолг Шага 7 обязателен (проверка по реальным ответам; смежно с WISHENKA-444, не переделывается).
7. **Редирект на адрес вне перечня всё же скачивается после SSRF-проверки и затем отбрасывается** (расход трафика/поверхности; прерывание «на лету» требует изменений `fetcher.py`, вне области). Решение: **accepted**; техдолг Шага 7 обязателен (смежно с WISHENKA-445 по сетевому слою, не переделывается).
8. **Строгая политика цены только для AliExpress.** Остальные магазины сохраняют угадывание `$`/`¥` -> USD/CNY и выбор «первый оффер/`lowPrice`». Решение: **accepted**; техдолг Шага 7 обязателен (follow-up: распространить строгий режим на другие магазины отдельной задачей; смежно с WISHENKA-452 и 450, не переделывается).
9. **Бывший открытый вопрос 7 (непроверенные сигнатуры) — решён**: сигнатуры принимаются как есть (п. 6), добавляются в `CHALLENGE_SIGNATURES` и закрепляются синтетической фикстурой.

## Q&A

- **Q: Подтвердилось ли допущение Шага 1, что отдельных правил AliExpress нет?**
  A: Да, и уточнено: есть только `KNOWN_STORES` (`parser.py:156-157`), он ловит все поддомены; в реестре правила нет; очистка не нормализует хост/путь и оставляет `spm`, `pdp_npi`, `gatewayAdapt`, `sku_id`; общий каскад заполняет поля, но валюта по умолчанию RUB.
- **Q: Достаточно ли добавить AliExpress в `KNOWN_STORES` или в реестр как `ConfiguredMarketplaceRule`?**
  A: Нет: оба механизма матчат поддомены (нарушение DoD п. 1/4), `ConfiguredMarketplaceRule` не умеет специальную очистку и пропадает при внешнем файле правил. Используется always-on встроенное правило, как в 410.
- **Q: Почему нужен `matches_host` и «сырой» хост в `get_rule`?**
  A: `get_rule` срезает `www.`, поэтому `www.ru.aliexpress.com` выглядит как `ru.aliexpress.com` и вошёл бы в область. Исправление локально и безопасно для остальных правил.
- **Q: Какие данные ссылки несут товар и вариант?**
  A: Идентификатор товара в пути `/item/<id>.html` (и формы `/item/<slug>/<id>.html`, `/i/<id>.html`), вариант — параметр `sku_id` (алиас `skuId`). Основано на открытых описаниях, без реальных ответов; закрепляется тестами как контракт.
- **Q: Как привести региональные адреса к единой форме?**
  A: `https://www.aliexpress.com/item/<id>.html[?sku_id=<n>]` для всех пяти хостов, идемпотентно (allowlist, нормализованная схема/хост).
- **Q: Как реализовать «неоднозначная валюта => пусты оба поля» при том, что `currency` не `Optional`?**
  A: Расширить тип до `str | None` (значение по умолчанию прежнее), потребители уже безопасны для `None`. Без этого пустое значение невыразимо.
- **Q: Что с неоднозначным `$` и `¥`?**
  A: В строгом режиме `$`/`¥` без явного кода/префикса (`US $`, `CN¥`, `JP¥`, `USD`) считаются неоднозначными. Остальные магазины не затронуты (параметр по умолчанию сохраняет прежнее поведение).
- **Q: Что с редиректами?**
  A: Сверка идентичности товара исходной и итоговой ссылки по хуку правила; `login.`/`m.`/главная/`punish`/другой товар -> `redirected_off_product` с сохранением очищенной исходной ссылки и названия магазина. SSRF и лимиты на каждый редирект действуют штатно, целевая страница редиректа вне перечня запрашивается и отбрасывается (принято).
- **Q: Что с нетоварными ссылками на разрешённых хостах?**
  A: Сеть не вызывается, возвращается деградированный предпросмотр `not_a_product_link` с очищенной (общей очисткой) ссылкой и названием магазина.
- **Q: Нужен ли AliExpress-fallback-слой разметки, как у Amazon?**
  A: Нет (причины в Research). Только общий каскад; если поле не найдено, оно остаётся пустым.
- **Q: Нужен ли браузерный рендеринг?**
  A: Нет. Реальные ответы, вероятно, защищены; фикстуры синтетические, обход защиты не предпринимается.
- **Q: Нужен ли рефакторинг `AmazonEsRule`/`_is_amazon_es`?**
  A: Нет (решение ревью). Код и тесты WISHENKA-410 не меняются; в `BaseMarketplaceRule` добавляются только нужные AliExpress атрибуты/хуки, в парсере — один хелпер `_lookup_rule` для `strict_pricing` (ещё одно место вызова `get_rule`, WISHENKA-451; принято).
- **Q: Что подтверждено ревью (бывшие открытые вопросы, все решены).**
  A: (1) пять хостов и каноническая форма на `www.aliexpress.com` — принято; (2) расширение `currency` до `str | None` в `ExtractedMetadata`/`ItemPreviewDTO`, допустимо `currency: null` — принято; (3) два новых значения `fallback_reason` (`not_a_product_link`, `redirected_off_product`) — принято; (4) `skuAttr` и короткие ссылки не поддерживаются — принято, техдолг; (5) без слоя разметки AliExpress — принято; (6) рефакторинг парсера/`AmazonEsRule` — **отклонён**, не делается (см. выше); (7) непроверенные сигнатуры anti-bot — принято, «Остаточные риски» п. 6; (8) валюта на деградированных DTO — принято, п. 4 и утверждение 26. Открытых вопросов к ревью не осталось.
- Ссылки: `ai-tasks/WISHENKA-411/10-requirements.md`, `ai-tasks/WISHENKA-410/20-architecture.md`, `ai-tasks/WISHENKA-98/10-requirements.md`, `doc/dev/items.md` (разделы 2, 5, 6, 11), `wishenka/items/{marketplaces,parser,service,fetcher,cassettes,models,schemas}.py`, `wishenka/web/templates/partials/item_preview_card.html`; открытые источники: `developers.oxylabs.io/api-targets/e-commerce/aliexpress/product`, `brightdata.com/products/insights/sku-tracker/aliexpress`, `browserless.io/skills/aliexpress.com/extract-aliexpress-product-details`.
