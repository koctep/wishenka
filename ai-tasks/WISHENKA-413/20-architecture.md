# WISHENKA-413: Поддержка парсинга Miravia при автозаполнении карточки желания

## Research

Применяются `lsr-python` (типизация, `pytest.mark.timeout`, логирование) и паттерн соседних задач WISHENKA-410 (Amazon.es, `1c83047`), WISHENKA-411 (AliExpress, `8aaa04b`) и WISHENKA-412 (Temu, `89f89ec`, `ai-tasks/WISHENKA-412/20-architecture.md`). Инфраструктура 411/412 частично подходит, но не закрывает nullable валюту, совместимость authority, конфликт валют и разбор испанского формата цены `1.234 €`/`12,345 €` (общий `parse_decimal_price` читает их как 1234/12345, что нарушает DoD п. 2). Он закрывается узким Miravia-хуком `strict_number_format` (Miravia-хук в `parser.py`, другие магазины не меняются; D-9 и D-10). Утверждения о коде проверены чтением файлов и прогонами `.venv/bin/python` (только чтение, без сети, без изменения кода) на синтетических входах. Web research on 2026-12-02 found an indexed [Miravia product page](https://www.miravia.es/p/cacahuetes-fritos-1-kg-mani-frito-marca-pelluz-alta-calidad-i1361260668426601-s2078436360378729.html). The indexed page demonstrates one `/p/...-i<id>-s<sku>.html` URL and product content; it does not establish redirect behavior, the semantics of every parameter, or a stable machine-readable response. The [Miravia electronics listing](https://www.miravia.es/seccion-electronica/) displays comma-decimal euro prices. No live response is captured as a test fixture; other URL forms, tracking keys and SKU semantics remain assumptions. Synthetic fixtures and manual verification before release remain necessary.

[Google's product variant structured-data documentation](https://developers.google.com/search/docs/appearance/structured-data/product-variants)
describes an Offer URL as the purchase URL for the associated variant and gives examples with
separate URLs for different variants. This supports interpreting an explicit, directly nested
`Offer.url` as the publisher's declaration about that offer; it does **not** establish that
Miravia emits this markup or that Miravia's `-s` suffix equals `Offer.sku`. The extractor must
never infer that equality. Synthetic fixtures verify a conditional markup contract, not live
Miravia behavior. A live, non-circumventing check is needed to establish whether price
extraction actually works on this merchant.

### Проверка допущений Шага 1 по текущему коду

| Допущение / факт | Результат | Источник |
| ---------------- | --------- | -------- |
| Miravia нет среди известных магазинов, правил очистки нет | **Подтверждено.** `grep -ril miravia wishenka doc in-docs specs tests` пуст. `KNOWN_STORES` (`parser.py:145-170`) не содержит Miravia. `get_rule` для всех хостов Miravia даёт `None`, `MarketplaceRegistry.derive_store_name` даёт `None`, `parser.derive_store_name` возвращает сырой домен. | `parser.py:145-170`, `marketplaces.py:594-641` |
| Ссылки не приводятся к чистому виду | **Подтверждено.** Общая `clean_url` убирает только известный трекинг (`utm_*`, `gclid`, `fbclid`, `clid`, `ref`, `src`, `promo`, `track`, `from=share*`...). Прогон: `https://www.miravia.es/p/some-slug-i1234567890-s9876543210.html?spm=a2o.b&utm_source=x&sku=5&scm=z&pvid=1` -> удалён только `utm_source`; `spm`, `scm`, `pvid`, `sku` остаются; `MIRAVIA.ES` остаётся в верхнем регистре. | прогон `MarketplaceRegistry.clean_url`, `marketplaces.py:41-84`, `rules_config.py` |
| Автозаполнение «в общем виде», валюта по умолчанию | Общий каскад работает для любого домена, но без строгого режима: на `https://www.miravia.es/p/slug-i1234567890.html` страница с `product:price:amount=12.34` без валюты даёт `12.34`/`RUB` (подставлен `DEFAULT_CURRENCY`); `"$12.34"` -> `12.34`/`USD`; `"¥ 100"` -> `100`/`CNY`; `priceCurrency="???"` -> `5`/`RUB`; `AggregateOffer` low=1/high=2 -> цена `1`; список двух разных предложений -> цена `1`; валюта без цены -> `None`/`EUR`; пустая страница -> `None`/`RUB`; `store_name == "miravia.es"`; `og:site_name="Other"` побеждает. Подстановка `RUB` в общем каскаде нарушает DoD п. 2, но в строгом режиме правила она отключена (оба поля пусты). | прогон `HtmlMetadataExtractor.extract`, `parser.py:638` |
| Валюта по умолчанию на деградированном DTO | **Текущее поведение, требующее исправления:** `ItemPreviewDTO` по умолчанию задаёт RUB даже при `price is None` для 403, SSRF, отсутствия товара и других fallback. Для Miravia явно задавать `currency=None` на каждом пути, не меняя поведение других магазинов. Путь сохранения также не должен подставлять валюту (D-11). | `schemas.py`, `service.py`, п. 29, D-11 |
| Испанские форматы цен (общий разбор; без строгого режима и со строгим одинаково) | `"12,34 €"`, `"€ 9,99"`, `"1.234,56 €"`, `"1 234,56 €"`, `"12,34€"`, `"EUR 12,34"`, `"12,34 EUR"`, `"€12.99"`, `"1,234.56 €"` читаются верно (`EUR`, значение без искажения) уже сейчас; `"1,234.56 €"` -> `1234.56` корректно (это не отклонение). **ИЗМЕРЕНО (OpenGraph и Microdata одинаково, на хостах без правила, Temu, AliExpress, Ozon — результаты идентичны):** `"12,345 €"` -> `12345`, `"1.234 €"` -> `1234`, `"01.234 €"` -> `1234`, `"12.345 EUR"` -> `12345`, `"EUR 1.234"` -> `1234`, `"1 234.567 €"` -> `1234567`, `"0,500 €"` -> `0.5`, `"0.500 €"` -> `0.5`, `"1.234.567 €"` -> `1234567`, `"1.2345 €"` -> `1.2345`. Одиночная группа из трёх цифр при ненулевой целой части трактуется как разделитель тысяч (`parse_decimal_price`, `parser.py:200-262`, общая для всех магазинов): это угадывание, нарушающее DoD п. 2 («неоднозначная запись не угадывается»). Закрывается Miravia-хуком (D-9, риск 7). | прогон, `parser.py:200-262` |
| Инфраструктура 411/412 пригодна для Miravia | **Частично подтверждено; требуются D-7, D-9, D-10 и D-11.** Хуки `BaseMarketplaceRule`: `store_name_overrides_page`, `strict_pricing`, `requires_product_url`, `matches_host`, `product_identity` (`marketplaces.py:104-138`); проверка «сырого» хоста `_host_accepted` в единственном цикле `get_rule` (`:554-557`, `:608-613`); `_BUILTIN_RULES` (`:515-519`); парсер читает `strict_pricing` через `_lookup_rule` (`parser.py:479-488`, `:638`); сервис: `not_a_product_link` до сети (`service.py:177-200`), `redirected_off_product` после ответа на свежем пути и на кеш-пути (`:463-483`), `currency: str | None` уже в моделях. Все хуки читаются обобщённо, ветвлений по названию магазина в `service.py`/`parser.py` нет. Новый хук `strict_number_format` добавляется по тому же образцу (атрибут базового правила, чтение через `_lookup_rule`). | указанные места |
| Сопоставление хоста | `extract_domain` и `_raw_host` отбрасывают порт; существующий реестр не позволяет правилу отличить ссылку с портом. D-7 добавляет необязательную проверку исходного URL до выбора правила: только Miravia отклоняет порт и credentials, поэтому они продолжают обрабатываться общим путём как до задачи. Защита SSRF и отклонение credentials не ослабляются. | `marketplaces.py:594-625`, `fetcher.py` |
| Редиректы | `follow_redirects=True`, каждый запрос и редирект проходит SSRF-валидацию (`fetcher.py`); итоговый URL сверяется хуком `product_identity` (411). Остаточное: целевая страница вне перечня скачивается и отбрасывается (как в 411/412, долг 457). | `service.py:463`, `fetcher.py` |
| Anti-bot | `CHALLENGE_SIGNATURES` (`service.py:40-69`, 30 записей) + статусы 403/429/503. Сигнатур Miravia нет. Измерено на миравия-хосте: 403 -> `anti_bot_challenge`; 503 -> `is_fallback=True`, `fallback_reason="http_error"`; 200 OK с `Access Denied` в `<title>` -> `anti_bot_challenge`. | `service.py` |
| Cassette `--verify` | Обходит все `*.yaml` каталога; `product` не должен деградировать и обязан иметь `title`, `antibot` обязан деградировать; тест `tests/test_marketplace_cassettes.py:72` запускает `--verify` по реальному каталогу, поэтому каждая новая cassette влияет на уже существующий тест. На неизменённом коде: inline-эквивалент product (200 + OG/JSON-LD) не деградирует и имеет `title`; 403 деградирует (измерено выше): `--verify` остаётся зелёным на Шаге 3. | `cassettes.py`, измерения выше |

### Литеральные «до» значения вне области (измерены на неизменённом коде)

Вход: `https://<host>/p/some-slug-i1234567890-s9876543210.html?spm=a2o.b&utm_source=x&sku=5&scm=z&pvid=1`. Для ВСЕХ хостов ниже (включая оба хоста в области) `MarketplaceRegistry.get_rule(url) is None`, `MarketplaceRegistry.derive_store_name(url) is None`, и `clean_url(url)` равен входу без `utm_source` (хост в том виде, как написан; путь, `spm`, `sku`, `scm`, `pvid` сохраняются). Голые `get_rule("miravia.es")` и `get_rule("www.www.miravia.es")` -> `None`. `derive_store_name(url)` из `wishenka.items.parser` (литералы, сгруппированы по реальному результату):

- **Литерал `"miravia.es"`**: `miravia.es`, `www.miravia.es`, `MIRAVIA.ES`, `miravia.es:8443` (порт отброшен `extract_domain`). Это поведение В ОБЛАСТИ, имя магазина должно стать `"Miravia"` (кроме `miravia.es:8443`, см. ниже).
- **Собственный хост без изменений, `www.` срезан один раз (вне области)**: `m.miravia.es` -> `"m.miravia.es"`; `www.m.miravia.es` -> `"m.miravia.es"`; `www.www.miravia.es` -> `"www.miravia.es"` (выглядит как хост в области, но не он); `www.es.miravia.es` -> `"es.miravia.es"`; `www.foo.miravia.es` -> `"foo.miravia.es"`; `www.miravia.com` -> `"miravia.com"`.
- **Собственный хост (вне области)**: `es.miravia.es`, `share.miravia.es`, `s.miravia.es`, `miravia.es.evil.example`, `notmiravia.es`, `miravia.com`, `miravia.cn`, `miravia.mx` (каждый = сам хост).
- **Хвостовая точка (вне области; `matches` её не срезает, поэтому не совпадает)**: `miravia.es.` -> `"miravia.es."`; `www.miravia.es.` -> `"miravia.es."`.

Дополнительные «до» (не в таблице хостов): `https://miravia.es:8443/p/x-i1234567890.html` -> `get_rule is None`, `clean_url` без изменений; `ftp://miravia.es/p/x-i1234567890.html` -> `get_rule is None`, без изменений; `https://miravia.es/p/x-i1234567890.html\n?a=1` -> `get_rule is None`, без изменений; идентификатор из арабо-индийских цифр -> `get_rule is None`, без изменений. Автор Шага 3 перемеряет ВСЕ эти значения на неизменённом коде и записывает литералами.

### Какие данные ссылки несут товар и вариант (вопрос Шага 1) — НЕПРОВЕРЕННО

Индексированная страница выше подтверждает один пример пути, но не поведение ссылок, редиректов и вариантов. Далее явные допущения:

- **Товар (допущение, сторонние знания)**: семейство Alibaba/Lazada строит товарные пути как `/<слаг>-i<itemId>-s<skuId>.html` (возможны ведущие сегменты вроде `/p/` и сегмента локали; слаг может отсутствовать). Идентификатор товара — число после `-i`; `-s<skuId>` — выбранное предложение (SKU). Один путь подтверждён индексированным примером, но семантика SKU не подтверждена, поэтому распознаватель обязан **деградировать безопасно**: любая форма, не совпавшая с шаблоном, это «не товарная ссылка» -> сеть не вызывается, ссылка остаётся буквально как дал пользователь.
- **Вариант**: если допущение верно, вариант несёт сегмент `-s<skuId>` самого пути, а путь пользователя **сохраняется дословно**, поэтому вариант не теряется без знания его формы. Если вариант в реальности передаётся параметром запроса (`sku`, `skuId`, `variant` и т. п.), он сохраняется тоже, потому что очистка устроена как **denylist** (удаляется только известный шум; неизвестные параметры остаются): не нужно знать ключ варианта.
- **Регион/язык**: допущение: ведущие сегменты пути перед конечным сегментом (`/es/`, `/p/` и т. п.) — «оформление», сохраняется как есть; допускается до 2 ведущих сегментов безопасного алфавита. Региональные хосты вне области.
- **Шум (удаляется, denylist)**: для Miravia удаляются только общепризнанные рекламные ключи `utm_*`, `gclid`, `fbclid` (без учёта регистра). Параметры `spm`, `scm`, `scm_id`, `scm-url`, `pvid`, `clicktrackinfo`, `pdp_npi`, `pdp_ext_f`, `algo_pvid`, `algo_exp_id`, `ref`, `src`, `from` и иные сохраняются, пока их назначение для Miravia не подтверждено: они могут определять вариант. Внешняя конфигурация общего списка не расширяет этот узкий denylist. Сохранённые сегменты проходят D-4; невалидный сегмент вызывает безопасную деградацию без изменения URL.
- **Нетоварные ссылки** на разрешённых хостах (главная, поиск, категория, страница продавца): не совпадают с шаблоном конечного сегмента -> не товар. Ложное «опознание» нетоварной ссылки, случайно совпавшей с шаблоном, безвредно: данные извлекаются общим каскадом, строгий режим цены защищает от неверной цены.
- **Ссылки «Поделиться»**: длинные товарные ссылки с трекингом на двух хостах очищаются denylist-ом; короткие домены «Поделиться» неизвестны и вне области (`share.miravia.es`, `s.miravia.es` измерены как собственные хосты: правило не матчит).

### Решение A/B: allowlist против denylist (D-1)

| | (a) allowlist сохраняемых параметров | (b) denylist известного трекинга |
| - | - | - |
| Риск | Любой неизвестный нужный параметр (ключ варианта, регион) молча теряется: сохранённая ссылка становится ссылкой на другой вариант или мёртвой, а мы не умеем это обнаружить без сети | Неизвестный трекер остаётся в ссылке |
| Серьёзность | Скрытая порча ссылки и цены выбранного варианта (нарушает DoD п. 1: «вариант не теряется», «ссылка остаётся рабочей») | Косметика: ссылка длиннее, работает так же |
| Нужно знать | реальные ключи варианта Miravia (неизвестны) | только заведомо трекинговые ключи |

**Выбор (b) denylist.** При неполном знании реальных ссылок консервативный способ гарантировать «вариант не теряется» и «ссылка остаётся рабочей» — не выбрасывать неизвестное. Сохранённые параметры при этом строго проверяются по алфавиту (D-4), поэтому «оставить» не значит «пропустить что угодно». Отличие от Temu/AliExpress (allowlist): там ключ варианта был выбран по источникам; для Miravia нет даже этого, а требования 413 прямо сужены до «удаляются только рекламные, трекинговые и сессионные данные».

### Подход к метаданным, рендеринг, redirect

- **Браузерный рендеринг не нужен** (Шаг 1: вне области); `httpx` + SSRF-транспорт не меняются.
- **Слой разметки для Miravia НЕ добавляется** (как 411/412): реальной разметки не видно, стабильные селекторы неизвестны; выдуманные дали бы ложный «контракт». Только общий каскад JSON-LD -> OpenGraph -> Microdata -> title. Если поле не найдено, оно пусто для ручного ввода. Риск «junk title / нет разметки» — долг 456; оценка встроенного JSON страницы — отдельная задача после появления реальных ответов.
- **Редиректы**: механизм сервиса (`product_identity(response_url) != source_id` -> `redirected_off_product`) работает для Miravia как есть; редирект на тот же товар **и тот же вариант** на разрешённом хосте принимается (идентичность включает `<id>`, SKU и все сохранённые сырые сегменты запроса, слаг и локаль не важны; D-6); главная, страница входа/капчи, другой товар, другой вариант, потеря `-s`, `m.miravia.es` отклоняются (деградация к ручному вводу). Off-list цель скачивается и отбрасывается (как в 411/412, долг 457).
- **Фикстуры синтетические.** Cassettes пишутся вручную по типовым структурам (OpenGraph + JSON-LD `Product`) с заголовком `# Synthetic fixture (WISHENKA-413): hand-written, not recorded from the live site`; живой запрос на Шагах 3-4 не делается.
- **Anti-bot (решение D-8): новые сигнатуры в `CHALLENGE_SIGNATURES` НЕ добавляются.** Токены защиты Miravia неизвестны. Деградация: статусы 403/429/503, общие сигнатуры, редирект на нетоварную страницу защиты. Следствие (accepted): 200 OK со страницей защиты без известных токенов и без редиректа не распознаётся. Долг Шага 7 (смежно с 455, 444, 456, 445).

## Implementation Plan

Малые вертикальные срезы (разработка Шага 4):

1. **`MiraviaRule`** (`marketplaces.py`): always-on класс в `_BUILTIN_RULES` (последним), использует существующие хуки (`store_name_overrides_page`, `strict_pricing`, `requires_product_url`, `matches`, `matches_host`, `product_identity`, `clean_url`) и новые `strict_number_format = True`, `strict_offer_currencies = True`, `require_bound_offer = True` (срез 2); экспорт в `__all__`. Новые атрибуты `strict_number_format: bool = False`, `strict_offer_currencies: bool = False`, `require_bound_offer: bool = False` добавляются в `BaseMarketplaceRule` (остальные правила не меняются и наследуют `False`).
2. **Строгий разбор и деградация**: `parser.py` получает хуки D-9/D-10 и проверку привязки предложения D-12. `service.py` явно возвращает пустые цену и валюту Miravia при любом fallback (D-11). Путь сохранения, схемы, модели, БД и формы меняются для сохранения отсутствующей валюты; другие магазины сохраняют прежние defaults. `fetcher.py`, `cassettes.py`, `rules_config.py`, `KNOWN_STORES`, `CHALLENGE_SIGNATURES` не меняются.
3. **Cassettes и тесты** (`tests/test_miravia_support.py`, `tests/cassettes/marketplaces/miravia_{product,antibot}.yaml`) — **пишутся ПЕРВЫМИ на Шаге 3** (Шаг 3 красные тесты и cassettes -> Шаг 4 срезы 1-2); позиция в списке не означает «тесты после реализации».
4. **Документация** (`doc/dev/items.md`, Шаг 8): список магазинов, правило Miravia, denylist, хуки `strict_number_format`, `require_bound_offer`, известные ограничения, число cassettes (16 -> 18).

**Mandatory — Failing Repro (Шаг 3).** Красные автоматические тесты ДО production-кода, без сети. Все значения «до задачи» (guard-утверждения 2, 18, 21, 25-27, 30) автор Шага 3 перемеряет на НЕИЗМЕНЁННОМ коде и записывает литералами (проектные измерения — в Research), а не выводит из желаемого поведения.

- **Файл**: `tests/test_miravia_support.py`, по образцу `tests/test_temu_support.py`: `pytestmark = pytest.mark.timeout(15)`; автофикстура `_offline_dns`: подмена `wishenka.items.fetcher.resolve_and_validate_host` на **пер-хостовую** (`_PUBLIC_HOSTS = {miravia.es, www.miravia.es, m.miravia.es, plain.example, ozon.ru, www.ozon.ru}` -> `["8.8.8.8"]`; литеральные IP идут в реальный `resolve_and_validate_host`, поэтому `127.0.0.1` НЕ выглядит разрешённым; иной хост -> `SSRFError`, фиксируется как неожиданный), `clear_dns_cache()`, **мета-тест** (редирект на `http://127.0.0.1/` остаётся `ssrf_blocked`, стаб не делает loopback «разрешённым»); автофикстура сброса `MarketplaceRegistry.reset_to_defaults()` после каждого теста (внешний файл правил используется в п. 26); хелперы `_config(responses)` через `offline_replay_route(responses)` (`wishenka/items/fetcher.py:203-210`, `Mapping[str, tuple[int, Mapping[str, str], bytes]]`) и `PreviewTransportConfig(default=..., mounts={})`, `cassette_replay_routes` для cassettes. Тесты правила/очистки/парсера работают на уровне реестра/экстрактора; сервис включается только для проводки (пункты 18-24).
- **Константы** (синтетические, форма пути — допущение): `PID = "1234567890"`, `OTHER_PID = "1234567891"`, `SKU = "9876543210"`, `SLUG = "some-product-name"`, `PATH = f"/p/{SLUG}-i{PID}-s{SKU}.html"`, `PATH_NOSKU = f"/p/{SLUG}-i{PID}.html"`, `PATH_NOSLUG = f"/p/i{PID}.html"`, `BASE = "https://www.miravia.es"`, `IN_SCOPE_HOSTS = ("miravia.es", "www.miravia.es")`, `NOISE = "utm_source=x&gclid=g&fbclid=f"`.
- **Нумерованные утверждения** (желаемое поведение). Статус «красный/зелёный сегодня» ниже: **ИЗМЕРЕНО** на неизменённом коде там, где помечено; остальное **ПРОГНОЗ** по построению (правила нет, значит любое утверждение про `get_rule`, «Miravia», канонизацию красное). Автор Шага 3 обязан измерить каждое и записать фактический список в роадмап (в 412 такой список в плане оказался неточным).

  **Хосты и область**
  1. Для каждого из двух хостов `get_rule(f"https://{host}{PATH}")` не `None`, `MarketplaceRegistry.derive_store_name(url) == "Miravia"` и `parser.derive_store_name(url) == "Miravia"` (до: `None` / `None` / `"miravia.es"`, измерено); голый `get_rule("miravia.es")` и `get_rule("www.miravia.es")` тоже находят правило; `MIRAVIA.ES` в верхнем регистре — тоже. Множество разрешённых хостов в тесте (по списку кандидатов из п. 2 плюс `miravia.es.`) равно ровно этим двум. **Красный** (измерено: `get_rule` -> `None`).
  2. **Guard области** (зелёный до и после; литералы из Research, ИЗМЕРЕНО): для каждого хоста `m.miravia.es`, `www.m.miravia.es`, `www.www.miravia.es`, `www.es.miravia.es`, `www.foo.miravia.es`, `es.miravia.es`, `share.miravia.es`, `s.miravia.es`, `miravia.es.`, `www.miravia.es.`, `miravia.es.evil.example`, `notmiravia.es`, `miravia.com`, `www.miravia.com`, `miravia.cn`, `miravia.mx` на `https://<host>{PATH}?spm=a2o.b&utm_source=x&sku=5&scm=z&pvid=1`: `get_rule(url) is None`, `MarketplaceRegistry.derive_store_name(url) is None`, `clean_url(url)` равен входу без `utm_source` (литерал), `parser.derive_store_name(url)` равен литералу из Research (`www.m.miravia.es` -> `"m.miravia.es"`, `www.www.miravia.es` -> `"www.miravia.es"`, `www.es.miravia.es` -> `"es.miravia.es"`, `www.foo.miravia.es` -> `"foo.miravia.es"`, `miravia.es.` и `www.miravia.es.` -> `"miravia.es."`, `www.miravia.com` -> `"miravia.com"`, остальные = собственный хост). Для `www.www.miravia.es` голым доменом `get_rule(...) is None`. НЕ утверждать «Miravia» для этих хостов. Для `m.miravia.es`: страница с ценой без валюты -> `extract(...).currency == "RUB"`, `store_name == "m.miravia.es"`; `og:site_name="Other"` побеждает; `fetch_preview("https://m.miravia.es/p/x-i1234567890.html")` на нормальной странице -> `is_fallback is False` (ИЗМЕРЕНО: название `Target`, цена `12.34 EUR`, `store_name="m.miravia.es"`). `ftp://miravia.es/...`, ссылка с `\n` внутри и идентификатор из арабо-индийских цифр: baseline фиксируется в guard; для них действует безопасная обработка из п. 10 при применимости правила.
  3. **Порт и credentials — guard совместимости**: URL `https://miravia.es:8443{PATH_NOSKU}`, URL с credentials и `:bad` проходят прежний путь без правила Miravia (D-7). Зафиксировать результаты `get_rule`, `clean_url`, `derive_store_name` и сервисного вызова на неизменённом коде и сравнить после изменения; порт 8443 прежде даёт `get_rule is None`, `derive_store_name == "miravia.es"`. Credentials и невалидные порты остаются под действующей защитой безопасности, без ослабления SSRF.

  **Очистка (`clean_url`), денилист (D-1)**
  4. Для обоих хостов `{host}{PATH}?{NOISE}` очищается до `https://{host}{PATH}`; `{PATH}?{NOISE}&sku=5` -> `{PATH}?sku=5`. Для `{PATH}?foo=bar&spm=a&scm=z&pvid=1&clickTrackInfo=x&baz=1` все параметры остаются дословно и в исходном порядке. Проверить каждое имя из списка неподтверждённых ключей, включая регистр (`SPM`), а также `q=a%20b` и `c=d+e`. `UTM_SOURCE`, `GCLID`, `FBCLID` удаляются без учёта регистра. Внешняя конфигурация не должна расширять Miravia denylist. `PATH_NOSKU`, `PATH_NOSLUG`, `#reviews`, `#variant=red` и идемпотентность также проверяются. Измерить красные и зелёные проверки на Шаге 3.
  5. Вариант и товар не теряются: путь с `-s{SKU}` и неизвестные параметры `?sku=5`, `?skuId={SKU}`, `?variant=blue`, `?SKU_ID=1` сохраняются. Identity содержит PID, SKU, упорядоченные сохранённые сырые сегменты запроса и фрагмент (D-6): различающиеся параметры или фрагмент дают разные identity, очистка шумовых ключей не меняет identity. **Красный** (правила нет).
  6. Схема и хост: `http://miravia.es{PATH}?utm_source=x` -> `http://miravia.es{PATH}` (схема пользователя сохраняется, **не** переписывается в `https`); `HTTPS://WWW.MIRAVIA.ES{PATH}` -> `https://www.miravia.es{PATH}` (регистр схемы и хоста нормализуется — безопасно, DNS нечувствителен к регистру); `miravia.es` и `www.miravia.es` **не сворачиваются** друг в друга (два результата различны; осознанно, D-2). **Красный** для `MIRAVIA.ES` (до: регистр сохраняется), прочее проверяется по факту.
  7. Региональное оформление сохраняется как дал пользователь: ведущие сегменты `/es/`, `/es-es/`, `/p/`, `/es/p/` перед конечным сегментом остаются на месте; ссылки, отличающиеся только таким оформлением, дают РАЗНЫЕ результаты (не сводятся, DoD п. 1/4); три и более ведущих сегмента -> не товарная ссылка (п. 9).
  8. Идемпотентность: `clean(clean(u)) == clean(u)` для всех строк п. 4-7, 9, 10 и `product_identity(clean(u)) == product_identity(u)`.
  9. **Нераспознанные формы -> не товар, ссылка буквально как дал пользователь**: `/`, `/es/`, `/search?q=x`, `/c/electronics`, `/shop/some-seller`, `/p/{SLUG}.html` (нет `-i<id>`), `/p/x-i12345.html` (id короче 6 цифр), `/p/x-i1234567890.htm`, `/p/x-i1234567890.HTML`, `/p/x-I1234567890.html`, `/p/x-i1234567890.html/` (хвостовой `/`), `//p/x-i1234567890.html`, `/p//x-i1234567890.html`, `/./x-i1234567890.html`, `/../x-i1234567890.html`, ведущий сегмент, который ДЕКОДИРУЕТСЯ в `.` или `..` (`/%2e/x-i1234567890.html`, `/%2E/x-i1234567890.html`, `/%2e%2e/x-i1234567890.html`, `/.%2e/x-i1234567890.html`, `/%2e./x-i1234567890.html`, `/p/%2e%2e/x-i1234567890.html`; ИЗМЕРЕНО: `_temu_slug_is_safe("%2e%2e")`, `("%2E")`, `("%2e.")`, `(".%2e")`, `(".")` равны `True`, поэтому одной делегации мало), `/a/b/c/x-i1234567890.html` (3 ведущих сегмента), `/p/x-i1234567890-s.html`, `/p/x-i1234567890-sabc.html`: `product_identity is None`, `clean_url` буквально равен входу, включая `?utm_source=x&q=a%20b#variant=red`, `HtmlMetadataExtractor` не вызывается (п. 20). Граничные принимаемые: id ровно 6 и ровно 20 цифр; id из 21 цифры не принимается.
  10. **Небезопасные входы -> не товар** (`product_identity is None`, `clean_url` = исходная строка для распознанного хоста, без исключения): сырые `\n`, `\r`, `\t`, пробел внутри ссылки; арабо-индийские и полноширинные цифры в `-i`/`-s`; в сегментах пути `%0A`, `%0D`, `%00`, `%1F`, `%7F`, `%20`, `%2F`, `%5C`, `%25`, `%252F`, `%3F`, `%23`, обрезанный `%`, `%zz`, невалидный UTF-8 (`%C3` отдельно), сырой не-ASCII и `;params` в пути, `..` внутри сегмента (в том числе после декодирования: `a%2e%2eb`), сегмент, декодирующийся в `.`/`..`, сегмент длиннее 200 символов, backslash; некорректные URL и хосты вне области проверяются отдельно как guard п. 2-3; **сохраняемый** (не шумовой) параметр с небезопасным текстом: `a=b|c`, `a=%0A`, `a=%zz`, `a=<x>`, `a=b;c`, `a=b?c`, `[`, `]`, не-ASCII, значение длиннее 512 символов, запрос в сумме длиннее 2048; общая длина ссылки > 4096. Положительные границы: сегмент ровно 200 символов, `%C3%A9`, кириллица в `%XX`; **подтверждённый шумовой** сегмент с «небезопасным» содержимым (`utm_source=a|b`) НЕ блокирует ссылку (он удаляется до проверки); `spm=a|b` и `clickTrackInfo=a;b` остаются неподтверждёнными и вызывают безопасную деградацию. Состязательные входы по 100k символов (повтор `-i`, `%`, `&`, `=`) обрабатываются за ограниченное время (линейно; на проверку отдаётся только строка ≤ 4096 символов). Для входов, которым соответствует правило Miravia, сервис деградирует `not_a_product_link` без сети. Ссылки вне применимости правила проходят прежний путь (п. 2-3).
  11. Identity (D-6): compare a collision-free serialization of PID, optional SKU and the ordered list of retained raw query segments. Ignore only classified tracking segments; preserve duplicates, raw encoding and order. `sku=red`, `sku=blue`, missing `sku`, and reordered retained segments are distinct. Same PID/SKU/query across allowed hosts is equal; changed SKU is unequal. Fragment is retained in clean URL; compare its exact value too. No fragment normalization. Noise-only changes do not affect identity. These cases are red before implementation.
  12. Логирование очистки: одно событие `marketplace_url_cleaned` на очищенную ссылку с `url_domain == "miravia"` (константа), `removed_keys` — только имена удалённых ключей; значения параметров, идентификатор и слаг в логах отсутствуют (`caplog`); для нетоварной ссылки очистка и событие не выполняются. **Красный** (до: `url_domain` = хост).

  **Цена и валюта (`HtmlMetadataExtractor.extract`, `base_url=BASE+PATH`)**

  Во всех положительных тестах п. 13, 16, 18 и 31 HTML содержит проверяемую привязку D-12: у каждого актуального JSON-LD Offer есть `url == BASE+PATH`, входной и итоговый URL буквально равны ему после очистки подтверждённых трекеров и не содержат сохранённых query или фрагмента; `sku` отсутствует или произвольный и не используется для сопоставления. Цена из OG/Microdata сама по себе не проходит D-12; формат OG/Microdata проверяется отдельным unit-тестом преобразования, без утверждения о принятии в Miravia preview. Там, где D-12 не выполнено, оба поля пусты независимо от остальных утверждений. Тесты ошибок п. 14–18 строятся на привязанном предложении, чтобы независимо проверить формат и валюту.
  13. Испанские форматы и EUR (строгий режим включён правилом): JSON-LD `price="12.34"`+`priceCurrency="EUR"` -> `12.34`/`EUR`; OpenGraph `product:price:amount`/`:currency` -> то же только в unit-тесте преобразования, без принятия в Miravia preview; `"12,34 €"`, `"€ 9,99"`, `"1.234,56 €"`, `"1 234,56 €"`, `"1 234,56 €"`, `"12,34€"`, `"EUR 12,34"`, `"12,34 EUR"`, `"€12.99"` -> значение без искажения и `EUR`. ИЗМЕРЕНО: **формат разбирается уже сегодня**, но проверка привязки D-12 — новая.
  14. Неоднозначная валюта -> ОБА поля пусты (реиспользуется `strict_pricing`): цена без валюты, `"$12.34"`, `"12,34 $"`, `"¥ 100"`, `priceCurrency="???"` -> `price is None` и `currency is None`. **Красный** (ИЗМЕРЕНО: `12.34/RUB`, `12.34/USD`, `100/CNY`, `5/RUB`). Guard: тот же ввод на `https://www.ozon.ru/...` даёт как до задачи (литералы измерить).
  15. Уровень сервиса: цена без валюты -> `preview.price is None` и `preview.currency is None` (красный).
  16. Несколько цен -> цена и валюта пусты: `AggregateOffer` `lowPrice != highPrice`; `offers` — список двух разных цен (ИЗМЕРЕНО: красные, до: цена `1`/`EUR`). Не неоднозначность (ИЗМЕРЕНО: зелёные, `1`/`EUR`): список одинаковых привязанных цен; `priceSpecification` с `ListPrice`/`StrikethroughPrice` рядом с текущей ценой берёт текущую (измерить). Равные `AggregateOffer` low/high проверяются отдельно в unit-тесте разбора, но агрегат сам по себе не является конкретным Offer по D-12 и в preview цену не даёт. Неоднозначность JSON-LD блокирует цену и из OpenGraph.
  17. Валюта без цены: `price is None`, `currency is None`; название/изображение заполняются (ИЗМЕРЕНО до: `None`/`EUR` -> красный). Пустая страница `<html></html>`: без исключения, поля пусты, `store_name == "Miravia"` (до: `None`/`RUB`, `"miravia.es"`).
  18. **Строгий формат числа (D-9, хук `strict_number_format`)**. Правило: цена, чей СЫРОЙ текст (строка) содержит число с РОВНО ОДНИМ разделителем (`.` или `,`; пробелы-разделители сначала убираются), за которым РОВНО ТРИ цифры, и с НЕНУЛЕВОЙ целой частью, неоднозначна -> `price is None` и `currency is None`. Для хоста Miravia (ПРОГНОЗ после реализации; измеренный результат ТЕКУЩЕГО парсера в скобках, красный): `"1.234 €"` -> `None`/`None` (было `1234`/`EUR`), `"12,345 €"` -> `None`/`None` (было `12345`), `"12.345 EUR"`, `"EUR 1.234"`, `"01.234 €"`, `"1 234.567 €"` -> `None`/`None` (были `12345`, `1234`, `1234`, `1234567`); строковая цена `"1.234"` без символа (JSON-LD `"price": "1.234"`, OpenGraph `content="1.234"`) -> `None`/`None` (была `1234`). Остаются однозначными и разбираются как сегодня (зелёные до и после; измерено): `"1,234.56 €"` -> `1234.56`/`EUR`, `"0,500 €"` и `"0.500 €"` -> `0.5`/`EUR` (нулевая целая часть), `"12,34 €"` -> `12.34`, `"1.234,56 €"` -> `1234.56`, `"1 234,56 €"` -> `1234.56`, `"1234 €"` -> `1234`, `"1.234.567 €"` и `"1,234,567 €"` -> `1234567` (несколько разделителей: явные группы), `"1.2345 €"` -> `1.2345`, целые. **Источники**: правило применяется ко всем источникам цены, читаемым общим каскадом в строгом режиме (JSON-LD, OpenGraph, Microdata `content`/текст разметки): все они попадают в одну точку (`price_raw` перед `parse_decimal_price`), где доступен сырой тип. **Что обнаруживается, а что нет**: JSON-число (`"price": 1.234`, тип `float` после `json.loads`) сырого текста не имеет (`1.230` читается как `1.23`) и считается однозначным числом -> `1.234`/`EUR` (измерено); JSON-строка и любой текст разметки -> проверяются. Следствие (принято): машинная строка `"1.234"` (точка как десятичная, три знака) тоже отбрасывается — консервативная потеря, цена вводится вручную. Уровень сервиса: то же -> `preview.price is None` и `preview.currency is None`. **Не** заявлять, что `1,234.56 €` — отклонение.

  **Название магазина**
  19. `extract` для страницы с `og:site_name="Miravia"`/`"Miravia España"`/другой строкой или `brand` на обоих хостах -> `store_name == "Miravia"` (правило побеждает; красный: до `og:site_name` побеждает, `"Other"` ИЗМЕРЕНО; `og:site_name="Miravia"` зелёный). Guard: на `https://www.ozon.ru/...` побеждает `og:site_name`; на `m.miravia.es` с `og:site_name="Miravia Mobile"` побеждает `og:site_name`.

  **Сервис: проводка, нетоварные ссылки, редиректы, anti-bot**
  20. `fetch_preview(f"https://miravia.es{PATH}?{NOISE}&sku=5")` -> `preview.url == f"https://miravia.es{PATH}?sku=5"`, `store_name == "Miravia"`; offline route содержит только очищенный URL. Длинная ссылка на двух хостах с `utm_source=share&from=share&_x_share_id=abc` теряет только `utm_source`; неподтверждённые `from` и `_x_share_id` сохраняются. Короткая `https://share.miravia.es/abc123` вне области, её поведение прежнее. Сохранённые параметры исключают цену по D-12.
  21. Нетоварная ссылка на разрешённом хосте (`https://www.miravia.es/search?q=x&utm_source=y`, `https://miravia.es/`, `/p/slug.html`) -> сеть не вызывается, `is_fallback`, `fallback_reason == "not_a_product_link"`, `store_name == "Miravia"`, `preview.url` буквально равен входу, `price is None`, `currency is None`, `image_url is None`. До страница поиска скачивалась и разбиралась.
  22. Редиректы (`offline_replay_route`: `URL: (302, {"location": "<цель>"}, b"")`, `<цель>: (200, HTML_HEADERS, html)`; следование — штатный `follow_redirects=True`; DNS-подмена п. 2). **Положительный контроль** (тот же товар и тот же вариант, D-6): вход `https://miravia.es/es/p/slug-i{PID}-s1.html?utm_source=x` (запрос на `https://miravia.es/es/p/slug-i{PID}-s1.html`) -> 302 на `https://www.miravia.es/p/other-slug-i{PID}-s1.html?gclid=x` (идентичность PID/SKU и пустого сохранённого запроса совпадает) -> `is_fallback is False`, название/изображение извлечены, но цена/валюта пусты по D-12 из-за отличия итогового URL; вход без `-s` (`.../p/slug-i{PID}.html`) -> 302 на `https://miravia.es/p/i{PID}.html` (идентичность PID и пустого сохранённого запроса совпадает, без `-s` с обеих сторон) -> `is_fallback is False`, цена/валюта пусты по D-12 из-за отличия пути. **Отрицательные** (целевая страница с нормальной OG-разметкой и ценой): (a) `https://www.miravia.es/` (главная); (b) `https://www.miravia.es/login` (вход/защита); (c) `https://m.miravia.es/p/x-i{PID}.html` (хост вне перечня, тот же `PID`); (d) `https://www.miravia.es/p/x-i{OTHER_PID}.html` (другой товар); (e) `https://www.miravia.es/p/x.html` (нет id); **варианты (D-6, консервативно)**: (f) источник `-s1` -> цель `-s2` того же `PID`; (g) источник `-s1` -> цель того же `PID` БЕЗ `-s`; (h) источник БЕЗ `-s` -> цель того же `PID` С `-s{SKU}` (идентичность различается: решение — деградация, закреплено) -> `is_fallback is True`, `fallback_reason == "redirected_off_product"`, `url` — очищенная исходная ссылка, `store_name == "Miravia"`, данные целевой страницы в карточку не попали, исключения нет. Измерено до: редирект на главную и на другой товар не деградируют (красные); редирект с другим вариантом не проверяется (ПРОГНОЗ красный); редирект на `m.miravia.es` без правила не проверяется (guard п. 2). Принятая цена: обычный редирект на SKU по умолчанию тоже деградирует к ручному вводу (цена могла бы относиться к другому варианту). Дополнительно: источник `?sku=red` -> цель `?sku=blue`, без `sku`, либо с добавленным параметром: деградация `redirected_off_product`; одинаковый сохранённый query с отличиями только в подтверждённых трекерах проходит; добавление, удаление или изменение `spm` и `pvid` вызывает деградацию. Повторить все эти случаи на свежем ответе и кеш-пути. Ссылка `#variant=red` сохраняет фрагмент; изменение или потеря фрагмента при сравнении ведёт к деградации. Кеш-путь: тест с `PreviewCache`/`CacheEntry` (как `test_temu_support.py`), в котором закэшированные метаданные с `urls[-1]` на `m.miravia.es`, с другим `pid` или другим/потерянным `-s` проходят ту же сверку.
  23. SSRF на редиректе не ослаблен (guard, зелёный до и после; ИЗМЕРЕНО до: `ssrf_blocked`): `https://www.miravia.es{PATH_NOSKU}` -> 302 с `location: http://127.0.0.1/` -> `fallback_reason == "ssrf_blocked"`; также `http://169.254.169.254/`; маршрут для литерал-IP в `responses` НЕ добавляется; DNS-подмена пер-хостовая; результат не зависит от подмены (мета-тест).
  24. Anti-bot: (a) cassette `miravia_antibot` (статус **403**) -> `is_fallback=True`, `fallback_reason="anti_bot_challenge"`, `store_name="Miravia"` (до ИЗМЕРЕНО: причина верная, `store_name == "miravia.es"` -> красный только по имени), `url` равен ссылке из cassette, заголовка защитной страницы в карточке нет; (b) inline 200 OK с общей сигнатурой (`Access Denied` в `<title>`; ИЗМЕРЕНО до: `anti_bot_challenge`) -> то же; (c) 503 -> `is_fallback=True`, `fallback_reason == "http_error"` (ИЗМЕРЕНО, зелёный по причине); (d) тело product-cassette не содержит ни одной сигнатуры (`[sig for sig in CHALLENGE_SIGNATURES if sig in body.lower()] == []`, в частности `waf`, `access denied`); (e) **guard**: `CHALLENGE_SIGNATURES` равен литеральному списку из 30 записей до задачи (решение D-8: сигнатуры Miravia не добавляются).
  25. Неполный/пустой ответ: страница с `og:title` без цены -> `is_fallback is False`, `title` есть, `price is None`, `currency is None`; пустое тело -> без исключения.

  **Cassette и совместимость**
  26. Cassette `miravia_product` через `cassette_replay_routes`: для грязного входа `https://miravia.es/es/p/x-i{PID}-s{SKU}.html?utm_source=share` -> `is_fallback=False`, `title`, `price` (число), `currency` (из JSON-LD, `EUR`), `image_url`, `store_name == "Miravia"`, `url == https://miravia.es/es/p/x-i{PID}-s{SKU}.html`. Offer содержит явно вложенный `url`, буквально равный очищенному исходному и конечному URL согласно D-12; SKU не используется. Это синтетический условный успешный сценарий, а не подтверждение реальной разметки Miravia.
  27. Совместимость (guard): `tests/test_temu_support.py`, `tests/test_aliexpress_support.py`, `tests/test_amazon_es_support.py` и тесты прочих магазинов проходят БЕЗ правок; таблица `clean_url`/`derive_store_name`/`get_rule` для Ozon, Wildberries, Яндекс Маркет, Авито, Мегамаркет, Amazon.es, Amazon.com, AliExpress, Temu и неизвестного домена совпадает с литералами «до» (ИЗМЕРИТЬ); `[type(r) for r in _BUILTIN_RULES]` равен `[AmazonEsRule, AliExpressRule, TemuRule, MiraviaRule]` (до: три первых; `MiraviaRule` добавлен последним); внешний файл правил (`MarketplaceRegistry.configure`) не убирает правило Miravia (always-on; образец теста 411/412); `strict_number_format` равен `True` только у `MiraviaRule` (`[r.strict_number_format for r in _BUILTIN_RULES] == [False, False, False, True]`, у `OzonRule` и базового правила `False`).
  28. Дефолты типов (guard): `ExtractedMetadata()` и `ItemPreviewDTO()` по умолчанию `currency == DEFAULT_CURRENCY`.
  29. **Отсутствие валюты сквозным путём**: все fallback Miravia (403/429/503, таймаут, ошибка сети, SSRF, `not_a_product_link`, `redirected_off_product`, ошибка парсера и кеш-путь) возвращают `price is None` и `currency is None`; неполный или неоднозначный ответ тоже. Через HTML preview и bot проверить, что нет скрытого RUB; сохранить желание без цены и валюты и перечитать через репозиторий/API/UI: оба поля пусты. Ручной ввод цены требует явной валюты; после ввода `12.34 EUR` сохранение и чтение дают эту пару. Существующая не-Miravia карточка и явная RUB сохраняют baseline (D-11).
  31. **Currency ambiguity (D-10):** JSON-LD offers `10 EUR` and `10 USD` produce `price is None` and `currency is None`; repeat for an unknown or missing currency on one offer and across nested `offers`/`priceSpecification`. Two current offers with identical price and explicit same currency still succeed; a conflicting strikethrough list price is ignored. Verify extractor and preview service, and verify other marketplaces retain their baseline behavior.
  32. **Привязка цены к ссылке предложения (D-12):** синтетический JSON-LD Product с
      непосредственно вложенным Offer, у которого `url == BASE+PATH`, содержит цену `12,34 EUR`.
      При исходном и итоговом URL `BASE+PATH` цена принимается независимо от отсутствия SKU,
      произвольного `Offer.sku` и наличия `-s` в пути. Отсутствие `Offer.url`, другое значение
      пути, схемы, хоста или иной URL после редиректа очищают оба поля. Входы `?sku=blue`,
      `?variant=blue` и `#variant=blue` дают пустые цену/валюту вне зависимости от совпадения
      `Offer.sku`: семантика селекторов не проверена. То же при нескольких несовместимых Offer,
      косвенной связи `@id`, OG/Microdata-only и незавершённом обходе. Title/image/store остаются
      доступны. Повторить через свежий preview, redirect и cache на обоих хостах; для редиректа
      на иной URL D-6 может принять title, но цена всё равно пустая. В тесте явно указать, что
      fixture не подтверждает наличие или корректность разметки на живой Miravia.
  33. **Ограничение до усечения (D-10):** исходное разветвлённое дерево с множеством коротких списков и суммарно 201 посещаемым узлом блокирует оба поля, даже если конфликт найден за бюджетом; отдельно проверить 201-й элемент одного списка, глубину 17 и многочисленные `ListPrice`. Точно 200 посещённых узлов без оставшейся работы и глубина 16 допускаются; при незавершённом обходе fallback на OG/Microdata запрещён. Проверить несколько блоков с суммарно более 200 узлами и такие же границы при extraction и fresh service. Cache возвращает только уже проверенные метаданные; guard других магазинов не меняется.
  34. **Все JSON-LD блоки (D-12):** первый блок содержит полностью связанный Offer и title; второй содержит другой Product, несвязанный Offer или конфликтующую цену/валюту. Цена и валюта пусты, хотя прежний каскад прекратил бы обход после первого блока. Повторить с обратным порядком, допустимым одинаковым связанным Offer, некорректным или непроверяемым блоком и суммарным исчерпанием бюджета. Проверить extractor и fresh service, отсутствие OG/Microdata fallback и guard для прочих магазинов.
  30. **Guard: другие магазины парсят цены как сегодня** (зелёный до и после; ИЗМЕРЕНО): для `https://www.temu.com/...`, `https://aliexpress.com/...`, `https://www.ozon.ru/...` строки из п. 18 дают те же результаты, что и сейчас (литералы измерены: `"1.234 €"` -> `1234`/`EUR`, `"12,345 €"` -> `12345`/`EUR`, `"0,500 €"` -> `0.5`, `"1,234.56 €"` -> `1234.56`, `"01.234 €"` -> `1234`, `"1.234.567 €"` -> `1234567`), то есть `strict_number_format` на них не действует; `parse_decimal_price` на тех же строках без изменений.

- **Как форсировать падение без внешних зависимостей**: inline-HTML и cassettes, DNS подменён пер-хостово. Пока правила нет, красные: п. 1, 3 (в части `get_rule`), 4-12, 14-19, 20, 21, 22 (позитивный контроль в части `url`/`store_name`, все отрицательные), 24 (a),(b) только по `store_name`, 25 в части `store_name`, 26, 27 (в части `_BUILTIN_RULES`/внешнего файла), 29 (включая 403, SSRF и сохранение). Зелёные до и после (ИЗМЕРЕНО там, где помечено): п. 2, 20 (короткая ссылка), 23, 24 (c),(d),(e), 27 (таблица других магазинов), 28. **Прогноз, не измерение**: пункты 4-12, 21-22 в деталях, 26-27; автор Шага 3 обязан измерить и исправить этот список в роадмапе.
- **Cassette-план (согласован с `--verify`, `tests/test_marketplace_cassettes.py:72`)**: два файла в `tests/cassettes/marketplaces/`: `miravia_product.yaml` (`marketplace: miravia`, `scenario: product`, `interactions[0].request.uri = https://miravia.es/es/p/x-i1234567890-s9876543210.html` (то, что `clean_url` строит из грязного входа п. 26), ответ 200 с `og:title`, `og:image`, JSON-LD `Product` с одним оффером, у которого `sku: "9876543210"`, `url` — ровно URI запроса, и `price` (`"14,99 €"` или `"14.99"` + `priceCurrency: EUR`); не содержит ни одной сигнатуры `CHALLENGE_SIGNATURES`; не деградирует на неизменённом коде и имеет `title`) и `miravia_antibot.yaml` (`scenario: antibot`, `uri = https://www.miravia.es/p/slug-i1234567890.html`, **статус 403** с телом защитной страницы). 403 выбран намеренно: текущий код уже деградирует на 403, существующий `--verify` остаётся зелёным на Шаге 3 (ИЗМЕРЕНО по inline-эквиваленту). 200-OK-challenge, редиректы и неоднозначные цены — inline. URI в cassette уже канонические (общая `clean_url` в `cassettes.py` их не меняет, долг 453). Заголовок файлов: `# Synthetic fixture (WISHENKA-413): hand-written, not recorded from the live site`. Число cassettes 16 -> 18.
- **Последовательность**: research (этот документ) -> красные тесты и cassettes (Шаг 3, ПЕРВЫМИ, до production-кода) -> реализация `MiraviaRule` до зелёного (Шаг 4).

## Architecture

### Модули и ответственность

```mermaid
flowchart LR
  UI[Wish form / API] --> SVC[service.ItemPreviewService]
  SVC -->|clean_url| REG[marketplaces.MarketplaceRegistry]
  REG -->|builtin first, raw-host and URL check| MIR[MiraviaRule NEW]
  REG -->|builtin| TEMU[TemuRule]
  REG -->|builtin| ALI[AliExpressRule]
  REG -->|builtin| AMZ[AmazonEsRule]
  REG -->|snapshot rules| SNAP[Ozon/WB/... + external config]
  REG -->|fallback| GEN[generic clean_url]
  MIR -->|non-product or unrecognized form| RAW[Return original URL]
  MIR -->|fixed confirmed tracking keys| TRK[Miravia narrow denylist]
  SVC -->|rule.requires_product_url: product_identity before and after fetch| MIR
  SVC -->|fetch, every redirect SSRF-validated| FET[fetcher]
  SVC -->|is_challenge: existing signatures, no new Miravia ones| SIG[CHALLENGE_SIGNATURES]
  SVC -->|extract| PAR[parser.HtmlMetadataExtractor]
  UI --> FORM[Web and bot form]
  FORM --> STORE[Wishlist service / repository]
  STORE --> DB[(SQLite nullable currency)]
  PAR -->|_lookup_rule: strict_pricing and Miravia hooks| REG
  PAR -->|generic cascade only| CASC[JSON-LD / OG / Microdata / title]
```

| Модуль | Изменение | Ответственность |
| ------ | --------- | --------------- |
| `wishenka/items/marketplaces.py` | Новый `MiraviaRule`, три parser-хука и default-true URL-предикат реестра (D-7). | Распознавание, очистка, идентичность товара |
| `wishenka/items/parser.py` | **Изменяется**: проверка сырого числа, границ исходного дерева, валют и явного URL предложения по D-9/D-10/D-12; не связанные цены не попадают в результат | цена/валюта |
| `items/service.py`, `items/schemas.py`, wishlist models/schemas/repository | Изменяются для пустой валюты Miravia во всех fallback и при сохранении; существующие defaults остальных случаев сохраняются (D-11). | Preview и хранение цены/валюты |
| `rules_config.py`, `fetcher.py`, `ssrf.py`, `preview_cache.py`, `cassettes.py` | Не меняются. | Существующие безопасность и fetch |
| `wishlists/db_models.py`, Alembic migration, web templates/routes, bot capture | Меняются по D-11; null валюты сохраняется и не отображается как RUB. | Хранение и ручной ввод |
| `tests/test_miravia_support.py`, `tests/cassettes/marketplaces/miravia_{product,antibot}.yaml` | **Новые** | регрессионные тесты, фикстуры |
| `doc/dev/items.md` | Обновляется на Шаге 8 | документация |

Зависимости пакетов не меняются: `service -> marketplaces -> parser`, `parser -> marketplaces` лениво (уже существует). **Новых ленивых импортов, новых вызовов `get_rule`, новых ветвлений по имени магазина в общем коде нет** (долги 450, 451 не усугубляются); `KNOWN_STORES` не меняется. Для очистки Miravia использует собственный фиксированный узкий denylist, независимый от внешней конфигурации; `_temu_slug_is_safe` переиспользуется по D-5. Это **четвёртая копия шаблона правила** (хосты, `matches`, `matches_host`, `product_identity`, `clean_url`, логирование): долг 465 (общий хелпер правила) не усугубляется логикой, но растёт по числу копий; рефакторинг других правил вне области.

### Паттерны и обоснование

- **Strategy/Registry + always-on встроенное правило** (как 410/411/412): внешний файл правил заменяет базовые правила, `ConfiguredMarketplaceRule` не умеет ни точный хост, ни специальную очистку; правило Miravia не пропадает при `marketplace_rules_path`.
- **Декларативные хуки вместо ветвлений** в экстракторе и сервисе; `KNOWN_STORES` не расширяется (суффиксное сопоставление отдавало бы «Miravia» всем поддоменам и доменам-двойникам, нарушая DoD п. 1/4).
- **Denylist** (D-1), не allowlist: сознательное отличие от Temu/AliExpress (причины выше).
- **Консервативная очистка, «не переписывать ссылку в то, чего магазин не обслуживает»** (урок «мёртвой ссылки» Temu): очищенная ссылка и запрашивается, и сохраняется; поэтому **схема, хост (в нижнем регистре) и путь остаются пользовательскими**, из запроса удаляются только денилист-сегменты, фрагмент сохраняется дословно. Ничего не придумывается: ни канонический хост, ни пустой слаг, ни свёртка форм пути.
- **Пропорциональность**: ни рефакторинга 410-412, общие хуки D-7/D-10 по умолчанию сохраняют прежнее поведение; D-11 локализует новые пустые значения в Miravia-пути.

### `MiraviaRule` (`marketplaces.py`)

```python
class MiraviaRule(BaseMarketplaceRule):
    domains = ("miravia.es",)
    store_name = "Miravia"
    store_name_overrides_page = True
    strict_pricing = True
    strict_number_format = True
    strict_offer_currencies = True
    require_bound_offer = True
    requires_product_url = True

    def matches(self, domain) -> bool       # после среза www.: ровно "miravia.es"
    def matches_host(self, host) -> bool    # host.lower().strip() in {miravia.es, www.miravia.es}
    def product_identity(self, url) -> str | None
    def clean_url(self, url) -> str
```

Константы и распознаватель (все формы пути — НЕПРОВЕРЕННОЕ допущение, помечается комментарием в коде):

- `_MIRAVIA_HOSTS = frozenset({"miravia.es", "www.miravia.es"})`.
- `_MIRAVIA_MAX_URL_LEN = 4096`; `_MIRAVIA_ASCII_RE = re.compile(r"[\x21-\x7e]+")` (проверка `fullmatch` по всей строке после `.strip()`: только печатный ASCII без пробелов и управляющих; отсекает сырые `\n`, `\r`, `\t`, пробел, не-ASCII до разбора, чтобы `urlsplit` не удалял управляющие символы «молча»).
- `_MIRAVIA_ITEM_SEGMENT_RE = re.compile(r"(?:[A-Za-z0-9_.~%-]*-)?i(?P<pid>[0-9]{6,20})(?:-s(?P<sku>[0-9]{1,20}))?\.html")` — применяется `fullmatch` к конечному сегменту; ASCII-цифры `[0-9]` (не `\d`), без `$`; длина сегмента предварительно ограничена 200 (поэтому откат регэкспа ограничен: единственный кванторный фрагмент `[...]*` ≤ 200 символов, вложенных квантификаторов нет).
- `_miravia_segment_is_safe(segment)`: делегирует `_temu_slug_is_safe(segment)` (алфавит `[A-Za-z0-9_.~%-]{0,200}`, без `..`, корректные `%XX`, декодированные байты — валидный UTF-8 с неприкосновенными ASCII-байтами; отвергает `%00-%1F`, `%7F`, `%20`, `%2F`, `%5C`, `%25`, `%3F`, `%23`) **плюс** отказ для пустого сегмента и сегмента, который после percent-декодирования содержит `..` или равен `.`. Новой копии логики нет (D-5).
- Запрос: `_MIRAVIA_QUERY_SEGMENT_RE = re.compile(r"[A-Za-z0-9_.~%+:,=@/-]{1,512}")` (`fullmatch` для каждого **сохраняемого** сегмента), `_MIRAVIA_BAD_PCT_RE = re.compile(r"%(?![0-9A-Fa-f]{2})|%(?:[01][0-9A-Fa-f]|7[Ff])")` (некорректный `%` или управляющие `%00-%1F`, `%7F`); сумма сохраняемых сегментов ≤ 2048. Значения не декодируются в вывод (сохраняются сырыми).
- `_MIRAVIA_TRACKING_KEYS = frozenset({"gclid", "fbclid"})`; дополнительно допускается ASCII-префикс `utm_`, сравнение без учёта регистра. Все остальные ключи, в том числе неподтверждённые семейства Alibaba, сохраняются.

`_identify(url) -> tuple[identity, kept_query_segments, removed_keys] | None` (единый разбор для `product_identity` и `clean_url`):

1. `text = (url or "").strip()`; длина ≤ 4096 и `fullmatch` ASCII-регэкспа, иначе `None`.
2. `urlsplit(text)` (`ValueError` -> `None`); `scheme in {"http", "https"}`; `parts.netloc.lower() in _MIRAVIA_HOSTS` (это одновременно запрещает credentials, порт, хвостовую точку, не-ASCII/IDN, `www.www.`); иначе `None`.
3. Путь начинается с `/`; делится по `/`; сегментов 1-3 (0-2 ведущих + конечный); каждый проходит `_miravia_segment_is_safe`; конечный — `_MIRAVIA_ITEM_SEGMENT_RE.fullmatch`; иначе `None`. Хвостовой `/`, `//`, `;params` (не в алфавите), `.html` в другом регистре, `.htm` -> `None`.
4. Запрос делится по `&`; пустые сегменты отбрасываются; для каждого сегмента ключ/значение (`unquote_plus` **только для классификации**) проверяются только фиксированным правилом `key.lower().startswith("utm_")` или `key.lower() in _MIRAVIA_TRACKING_KEYS` -> сегмент идёт в `removed_keys` (по сырому имени ключа); остальные должны пройти `_MIRAVIA_QUERY_SEGMENT_RE.fullmatch` и не содержать `_MIRAVIA_BAD_PCT_RE`, иначе вся ссылка `None` (не товар).
5. Возврат: identity — однозначная сериализация `(pid, sku-or-None, tuple(kept_query_segments), fragment)` без потери границ, порядка, дубликатов и сырого кодирования. ASCII-цифры остаются строками. Также вернуть сохранённые сегменты и имена удалённых ключей. Такой же идентификатор строится после очистки. Удалённые трекеры в идентичность не входят.

`product_identity(url)` = `identity` из `_identify` или `None`. `clean_url(url)`: если `_identify` не `None` -> `scheme://<host в нижнем регистре><path как дал пользователь>[?<сохранённые сырые сегменты через "&">]` (фрагмент сохраняется дословно; `?` отсутствует, если сегментов не осталось); иначе вернуть исходный `url` без общей очистки и перекодирования. Логирование как у `TemuRule.clean_url`: если удалено что-то — одно событие `marketplace_url_cleaned`, `url_domain="miravia"` (константа), **только имена** удалённых ключей (весь вход — печатный ASCII без пробелов, поэтому инъекции строк лога нет), без значений, слага и идентификатора.

Почему «тот же хост, https/http как у пользователя» безопасно: в области ровно два хоста, и именно они являются целью `fetch`; мы не меняем ни схему, ни хост (кроме регистра, который в DNS и HTTP нечувствителен), ни путь, поэтому сохранённая ссылка обслуживается магазином настолько же, насколько исходная ссылка пользователя. **Не** делается `http -> https` (хотя вероятен редирект): «не переписывать в непроверенную форму» (D-2). Потеря: `miravia.es`/`www.miravia.es` и `http`/`https` варианты остаются разными строками.

`_BUILTIN_RULES = (AmazonEsRule(), AliExpressRule(), TemuRule(), MiraviaRule())`; сопоставление правил взаимно исключающее по хостам, порядок значения не имеет. Различение `www.www.miravia.es` обеспечивает существующая проверка `matches_host` по сырому хосту в `get_rule` (`marketplaces.py:608-613`); новый механизм не нужен.

Условие осуществимости (проверено по реальным местам вызова): `service.py:177-181` берёт `get_rule(target_url)` для очищенной ссылки и читает `requires_product_url`; `parser.py:638` читает `strict_pricing`; `derive_store_name` читает `store_name_overrides_page`. Очищенная ссылка снова даёт `get_rule(...) is MiraviaRule` и `product_identity` равный исходному значению (хост и путь не менялись, запрос лишь укорочен), поэтому цепочка сервиса (сверка источника и итогового URL, кеш-ключ — очищенная ссылка) согласована; очистка идемпотентна.

### Парсер, сервис, anti-bot

Парсер дополняется хуками D-9, D-10 и проверкой привязки D-12; сервис применяет D-11, anti-bot не меняется. Цена/валюта: `strict_pricing=True` включает строгий режим 411 (неоднозначное или без явной валюты => оба поля пусты; `$`/`¥` без кода неоднозначны; несколько разных цен => пусто). D-10 дополнительно запрещает выбор первого оффера при конфликте или отсутствии валюты в любом актуальном оффере. Сервис: `not_a_product_link` до сети; `redirected_off_product` на свежем и кеш-пути; деградировавшие ответы не кэшируются. Anti-bot: только существующие сигнатуры и статусы.

### Безопасность и ограничения (без ослабления)

Не меняются: SSRF-политика, DNS-проверки, таймауты, лимит размера, отказ от cookies/authorization, `PreviewCache`, `sanitize_link`. Сохраняемая/запрашиваемая ссылка состоит только из проверенного текста: печатный ASCII, `https?://` и один из двух хостов, сегменты пути безопасного алфавита (`_temu_slug_is_safe`), сохраняемые параметры по строгому алфавиту, `pid`/`-s` — `[0-9]`. Небезопасное -> не товарная ссылка (сеть не вызывается). В логах только имена ключей и константный `url_domain`. Линейность: длина входа ограничена до любого регэкспа; нет вложенных квантификаторов.

### Интерфейсы

Контракт preview сохраняет nullable `currency`; для сохранения Miravia цена и валюта могут быть null согласно D-11. Добавляются default-true внутренний URL-предикат правила и атрибуты `strict_number_format`, `strict_offer_currencies`, `require_bound_offer` (по умолчанию False). Проверка D-12 получает очищенный исходный и фактический конечный URL из сервиса; для cache используются те же сохранённые URL. Дополнительных сетевых запросов нет. Нужны nullable колонка БД и миграция, совместимые с существующими строками; новых `fallback_reason` нет.

### Решения (все вопросы закрыты)

- **D-1** denylist вместо allowlist (см. таблицу).
- **D-2** схема, хост (кроме регистра) путь и фрагмент пользователя сохраняются; `www`/без `www`, `http`/`https` не сворачиваются.
- **D-3** форма товара — допущение `/[<до 2 ведущих сегментов>/]<слаг>-i<id>[-s<sku>].html`, id 6-20 ASCII-цифр; всё иное — не товар (безопасная деградация). Нижняя граница 6 выбрана консервативно (допущение).
- **D-4** сохраняемые сегменты запроса проверяются по алфавиту `[A-Za-z0-9_.~%+:,=@/-]{1,512}` и корректным `%XX` (без управляющих); нарушение -> вся ссылка не товарная (а не молчаливое отбрасывание параметра, которое могло бы сломать вариант). Шумовой сегмент удаляется ДО проверки, поэтому «грязный» трекер не блокирует очистку.
- **D-5** `_temu_slug_is_safe` переиспользуется вызовом (без правки Temu и без новой копии логики); переименование/вынос общего хелпера — долг 465.
- **D-6** идентичность включает `pid`, необязательный `-s<sku>`, все сохранённые сырые сегменты запроса в порядке и фрагмент. Изменение, потеря или добавление любого из них при редиректе вызывают ручной ввод; шум исключён после одинаковой классификации. Это консервативно и допускает лишнюю деградацию.
- **D-7** реестр до принятия совпавшего правила вызывает default-true `accepts_url(url_or_domain)` у базовых правил; правила без метода сохраняют прежнюю семантику. Только Miravia переопределяет проверку: URL с портом, credentials, некорректным authority не матчатся; голые допустимые домены остаются поддержаны. При отказе выбор продолжается, как на прежнем коде без Miravia; защита сети остаётся прежней. Проверить guard п. 3 и все существующие правила.
- **D-8** сигнатуры anti-bot не добавляются (токены неизвестны).
- **D-9** разбор цены: для Miravia отключённый по умолчанию хук `strict_number_format` отбрасывает неоднозначные строковые числа согласно п. 18 вместе с валютой. Общий `parse_decimal_price` и поведение других магазинов сохраняются.

- **D-10** `strict_offer_currencies`, по умолчанию `False`, включён только для Miravia. До `_drop_list_prices` и до любого усечения пройти все исходные JSON-LD деревья, включая `ListPrice` и все вложенные контейнеры, с единым бюджетом не более 200 посещённых значений на весь документ и максимальной глубиной 16. Каждый объект, список и скаляр считается узлом; корень каждого блока входит в общий бюджет. Отказаться от обоих полей, если остаётся непосещённый узел при исчерпании бюджета, глубина превышена, список превышает 200 элементов, блок не разобран или обход неполон; не использовать OG/Microdata как замену. Ровно 200 узлов допустимы только при завершённом обходе. После проверки фильтровать зачёркнутые цены и сопоставлять актуальные предложения; фильтр не меняет исходное дерево. Разрешать валюту в локальном или явно унаследованном контексте каждого оффера, никогда от соседа. Разные или неопределённые валюты и цены блокируют оба поля; одинаковые числа в EUR и USD не равны. D-12 дополнительно обязателен. Остальные магазины сохраняют прежнее поведение и ограничения.

- **D-12 — explicit offer URL binding.** D-6 only compares a heuristic identity; it cannot
  establish what `-s` means. Never compare `Offer.sku` to a URL substring and never infer the
  selected variant from that substring. Accept a price only from a JSON-LD `Offer` directly
  nested under the single relevant `Product`, when the publisher explicitly supplies its
  `Offer.url` as an absolute URL exactly equal to both the cleaned original URL and the final
  fetch URL after removal of only D-1 tracking parameters. Compare scheme, authority, path and
  all retained raw query segments and fragment without decoding, reordering or rewriting; any
  difference, including a different slug or host, rejects the price. For this initial contract,
  any retained query or fragment also rejects it, because their variant semantics are unknown.
  The value of `Offer.sku`, whether missing or arbitrary, has no bearing on the match. The exact
  URL match is the publisher's **explicit structured-data claim**, interpreted according to the
  Google variant guidance cited in Research, not independent proof of Miravia's behavior.
  Malformed, relative, multiple or non-string URLs are rejected. Only current directly nested
  Offer objects or lists are considered; references, graphs and ambiguous associations are not
  evidence. Every relevant current priced offer must have that exact URL and agree on price and
  currency under D-9/D-10; unrelated Product, offers with no explicit URL, conflicting or
  incompletely parsed data fail closed. Traverse all JSON-LD blocks under D-10's shared budget
  before accepting a price, even after finding a title or a price. Never substitute OG or
  Microdata prices after rejection. Other metadata can still be extracted and manual input stays
  available. `require_bound_offer` defaults to false and is enabled for Miravia only.

  Service must pass both cleaned original URL and validated final URL to the extractor, and
  retain enough URL context in cache to apply the identical check on replay. Never log the URLs.
  If their exact equality cannot be established, including an alternate-host or slug redirect,
  both price and currency are empty even where D-6 accepts the page for other metadata. The
  positive offline cassette uses artificial but standards-conformant markup; it verifies the
  conditional contract and Spanish-price handling, not that any live Miravia response satisfies
  it. No actual extraction success on Miravia is claimed without a real response. Capture and
  verify actual structured data and purchase variant behavior before asserting that capability;
  if that cannot be done, the manual path is the supported outcome for unproven responses.

- **D-11 — nullable price/currency end-to-end.** For a recognized Miravia URL, every
  unsuccessful preview path explicitly returns `price=None, currency=None`, including fallback
  constructors before or after fetch, cache validation, parser errors and SSRF errors. Use the
  already resolved rule/context; do not identify the store from a mutable page title. Preserve
  defaults for plain text and non-Miravia paths. A valid extracted price is accepted only with
  an explicit unambiguous currency; both fields are cleared together otherwise.
- **Persistence and manual editing:** Add an Alembic migration making `wl_items.currency`
  nullable without changing existing rows or its legacy default. Propagate `str | None` through
  database model, domain model, repository row mapping, service, create/update and response DTOs.
  Preserve omitted-vs-explicit-null via Pydantic field-set tracking and form presence: omitted
  currency on old non-Miravia clients retains the old RUB default; an explicit empty currency
  from Miravia preview is persisted as SQL NULL. No repository `or DEFAULT_CURRENCY` may turn
  a stored NULL back into RUB. The web preview must submit an explicit empty value instead of
  its hidden default, and the edit form must show a blank option for NULL. Bot capture must
  propagate the same missing-value state when saving. Display no currency when price is absent;
  never use a fallback currency for a price. Enforce at create/update boundaries that a supplied
  price has an explicit currency for this nullable path, returning validation feedback while
  allowing the item to be saved without either field. Existing non-Miravia default behavior,
  explicit RUB, existing DB records, and editing unrelated fields must remain unchanged.
  Add migration safety and web/bot/API create-read-update tests alongside the preview tests.

#### D-11 SQLite migration contract

`wl_items` is referenced by reservations, receipt history and notification tables with
`ON DELETE CASCADE`. Renaming the original table first would rewrite those references, and a
batch rebuild with foreign keys enabled could cascade-delete history. The revision must use the
following guarded procedure, not the legacy rename-first pattern:

1. Run through the existing startup migration lock with a dedicated Alembic connection. Configure
   the online Alembic environment to set `PRAGMA foreign_keys=OFF` on its raw SQLite connection
   before any transaction begins, and verify it is off. Do not change the application connection
   hook: normal application connections continue to use `foreign_keys=ON`. Use
   `context.configure(transactional_ddl=True)` and issue an explicit `BEGIN IMMEDIATE` within
   Alembic's transaction before `run_migrations`, so SQLite DDL, data copy and the version stamp
   commit or roll back together. No nested `BEGIN` is allowed. The migration lock serializes
   startup migrations; SQLite's write lock also excludes concurrent writers during the rebuild.
2. In the revision, assert foreign keys are off and the pre-migration `PRAGMA foreign_key_check`
   has no violations; abort before touching data otherwise. Construct `wl_items_new` with the
   exact current columns, types, defaults and constraints, changing only `currency` to nullable;
   its existing SQL default remains `'RUB'`. Copy every named column and original ID verbatim,
   validate row counts, then drop `wl_items` and rename `wl_items_new` to `wl_items`. Never rename
   the original parent table. Recreate every pre-existing explicit index from the current revision
   schema, including `idx_wl_items_wishlist`, `idx_wl_items_recipient` and `idx_wl_items_order`;
   retain all constraints and verify the actual index definitions and dependent FK targets.
3. Run `PRAGMA foreign_key_check` before committing and abort on any result. On any failure,
   raise and roll back the entire transaction, including Alembic's version stamp; no partially
   rebuilt schema or changed child rows may remain. Close the dedicated migration connection;
   do not rely on changing `foreign_keys` inside an active transaction. Test a new normal
   application connection still enforces cascade foreign keys. Offline SQL generation must
   remain supported: emit the deterministic DDL and transaction/pragma instructions, guard
   online-only inspection, and document that an operator must check FK violations before commit.
4. Mark the revision `ROLLBACK_POLICY = "one-way"`. Its `downgrade()` always logs the standard
   refusal event and raises `NotImplementedError` with pre-upgrade backup restoration guidance,
   whether or not NULLs have already been written. Never silently replace NULL with RUB; backup
   restoration can discard subsequent writes and requires the documented operational procedure.
   Update `doc/dev/migrations.md` and the revision/adoption metadata as appropriate; verify both
   clean installs and legacy adoption still reach the new head without a false stamp.

The red migration tests must construct a pre-upgrade database with populated `wl_items` and
linked reservations, receipts and notification rows, snapshot IDs and values, explicit index
SQL and foreign-key definitions, then upgrade using the supported runner. Assert exact row and
index preservation, nullable `currency` and legacy default, valid FK check, correct head and
normal cascade enforcement. Inject a failure after dropping the old table and assert schema,
all rows and version remain at the prior revision. Test downgrade refusal after writing NULL,
idempotent startup, offline SQL generation, and fresh and legacy-adopted databases. These
checks cover the online transaction environment change for the complete migration chain as well
as the new revision; a pre-existing FK violation must fail without modifying the database.

### Влияние на другие магазины и риски

| Риск | Митигация |
| ---- | --------- |
| Влияние на другие магазины | Общий хук отключён по умолчанию; правило узко матчит два хоста; guard-тесты п. 2, 27, 30; тесты Temu/AliExpress/Amazon.es без правок |
| Поддомены/другие хосты Miravia | `matches` + `matches_host` (в т.ч. `www.www.miravia.es`, `miravia.es.`); `KNOWN_STORES` не трогаем; литералы п. 2 |
| Потеря варианта | Путь дословно + denylist (ключ варианта не нужно знать); п. 4-5 |
| Мёртвая ссылка | Ничего не переписывается: только удаление шумовых сегментов, регистр хоста/схемы; фрагмент сохранён |
| Неверная цена | Строгий режим и проверка привязки D-12 (п. 14-18, 31-33) |
| Валюта «по умолчанию» | D-11 сохраняет пустые цену и валюту Miravia при fallback и после сохранения; прочие магазины оставляют свои defaults. |
| Редирект на постороннюю страницу | Сверка идентичности (п. 22); off-list цель скачивается и отбрасывается — как в 411/412, долг 457 |
| Кэш | Деградировавшие ответы не кэшируются; кэш-путь проходит сверку по `cached.urls[-1]` |

### Остаточные риски и решения (для Шага 7 — записи техдолга)

Каждый — **accepted**, запись техдолга Шага 7 обязательна:

1. **Структура ссылок и разметка Miravia проверены лишь частично** (один индексированный пример выше; фактические редиректы и разметка для HTTP-клиента не подтверждены): форма `-i<id>[-s<sku>].html`, число ведущих сегментов, роль `-s` как варианта, назначение сохранённых ключей `spm/scm/scm_id/scm-url/pvid/clicktrackinfo`, регистр хоста, обслуживание обоих хостов — допущения. Если форма неверна, правило деградирует безопасно (все ссылки «не товар», автозаполнения нет, ссылки целы). Долг: проверить на реальных ссылках/ответах, заменить синтетические cassettes; **рекомендована ручная проверка на живой Miravia до релиза** (по образцу WISHENKA-463 для Temu): открывается ли очищенная ссылка, выбирает ли `-s` вариант, обслуживается ли `www.miravia.es`, форма ссылок «Поделиться». Смежно с 445, 456.
2. **Потенциальные трекеры остаются в ссылке**: назначение `spm`, `scm`, `pvid` и остальных неподтверждённых ключей неизвестно. Долг: проверить их по надёжным источникам и реальным ссылкам перед возможным включением в denylist.
3. **Сигнатуры anti-bot Miravia не добавлены** (токены неизвестны): 200 OK со страницей защиты без известных токенов и без редиректа не распознаётся; долг по образцу 455/444/456/445.
4. **Не сворачиваются** `www`/без `www`, `http`/`https`, локаль-варианты, разные слаги одного товара (D-2): дубликаты желаний с разными строками ссылки; вне области требованиями.
5. **Долг 459** сохраняется для остальных магазинов; Miravia-путь исправляется по D-11 и не является исключением из DoD.
6. **Вариант в параметрах запроса**: неизвестные параметры входят в идентичность без нормализации, поэтому безвредное переупорядочение может вызвать ручной ввод. Долг: подтвердить реальные ключи и их роль до релиза.
7. **Консервативная цена D-9**: строковая машинная цена с точкой и тремя десятичными знаками отбрасывается; пользователь вводит цену вручную. Другие магазины сохраняют прежний разбор.
8. **Редирект на ссылку с «небезопасным» непошумовым параметром** (за пределами алфавита) даёт `redirected_off_product` (безопасная лишняя деградация), как и входная ссылка с таким параметром -> не товар (D-4). Принято; расширять алфавит по реальным данным.
9. **Четвёртая копия шаблона правила и межправильная зависимость от `_temu_slug_is_safe`** — долг 465 (общий хелпер) не усугубляется логикой, но подтверждается ещё одним правилом; имя `_temu_slug_is_safe` вводит в заблуждение, переименование — в 465.
10. **Хост с портом** следует прежнему общему пути, см. D-7 и guard п. 3.
12. **Привязка Offer к варианту**: разметка Miravia не подтверждена; D-12 использует прямое заявление `Offer.url` по документированному смыслу структурированных данных, а не предполагаемое совпадение SKU. Query/fragment, иные URL и OG-only не дают цену. Проверить реальные ответы и работу ссылки до заявления о поддержке живого магазина; синтетическая fixture этого не подтверждает.
11. **Существующие долги, применимые и к Miravia, не пересматриваются**: 444 (общие сигнатуры `waf`/`turnstile`), 445 (захват реальных ответов/заголовки), 448 (INFO-лог цены), 450 (ленивые импорты/Amazon-ветки), 451 (множественный `get_rule`; Miravia новых вызовов не добавляет), 452 (хард-кодированные allowlist/хосты), 453 (cassette tooling `clean_url`; наши URI канонические), 455, 456 (junk title/нет разметки), 457 (off-list редирект), 458 (строгая цена только у части магазинов), 459, 461 (тестовые пробелы), 462 (валидация ввода `\d`/`$` в AliExpress/Amazon.es — копировать их паттерны запрещено, взят закалённый паттерн Temu), 463/464 (проверка Temu вживую/форма локалей), 465.

## Q&A

- **Q: Подтвердилось ли допущение Шага 1, что отдельных правил Miravia нет?**
  A: Да. Miravia нет ни в `KNOWN_STORES`, ни в реестре; `get_rule` -> `None`, `derive_store_name` -> сырой домен (`miravia.es`); очистка общая (оставляет `spm`, `scm`, `pvid`); валюта по умолчанию RUB (Research, измерено).
- **Q: Достаточно ли `KNOWN_STORES`/`ConfiguredMarketplaceRule`?**
  A: Нет: оба матчат поддомены, `ConfiguredMarketplaceRule` не умеет ни точный хост, ни идентичность товара и пропадает при внешнем файле. Нужен always-on встроенный `MiraviaRule`.
- **Q: Нужны ли изменения общего кода (парсер, сервис, модели)?**
  A: Да: парсеру нужны хуки D-9/D-10/D-12, реестру — URL-предикат D-7; сервис, схемы, БД и формы обеспечивают сквозную nullable валюту Miravia по D-11. Поведение остальных магазинов сохраняется.
- **Q: Allowlist или denylist параметров?**
  A: Denylist (D-1): потеря неизвестного нужного параметра ломает вариант/ссылку молча, а оставшийся неизвестный трекер безвреден; сохраняемые значения строго проверяются по алфавиту (D-4).
- **Q: Какие данные ссылки несут товар и вариант?**
  A: НЕПРОВЕРЕННОЕ допущение: `-i<id>` в конечном сегменте пути — товар, `-s<sku>` — вариант; путь сохраняется дословно, неизвестные параметры сохраняются, поэтому вариант не теряется и при другой реальной форме. Неопознанная форма -> не товар, ссылка не трогается. Ручная проверка вживую до релиза рекомендована.
- **Q: Как поступать с локалью/регионом?**
  A: Оставлять как есть (ведущие сегменты пути и хост пользователя); не сводить варианты в одну строку (требования 413).
- **Q: Почему https и хост не заменяются на фиксированные?**
  A: Потому что нельзя проверить, что магазин обслуживает такую форму (урок Temu); сохраняемая ссылка совпадает с формой пользователя по схеме, хосту (регистр нормализуется) и пути; хост в области и есть цель `fetch`.
- **Q: Как извлекаются метаданные? Нужен ли слой разметки или рендеринг?**
  A: Общий каскад JSON-LD/OG/Microdata извлекает название и изображение; цена Miravia допускается только из JSON-LD Offer с явно указанным точным URL по D-12; совпадение SKU не используется. Рендеринга нет; непроверяемые цены остаются пустыми.
- **Q: Как обрабатываются редиректы?**
  A: Штатный `follow_redirects=True` с SSRF-проверкой каждого шага + сверка `product_identity` исходной и итоговой ссылки (`redirected_off_product`); off-list цель — как в 411/412 (долг 457).
- **Q: Добавляются ли сигнатуры anti-bot Miravia?**
  A: Нет (токены неизвестны); деградация по статусам 403/429/503, общим сигнатурам и редиректу на нетоварную страницу; долг на сбор реальных сигнатур.
- **Q: Что с испанскими форматами цен и неоднозначными записями?**
  A: Форматы с двумя десятичными и составные (`1.234,56 €`, `1 234,56 €`, `12,34 €`, `€ 9,99`) читаются верно уже сегодня; неоднозначная ВАЛЮТА и несколько цен -> пусто (строгий режим). Одиночная группа из трёх цифр при ненулевой целой части (`12,345 €`) для Miravia отклоняется вместе с валютой (D-9).
- **Q: Что с валютой на деградированных DTO?**
  A: Для Miravia оба поля пусты на всех fallback и остаются пустыми при сохранении; D-11 устраняет подстановку RUB для этого пути. Старое поведение других магазинов сохраняется.
- **Q: Есть ли открытые вопросы?**
  A: Реальная разметка и поведение ссылки Miravia не подтверждены. D-12 задаёт условный контракт по явному URL предложения и безопасный ручной ввод в остальных случаях; тестовая fixture не подтверждает успешную работу на живом сайте. Это ограничение нужно проверить и зафиксировать на Шаге 7.
- Ссылки: `ai-tasks/WISHENKA-413/10-requirements.md`, `ai-tasks/WISHENKA-412/20-architecture.md`, `ai-tasks/WISHENKA-411/20-architecture.md`, `ai-tasks/WISHENKA-410/20-architecture.md`, `doc/dev/items.md`, `wishenka/items/{marketplaces,parser,service,fetcher,cassettes,rules_config}.py`. Индексированный пример Miravia и его ограничения приведены в Research.
