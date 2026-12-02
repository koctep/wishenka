# WISHENKA-412: Поддержка парсинга Temu при автозаполнении карточки желания

## Research

Применяются `lsr-python` (типизация, `pytest.mark.timeout`, логирование) и паттерн соседних задач WISHENKA-410 (Amazon.es, `1c83047`) и WISHENKA-411 (AliExpress, `8aaa04b`, `ai-tasks/WISHENKA-411/20-architecture.md`). Вся инфраструктура 411 уже в коде и покрывает Temu без изменений общего кода. Утверждения о коде проверены чтением файлов и прогонами `.venv/bin/python` на синтетических входах (без сети).

### Проверка допущений Шага 1 по текущему коду

| Допущение / факт | Результат | Источник |
| ---------------- | --------- | -------- |
| Temu нет среди известных магазинов, правил очистки нет | **Подтверждено.** `grep -i temu` по `wishenka/`, `doc/`, `in-docs/`, `specs/`, `tests/` пуст (кроме двух несвязанных упоминаний `Emulation` в тестах). `KNOWN_STORES` не содержит Temu. `get_rule` для всех хостов Temu даёт `None`; `derive_store_name(url)` возвращает сырой домен. | `parser.py:145-170`, `marketplaces.py:428-459` |
| Ссылки не приводятся к чистому виду | **Подтверждено.** Общая `clean_url` убирает только известный трекинг (`utm_*`, `gclid`, `fbclid`...). Прогон: `https://www.temu.com/es/some-slug-g-601099512345678.html?_x_sessn_id=1&spm=a&gclid=g&fbclid=f&top_gallery_url=x` -> удалены только `gclid`, `fbclid`; `_x_sessn_id`, `spm`, `top_gallery_url`, локаль и slug остаются; `temu.com` и `www.temu.com` остаются разными ссылками. | прогон `MarketplaceRegistry.clean_url`, `marketplaces.py:34-77` |
| Автозаполнение «в общем виде», валюта по умолчанию | Общий каскад работает для любого домена. Синтетическая страница с `og:title` и `product:price:amount=12.34` на `https://www.temu.com/-g-601099512345678.html` даёт `price=12.34`, `currency="RUB"` (подставлен `DEFAULT_CURRENCY`), `store_name="temu.com"`. Нарушает DoD п. 2 (число без валюты, «чужая» валюта по умолчанию). | прогон `HtmlMetadataExtractor.extract`, `parser.py:638` |
| Инфраструктура 411 пригодна для Temu без правок общего кода | **Подтверждено.** Хуки `BaseMarketplaceRule`: `store_name_overrides_page`, `strict_pricing`, `requires_product_url`, `matches_host`, `product_identity` (`marketplaces.py:103-116`); проверка «сырого» хоста `_host_accepted` в единственном цикле `get_rule` (`:388-391`, `:442-447`); `_BUILTIN_RULES` (`:353`); парсер читает `strict_pricing` через `_lookup_rule` (`parser.py:479-488`, `:638`), строгий режим цены/валюты (`:523-544`, `:699-720`, `:848-853`); сервис: `not_a_product_link` до сети (`service.py:177-200`), `redirected_off_product` после ответа на свежем пути и на кеш-пути (`:463-483`, сверка по `response_url`); `currency: str | None` уже в моделях. Все хуки читаются обобщённо через атрибуты правила, упоминаний AliExpress в `service.py` и `parser.py` нет (кроме строк `CHALLENGE_SIGNATURES`). | указанные места |
| Сопоставление хоста | `get_rule` срезает один `www.` (`extract_domain`, `parser.py:386`) и ещё один в `get_rule` (`marketplaces.py:439`), поэтому `www.www.temu.com` без проверки «сырого» хоста совпал бы с `temu.com`. Проверка `matches_host` по сырому хосту (`:433`) это закрывает. | `marketplaces.py:432-447` |
| Редиректы | `follow_redirects=True`, каждый запрос и редирект проходит SSRF-валидацию (`fetcher.py`); итоговый URL сверяется хуком `product_identity` (411). Остаточное: целевая страница вне перечня скачивается и отбрасывается (**как в WISHENKA-411**, долг 457). | `service.py:463`, `fetcher.py` |
| Anti-bot | `CHALLENGE_SIGNATURES` (`service.py:40-69`) + статусы 403/429/503. Сигнатур Temu нет. | `service.py` |
| Cassette `--verify` | Обходит все `*.yaml` каталога; `product` не должен деградировать и обязан иметь `title`, `antibot` обязан деградировать; тест `tests/test_marketplace_cassettes.py:72` (`test_cli_verify_never_uses_dns`) запускает `--verify` по реальному каталогу, поэтому каждая новая cassette влияет на уже существующий тест. На неизменённом коде: `temu_product` (200 + OG/JSON-LD) не деградирует и имеет `title` (общий каскад), `temu_antibot` (403) деградирует (`service.py:369-370`): `--verify` остаётся зелёным на Шаге 3. | `cassettes.py`, `test_marketplace_cassettes.py:72` |

### Литеральные «до» значения вне области (измерены на неизменённом коде)

Вход: `https://<host>/-g-601099512345678.html?sku_id=12345&utm_source=x&refer_page_name=home`. Для ВСЕХ хостов ниже `MarketplaceRegistry.get_rule(url) is None`, `MarketplaceRegistry.derive_store_name(url) is None`, `clean_url(url)` равен общей очистке: из ссылки удалён ровно `utm_source`, остальное без изменений (хост, путь, `sku_id`, `refer_page_name` сохраняются). Также `get_rule("temu.com")` и `get_rule("www.www.temu.com")` (голые домены) -> `None`. `derive_store_name(url)` из `wishenka.items.parser`:

- **Литерал `"temu.com"`**: `temu.com`, `www.temu.com` (до задачи имя магазина = сырой домен, это поведение В ОБЛАСТИ и должно стать `"Temu"`).
- **Сырой домен без изменений (вне области; `KNOWN_STORES` не трогаем, поэтому «Temu» эти хосты не получают, в отличие от AliExpress)**: `m.temu.com` -> `"m.temu.com"`, `www.m.temu.com` -> `"m.temu.com"` (один `www.` срезан `extract_domain`), `www.www.temu.com` -> `"www.temu.com"`, `es.temu.com` -> `"es.temu.com"`, `eu.temu.com`, `partner.temu.com`, `seller.temu.com`, `share.temu.com` (каждый = собственный хост), `temu.com.evil.example`, `notemu.com`, `temu.es`, `temu.co.uk`, `temu.to` (каждый = собственный хост).
- Страница с ценой без валюты на `https://m.temu.com/-g-601099512345678.html`: `price == 12.34`, `currency == "RUB"`, `store_name == "m.temu.com"` (guard, должно остаться).

Автор Шага 3 перемеряет эти значения на неизменённом коде и записывает литералами.

### Какие данные ссылки несут товар и вариант (вопрос Шага 1)

Реальные страницы Temu защищены от автоматических запросов; обход вне области, живой запрос не делался. Вывод основан на открытых описаниях сторонних скраперов (Apify-акторы `hypebridge/temu-scraper`, `yugenox/temu-scraper`, `junipr/temu-scraper`, Bright Data SKU tracker, NetNut Temu Product Page, Octoparse sample) и является **допущением, закрепляемым тестами как контракт**, а не проверенным на проде фактом.

- **Товар**: числовой идентификатор. Формы: (1) путь `/<slug>-g-<id>.html`, slug может быть пустым (`/-g-<id>.html`, как в productUrl скраперов) или произвольным (`/product-g-<id>.html`); пользовательский slug СОХРАНЯЕТСЯ (см. «Каноническая форма»); (2) `/goods.html?goods_id=<id>`. Идентификатор 8-20 цифр (примеры в источниках: 15-18 цифр). Идентификатор — единственная часть, определяющая товар.
- **Вариант**: в открытых источниках выбор варианта в публичных ссылках не подтверждён (`skuId` встречается только в API продавца). Допущение: параметр `sku_id` (числовой), алиас `skuId` регистронезависимо; в канонической форме всегда `sku_id`. Остальные параметры выбора (`spec_gallery_id`, `top_gallery_url`, `_oak_*` и т. п.) НЕ поддерживаются: ссылка теряет их, если они несли выбор (принятое ограничение, долг по образцу 460).
- **Регион/язык**: допущение: необязательный первый сегмент пути вида локали (`/es/`, `/uk-en/`, `/de/`; регэксп `[a-z]{2}(?:-[a-z]{2,3})?`) перед товарным путём. Формат локальных префиксов в открытых источниках не документирован (разница по регионам описана параметром скрапера, а не URL), поэтому префикс опционален и ТОЛЬКО срезается (форма локали в слаговом пути остаётся допущением); подтвердить на реальных ссылках (долг). Региональные хосты вне области.
- **Шум (удаляется)**: `_x_sessn_id`, `refer_page_name`, `refer_page_id`, `refer_page_sn`, `_x_ads_*`, `top_gallery_url`, `spec_gallery_id`, `_oak_*`, `share_*`, `_x_share_*`, `gclid`, `utm_*` и любые другие, кроме `sku_id`. Подход **allowlist** (как `th`/`psc` у Amazon.es и `sku_id` у AliExpress): перечень шума у Temu открыт и растёт.
- **Нетоварные ссылки** на разрешённых хостах (главная, `/search_result.html?search_key=...`, `/-o3-<id>.html` категория, `/channel/...`, `/goods.html` без валидного `goods_id`, `/<seller>-m-<id>.html` магазин продавца): не совпадают с регэкспом товарного пути.
- **Ссылки «Поделиться»**: длинные товарные ссылки с трекингом (`_x_share_*`, `share_img` и т. п.) на двух хостах очищаются allowlist-ом без отдельной логики; короткие домены «Поделиться» (`share.temu.com` — измерено выше как сырой домен; реальные короткие домены неизвестны) вне области: правило не матчит, поведение прежнее.

### Каноническая форма и региональный коллапс

Решение (blocker-fix TD-1, вариант (i): «оставить рабочий путь пользователя, снять только трекинг»). Каноническая ссылка и сохраняется как ссылка желания, и запрашивается, поэтому она не должна быть непроверенной перезаписью. Две формы, каждая остаётся собой:

1. **Слаговая** `/[<locale>/]<slug>-g-<id>.html` -> `https://www.temu.com/<slug>-g-<id>.html[?sku_id=<n>]`: схема `https`, хост `www.temu.com`, **slug пользователя сохраняется** (может быть пустым: `/-g-<id>.html` остаётся самим собой), ведущий сегмент локали отбрасывается, а также фрагмент, порт, `;params`, хвостовой `/` и все параметры, кроме числового `sku_id` (алиас `skuId`, первое валидное, 1-20 ASCII-цифр).
2. **Query-форма** `[/<locale>]/goods.html?goods_id=<id>` (ключ регистронезависим, id 8-20 ASCII-цифр) -> `https://www.temu.com/goods.html?goods_id=<id>[&sku_id=<n>]`: форма **сохраняется** (в `-g-` не сворачивается: slug отсутствует, так что нечего сохранять), локаль отбрасывается, порядок параметров фиксирован (`goods_id`, затем `sku_id`).

**Безопасный slug.** Сохранённый slug попадает в сохраняемую и запрашиваемую ссылку, поэтому он проверяется консервативно: `[A-Za-z0-9_.~%-]{0,200}`, без `..`; каждый `%XX` должен быть корректным, а декодированные байты — валидным UTF-8, где экранированный ASCII-байт может быть только неприкосновенным (`A-Za-z0-9-_.~`): отвергаются `%00-%1F`, `%7F`, `%20`, `%2F`, `%5C`, `%25` (двойное кодирование), `%3F`, `%23` и прочие спецсимволы; сырые не-ASCII символы запрещены. Небезопасный или слишком длинный slug => ссылка **не товарная**: `product_identity` -> `None`, `clean_url` -> общая очистка (ссылка остаётся как дал пользователь, минус общие трекеры); небезопасная или непроверенная форма в сохраняемый/запрашиваемый URL не попадает никогда.

**Коллапс.** Локаль-варианты одного slug (`/es/foo-g-1.html`, `/foo-g-1.html`), оба хоста, схема/регистр хоста, шум и хвостовой `/` дают ОДНУ строку. Ссылки с РАЗНЫМИ slug для одного `id` остаются разными: slug — косметический текст страницы, а не регион/язык. Это **принятое сужение** требования «одна каноническая форма» для вариантов slug (записано в 60-tech-debt.md TD-1 как известное ограничение); идентичность товара при этом id-based, поэтому проверка редиректов и дедупликация по `product_identity` не страдают.

**Отклонённые альтернативы (стоимость/компромисс).** (ii) оставить пустой slug и считать его верным: отвергнуто, форма опирается лишь на сторонние скраперы, а ссылка сохраняется и запрашивается, при неверной догадке мёртвой становится ссылка КАЖДОГО желания Temu (регрессия к «не трогать ссылку»); (iii) хранить пользовательскую ссылку, а запрашивать каноническую: потребовало бы правок `service.py`/общего кода (вне области, нарушает «общий код не меняется»); (iv) совсем отказаться от нормализации и оставить общую очистку: не выполняет критерий 1 (шум трекинга `_x_sessn_id`, `refer_page_*` в сохранённой ссылке). Выбранный вариант (i) стоит одного «лишнего» различия по slug и ограничивается теми же допущениями, что и остальной разбор, но не вносит нового непроверенного вида ссылки.

Идемпотентность: `clean(clean(u)) == clean(u)` и `product_identity(clean(u)) == product_identity(u)` для всех товарных ссылок (тест). Slug-путь повторно разбирается тем же регэкспом (slug не содержит `/`, поэтому локаль в канонической ссылке не появляется).

### Подход к метаданным, рендеринг, redirect

- **Браузерный рендеринг не нужен** (Шаг 1: вне области); `httpx` + SSRF-транспорт не меняются.
- **Слой разметки для Temu НЕ добавляется** (как в 411): реальной разметки не видно, стабильные селекторы мне не известны; выдуманные дали бы ложный «контракт». Только общий каскад JSON-LD -> OpenGraph -> Microdata -> title. Если поле не найдено, оно пусто для ручного ввода. Риск «junk title / нет разметки» — долг 456; оценка встроенного JSON страницы — отдельная задача после появления реальных ответов.
- **Редиректы**: механизм сервиса 411 (`product_identity(response_url) != source_id` -> `redirected_off_product`) работает для Temu как есть; редирект `www.temu.com/foo-g-ID.html` -> `www.temu.com/es/other-slug-g-ID.html` или `/goods.html?goods_id=ID` принимается (тот же `id`, разрешённый хост; сверяется только числовой `id`, slug не важен); `m.temu.com`, главная, страница входа/капчи, другой товар отклоняются. Off-list цель скачивается и отбрасывается: **как в WISHENKA-411**, долг 457.
- **Фикстуры синтетические.** Реальные ответы Temu, вероятно, защищены; обход не предпринимается, живой запрос на Шагах 3-4 не делается. Cassettes пишутся вручную по типовым структурам (OpenGraph + JSON-LD `Product`) с заголовком-комментарием `# Synthetic fixture (WISHENKA-412): hand-written, not recorded from the live site`.
- **Anti-bot (решение): новые сигнатуры в `CHALLENGE_SIGNATURES` НЕ добавляются.** Токены защиты Temu мне неизвестны и поиск их не дал; выдумывание нарушило бы правило «не добавлять непроверенное без необходимости». Деградация обеспечивается существующими механизмами: статусы 403/429/503 (`service.py:369-370`), общие сигнатуры (`access denied`, `turnstile`, `waf`...), редирект на нетоварную страницу защиты/входа (`redirected_off_product`). Следствие (accepted): 200 OK с защитной страницей Temu без известных токенов, но с og/JSON-LD метаданными самой защитной страницы, попадёт в извлечение; для ссылки на тот же `id` без редиректа такой случай недоступен для проверки без реальных ответов. Долг Шага 7: собрать реальные сигнатуры Temu (смежно с 455, 444).

## Implementation Plan

Малые вертикальные срезы (разработка Шага 4):

1. **`TemuRule`** (`marketplaces.py`): always-on класс в `_BUILTIN_RULES`, использует только существующие хуки (`store_name_overrides_page`, `strict_pricing`, `requires_product_url`, `matches`, `matches_host`, `product_identity`, `clean_url`), экспорт в `__all__`. Остальной код `marketplaces.py`, `parser.py`, `service.py`, `models.py`, `schemas.py`, `fetcher.py`, `cassettes.py` НЕ меняется (обоснование: см. Research, таблица 4-й строки). Общего изменения не требуется, поэтому поведение других магазинов не затрагивается по построению.
2. **Cassettes и тесты** (`tests/test_temu_support.py`, `tests/cassettes/marketplaces/temu_{product,antibot}.yaml`) — **пишутся ПЕРВЫМИ на Шаге 3** (порядок: Шаг 3 красные тесты и cassettes -> Шаг 4 срез 1); позиция в списке не означает «тесты после реализации».
3. **Документация** (`doc/dev/items.md`, Шаг 8): список магазинов, правило Temu, хуки, известные ограничения, число cassettes (14 -> 16).

**Mandatory — Failing Repro (Шаг 3).** Красные автоматические тесты ДО production-кода, без сети. Все значения «до задачи» (guard-утверждения 2, 17, 24, 25) автор Шага 3 измеряет на НЕИЗМЕНЁННОМ коде и записывает литералами (проектные измерения — в Research выше), а не выводит из желаемого поведения.

- **Файл**: `tests/test_temu_support.py`, по образцу `tests/test_aliexpress_support.py` и `tests/test_amazon_es_support.py`: `pytestmark = pytest.mark.timeout(15)`; автофикстура `_offline_dns` (как в `test_aliexpress_support.py:56-77`): подмена `wishenka.items.fetcher.resolve_and_validate_host` на **пер-хостовую** (`_PUBLIC_HOSTS = {temu.com, www.temu.com, m.temu.com, plain.example, ozon.ru, www.ozon.ru}` -> `["8.8.8.8"]`; литеральные IP идут в реальный `resolve_and_validate_host`, поэтому `127.0.0.1` НЕ выглядит разрешённым; любой иной хост -> `SSRFError` и фиксируется как неожиданный), `clear_dns_cache()`; хелперы `_service_for(html, url)`, `cassette_replay_routes`, `offline_replay_route`, `PreviewTransportConfig`. Тесты правила/очистки/парсера работают на уровне реестра/экстрактора; сервис включается только для проводки (пункты 3, 16-22).
- **Константы**: `PID = "601099512345678"`, `OTHER_PID = "601099512345679"`, `SKU = "17592186044416"`, `SLUG = "some-product-name"`, `CANON = f"https://www.temu.com/-g-{PID}.html"` (пустой slug, остаётся собой), `CANON_SKU = f"{CANON}?sku_id={SKU}"`, `CANON_SLUG = f"https://www.temu.com/{SLUG}-g-{PID}.html"`, `CANON_SLUG_SKU = f"{CANON_SLUG}?sku_id={SKU}"`, `CANON_GOODS = f"https://www.temu.com/goods.html?goods_id={PID}"`, `CANON_GOODS_SKU = f"{CANON_GOODS}&sku_id={SKU}"`, `IN_SCOPE_HOSTS = ("temu.com", "www.temu.com")`.
- **Нумерованные утверждения** (желаемое поведение; красные на текущем коде, если не помечено «guard»):

  **Хосты и область**
  1. Для каждого из двух хостов `get_rule(f"https://{host}/-g-{PID}.html")` не `None`, `MarketplaceRegistry.derive_store_name(url) == "Temu"` и `parser.derive_store_name(url) == "Temu"` (до задачи: `"temu.com"`); голый `get_rule("temu.com")` тоже находит правило. Множество разрешённых хостов в тесте равно ровно этим двум.
  2. **Guard области** (зелёный до и после; литералы из Research, перемеряются на неизменённом коде): для каждого хоста из списка «сырой домен» (`m.temu.com`, `www.m.temu.com`, `www.www.temu.com`, `es.temu.com`, `eu.temu.com`, `partner.temu.com`, `seller.temu.com`, `share.temu.com`, `temu.com.evil.example`, `notemu.com`, `temu.es`, `temu.co.uk`, `temu.to`) на `https://<host>/-g-{PID}.html?sku_id=12345&utm_source=x&refer_page_name=home`: `get_rule(url) is None`, `MarketplaceRegistry.derive_store_name(url) is None`, `clean_url(url)` равен входу без `utm_source` (литерал), `parser.derive_store_name(url)` равен литералу из Research (`www.m.temu.com` -> `"m.temu.com"`, `www.www.temu.com` -> `"www.temu.com"`, остальные = собственный хост). Для `www.www.temu.com` также голым доменом `get_rule(...) is None`. НЕ утверждать «Temu» для этих хостов. Для `m.temu.com` и страницы с ценой без валюты: `extract(...).currency == "RUB"`, `store_name == "m.temu.com"`; `fetch_preview("https://m.temu.com/-g-{PID}.html")` на нормальной странице -> `is_fallback is False` (проверка идентичности не вызывается).

  **Каноническая форма и очистка**
  3. Таблица `clean_url` для обоих хостов и входных форм: `/-g-{PID}.html` и `/-g-{PID}.html/` -> `CANON`; `/some-product-name-g-{PID}.html` -> `CANON_SLUG`; `/goods.html?goods_id={PID}` -> `CANON_GOODS`; с локалями `/es/`, `/uk-en/`, `/de/` перед товарным путём, с добавками `_x_sessn_id=abc`, `refer_page_name=home`, `refer_page_id=1`, `top_gallery_url=x`, `spec_gallery_id=2`, `_oak_mp_inf=z`, `share_img=1`, `_x_share_id=1`, `gclid=g`, `utm_source=z`, `spm=s`, а также фрагмента `#reviews`; результат идемпотентен.
  4. Вариант: `?sku_id={SKU}&refer_page_name=x` в слаговой форме -> `CANON_SLUG_SKU`; `?skuId={SKU}` и `?SKU_ID={SKU}` -> то же (алиас, регистр); для пустого slug -> `CANON_SKU`; для `goods.html?goods_id={PID}&sku_id={SKU}` (и с `skuId`) -> `CANON_GOODS_SKU`; нечисловое или пустое значение (`sku_id=abc`, `sku_id=`) -> без `sku_id`; несколько `sku_id` -> первое числовое; в слаговой форме параметр `goods_id` другого значения игнорируется (путь выигрывает).
  5. Коллапс: ссылки на один товар с двух хостов, всех локалей из п. 3 и с разными шумовыми параметрами дают РОВНО ОДНУ строку на форму (`CANON`, `CANON_SLUG`, `CANON_GOODS`; и аналогично `*_SKU` для варианта). Разные slug одного `id` остаются разными (п. 27).
  6. Идемпотентность: `clean(clean(u)) == clean(u)` для всех строк п. 3-5; `clean(c) == c` для `CANON`, `CANON_SKU`, `CANON_SLUG`, `CANON_SLUG_SKU`, `CANON_GOODS`, `CANON_GOODS_SKU`.
  7. Нормализация схемы/хоста: `http://temu.com/-g-{PID}.html`, `HTTPS://WWW.TEMU.COM/-g-{PID}.html`, `https://temu.com/-g-{PID}.html?x=1#f` -> `CANON`; то же со slug -> `CANON_SLUG`; идентификатор не искажается (цифры как есть, без преобразования в число; в `-g-` и `goods_id`); `-g-` внутри slug (`/a-g-b-g-{PID}.html`) сохраняется как slug `a-g-b`.
  8. Нетоварные ссылки на разрешённых хостах (`/`, `/es/`, `/search_result.html?search_key=x`, `/-o3-{PID}.html`, `/channel/best-sellers.html`, `/goods.html`, `/goods.html?goods_id=abc`, `/goods.html?goods_id=123` (короче 8 цифр), `/some-g-{PID}.txt`, `/seller-m-{PID}.html`): `clean_url` не превращает в каноническую форму (результат равен общей очистке: литерал, измерить на неизменённом коде), `product_identity(url) is None`, `HtmlMetadataExtractor` не вызывается (см. п. 18).
  9. Ссылка с credentials / кривым портом (`https://user:pw@www.temu.com/-g-{PID}.html`, `https://www.temu.com:bad/-g-{PID}.html`) не падает: `clean_url` возвращает результат общей очистки, исключение не выбрасывается; в логах очистки (`caplog`, событие `marketplace_url_cleaned`) только имена удалённых ключей, без значений и без идентификатора.

  **Цена и валюта (`HtmlMetadataExtractor.extract`, `base_url=CANON`)**
  10. JSON-LD `Product` с `offers: {"price": "12.34", "priceCurrency": "USD"}` -> `12.34`/`USD`; то же через OpenGraph `product:price:amount`/`:currency`; `"1 234,56 руб."` -> `1234.56`/`RUB`; `"12,34 €"` -> `12.34`/`EUR`; `"US $12.34"` -> `12.34`/`USD`; `"€ 9,99"` -> `9.99`/`EUR`.
  11. Неоднозначная валюта -> ОБА поля пусты (реиспользуется `strict_pricing`, без новой логики): цена без валюты, `"$12.34"`, `"12,34 $"`, `"¥ 100"`, `priceCurrency="???"` -> `price is None` и `currency is None`. Guard: тот же ввод на `https://www.ozon.ru/...` по-прежнему даёт цену и значения как до задачи (литералы).
  12. Уровень сервиса: цена без валюты -> `preview.price is None` и `preview.currency is None`.
  13. Несколько цен -> цена пуста и валюта пуста: `AggregateOffer` с `lowPrice != highPrice`; `offers` — список двух разных цен. Не неоднозначность: список с одинаковыми ценами; `AggregateOffer` с `lowPrice == highPrice`; `priceSpecification` с `priceType` `.../ListPrice` или `.../StrikethroughPrice` рядом с текущей ценой (берётся текущая). Дополнительно: неоднозначность в JSON-LD блокирует цену и из OpenGraph (`AggregateOffer` + `product:price:amount=9.99` -> `price is None`).
  14. Валюта без цены: страница без цены с `priceCurrency="USD"` -> `price is None`, `currency is None`; название/изображение заполняются.

  **Название магазина**
  15. `extract` для страницы с `og:site_name="Temu"`/`"Temu.com"`/другой строкой или `brand` на обоих хостах -> `store_name == "Temu"` (правило побеждает). Guard: на `https://www.ozon.ru/...` `og:site_name` побеждает; на `m.temu.com` с `og:site_name="Temu Mobile"` побеждает `og:site_name` (как до задачи).

  **Сервис: проводка, нетоварные ссылки, редиректы, anti-bot**
  16. `fetch_preview` на ссылке с трекингом (`https://www.temu.com/es/some-product-name-g-{PID}.html?sku_id={SKU}&_x_sessn_id=1`) возвращает `preview.url == CANON_SLUG_SKU` (slug `some-product-name` сохранён) и `store_name == "Temu"`; запрос идёт на каноническую ссылку (`offline_replay_route` содержит только её).
  17. Ссылка, полученная «Поделиться»-образно (длинная товарная с `_x_share_id`, `share_img`, `refer_page_*`) на оба хоста -> `CANON_SLUG`; короткая ссылка (`https://share.temu.com/abc123`, не-in-scope) -> `get_rule is None`, `clean_url` = общая очистка (литерал), `fetch_preview` ведёт себя как до задачи (маршрут для неё в `responses` присутствует как обычная страница; результат — прежний общий путь, `store_name == "share.temu.com"`).
  18. Нетоварная ссылка на разрешённом хосте (`https://www.temu.com/search_result.html?search_key=x`, `https://temu.com/`) -> сеть не вызывается (пустой маршрут: обращение дало бы `unknown_route`/`CassetteMissError`, исключения нет), `is_fallback is True`, `fallback_reason == "not_a_product_link"`, `store_name == "Temu"`, `preview.url` — очищенная ссылка, `title` равен остаточному тексту, `price is None`, `image_url is None`.
  19. Редиректы. Механизм: `offline_replay_route(responses)` с `responses: Mapping[str, tuple[int, Mapping[str, str], bytes]]` (`wishenka/items/fetcher.py:203-210`): `CANON_SLUG: (302, {"location": "<цель>"}, b"")` и `<цель>: (200, HTML_HEADERS, html)`; следование — штатный `follow_redirects=True`. DNS-подмена п. 20 для каждого публичного хоста пути. **Положительный контроль** (красный до реализации из-за отсутствия правила/канонизации): вход `https://temu.com/es/some-product-name-g-{PID}.html?_x_sessn_id=1` (запрос идёт на `CANON_SLUG`) -> 302 на `https://www.temu.com/es/some-product-name-g-{PID}.html?refer_page_name=x` (тот же товар) -> `is_fallback is False`, данные извлечены; а также 302 на `https://temu.com/goods.html?goods_id={PID}`. **Отрицательные случаи** (целевая страница содержит нормальную OG-разметку с ценой): (a) `https://www.temu.com/` (главная); (b) `https://www.temu.com/login.html` (страница входа/защиты); (c) `https://m.temu.com/-g-{PID}.html` (хост вне перечня, тот же `PID`); (d) `https://www.temu.com/-g-{OTHER_PID}.html` (другой товар); (e) `https://www.temu.com/goods.html` (без `goods_id`) -> `is_fallback is True`, `fallback_reason == "redirected_off_product"`, `url == CANON`, `store_name == "Temu"`, данные целевой страницы в карточку не попали, исключения нет. Кеш-путь: тест с `PreviewCache`, в котором закэшированные метаданные с `urls[-1]` на `m.temu.com` проходят ту же сверку (по образцу тестов 411).
  20. SSRF на редиректе не ослаблен (guard, зелёный до и после): `CANON` -> 302 с `location: http://127.0.0.1/` завершается `fallback_reason == "ssrf_blocked"`; маршрут для `http://127.0.0.1/` в `responses` НЕ добавляется; DNS-подмена пер-хостовая (см. выше): литерал-IP не превращается в «разрешённый». Автор Шага 3 проверяет, что результат не зависит от подмены.
  21. Anti-bot: (a) cassette `temu_antibot` (статус **403**) -> `is_fallback=True`, `fallback_reason="anti_bot_challenge"`, `store_name="Temu"`, `url == https://www.temu.com/slug-g-{PID}.html` (вход со slug `slug`), заголовка защитной страницы в карточке нет; (b) inline 200 OK с общей сигнатурой (`access denied`/`turnstile`, проверка членства в `CHALLENGE_SIGNATURES`) -> то же; (c) 503 -> `is_fallback=True`; (d) тело product-cassette не содержит ни одной сигнатуры (`[sig for sig in CHALLENGE_SIGNATURES if sig in body.lower()] == []`); (e) `CHALLENGE_SIGNATURES` НЕ содержит новых записей по сравнению с текущим списком (guard: фиксация решения «сигнатуры Temu не добавляются», сравнение с литеральным списком до задачи).
  22. Неполный/пустой ответ: страница с `og:title` без цены -> `is_fallback is False`, `title` есть, `price is None`, `currency is None`; пустое тело `<html></html>` -> без исключения, поля пусты, `store_name == "Temu"`.

  **Cassette и совместимость**
  23. Cassette `temu_product` через `cassette_replay_routes`: `is_fallback=False`, `title`, `price` (число), `currency` (из JSON-LD, например `USD`), `image_url`, `store_name == "Temu"`, `url == https://www.temu.com/x-g-{PID}.html?sku_id={SKU}` для грязного входа (`https://temu.com/es/x-g-{PID}.html?sku_id={SKU}&_x_sessn_id=1`).
  24. Совместимость (guard): `tests/test_amazon_es_support.py`, `tests/test_aliexpress_support.py` и тесты прочих магазинов проходят БЕЗ правок; таблица `clean_url`/`derive_store_name`/`get_rule` для Ozon, Wildberries, Яндекс Маркет, Авито, Мегамаркет, Amazon.es, Amazon.com, AliExpress (`https://www.aliexpress.com/item/1005005123456789.html?spm=x`) и неизвестного домена совпадает с литералами «до»; `_BUILTIN_RULES` содержит `AmazonEsRule`, `AliExpressRule` в прежнем порядке, `TemuRule` добавлен последним; внешний файл правил (`MarketplaceRegistry.configure`) не убирает правило Temu (always-on, образец теста 411).
  25. Дефолты типов (guard): `ExtractedMetadata()` и `ItemPreviewDTO()` по умолчанию `currency == DEFAULT_CURRENCY`.
  26. Валюта на деградированном DTO (принятое отклонение, как в 411, остаточный риск 4 там и риск 5 здесь): для anti-bot (cassette 403), `not_a_product_link`, `redirected_off_product`: `preview.price is None` и `preview.currency == DEFAULT_CURRENCY` (литерал `"RUB"`, не `None`). Контраст: разобранная страница без однозначной валюты -> `preview.currency is None` (п. 12).

  **Сохранённый slug и безопасность (blocker-fix TD-1; тесты секции 29)**
  27. Slug сохраняется, локаль срезается (оба хоста, все локали); локаль/без локали одного slug -> одна строка; разные slug одного `id` -> разные строки с одинаковым `product_identity`; пустой slug валиден и равен себе; `goods.html?goods_id` (с локалью, регистром ключа, с `sku_id`, порядок `goods_id` -> `sku_id`) остаётся query-формой и не сворачивается в `-g-`.
  28. Небезопасный slug (сырой не-ASCII, `%0A`, `%0D`, `%2F`, `%5C`, `%00`, `%1F`, `%7F`, `%20`, `%25`/`%252F`, `%3F`, `%23`, некорректный/обрезанный `%`, невалидный UTF-8, пробел, `;`, скобки, `..`, длина > 200) -> `product_identity is None`, `clean_url` равен общей очистке (хост не переписан на `www.temu.com`, без `sku_id`/`goods_id`), сервис деградирует `not_a_product_link` без сети; граница (200 символов, `%C3%A9`, кириллица в `%XX`) принимается и сохраняется. Регрессия: ни один хранимый/запрашиваемый URL не содержит пустую перезапись `/-g-<id>` для входа со slug, а запрос сервиса идёт ровно на сохранённую форму (единственный маршрут — ожидаемый URL), кеш-ключ — та же форма. Состязательные входы по 100k символов: линейное время.

- **Как форсировать падение без внешних зависимостей**: inline-HTML и cassettes, DNS подменён. Пока правила нет, красные: п. 1, 3-16, 18, 19, 22, 23, 26 (ассерты `get_rule is None`, нет канонизации, `currency == "RUB"`, `store_name == "temu.com"`) и п. 21(a)-(c) в части `store_name == "Temu"` (статусные ветки и общие сигнатуры уже работают). Зелёные до и после: п. 2, 17 (часть про короткие ссылки), 20, 21(d,e), 24, 25.
- **Cassette-план (согласован с `--verify`, `tests/test_marketplace_cassettes.py:72`)**: два файла в `tests/cassettes/marketplaces/`: `temu_product.yaml` (`marketplace: temu`, `scenario: product`, `interactions[0].request.uri = https://www.temu.com/x-g-<PID>.html?sku_id=<SKU>` (то, что `clean_url` строит из грязного входа `https://temu.com/es/x-g-<PID>.html?sku_id=<SKU>&_x_sessn_id=1`), ответ 200 с `og:title`, `og:image`, JSON-LD `Product` с одним оффером `price` + `priceCurrency`; не содержит ни одной сигнатуры `CHALLENGE_SIGNATURES`, в частности слов `waf`, `access denied`; не деградирует на неизменённом коде и имеет `title`) и `temu_antibot.yaml` (`scenario: antibot`, `uri = https://www.temu.com/slug-g-<PID>.html` (из входа `https://temu.com/es/slug-g-<PID>.html?_x_sessn_id=1&utm_source=share`), **статус 403** с телом защитной страницы). 403 выбран намеренно: текущий код уже деградирует на 403 (`service.py:369-370`), существующий `--verify` остаётся зелёным на Шаге 3. 200-OK-challenge, редиректы и неоднозначные цены — inline. URI в cassette уже канонические, общая `clean_url` в `cassettes.py` их не меняет (долг 453). Заголовок файлов: `# Synthetic fixture (WISHENKA-412): hand-written, not recorded from the live site`.
- **Последовательность**: research (этот документ) -> красные тесты и cassettes (Шаг 3, ПЕРВЫМИ, до production-кода) -> реализация `TemuRule` до зелёного (Шаг 4).

## Architecture

### Модули и ответственность

```mermaid
flowchart LR
  UI[Wish form / API] --> SVC[service.ItemPreviewService]
  SVC -->|clean_url| REG[marketplaces.MarketplaceRegistry]
  REG -->|builtin first, raw-host check| TEMU[TemuRule NEW]
  REG -->|builtin| ALI[AliExpressRule]
  REG -->|builtin| AMZ[AmazonEsRule]
  REG -->|snapshot rules| SNAP[Ozon/WB/... + external config]
  REG -->|fallback| GEN[generic clean_url]
  TEMU -->|non-product or foreign host| GEN
  SVC -->|rule.requires_product_url: product_identity before and after fetch| TEMU
  SVC -->|fetch, every redirect SSRF-validated| FET[fetcher]
  SVC -->|is_challenge: existing signatures, no new Temu ones| SIG[CHALLENGE_SIGNATURES]
  SVC -->|extract| PAR[parser.HtmlMetadataExtractor]
  PAR -->|_lookup_rule: strict_pricing only| REG
  PAR -->|generic cascade only| CASC[JSON-LD / OG / Microdata / title]
```

| Модуль | Изменение | Ответственность |
| ------ | --------- | --------------- |
| `wishenka/items/marketplaces.py` | **Изменяется**: новый класс `TemuRule`, константы `_TEMU_*`, регистрация в `_BUILTIN_RULES`, `__all__`. Остальное (базовые хуки, `get_rule`, `AmazonEsRule`, `AliExpressRule`) НЕ меняется | распознавание хостов, каноникализация, идентичность товара |
| `wishenka/items/parser.py`, `service.py`, `models.py`, `schemas.py` | **Не меняются** (хуки 411 читаются обобщённо) | цена/валюта, деградация |
| `rules_config.py`, `fetcher.py`, `ssrf.py`, `preview_cache.py`, `cassettes.py`, БД/миграции, шаблоны, UI | **Не меняются** | — |
| `tests/test_temu_support.py`, `tests/cassettes/marketplaces/temu_{product,antibot}.yaml` | **Новые** | регрессионные тесты, фикстуры |
| `doc/dev/items.md` | Обновляется на Шаге 8 | документация |

Зависимости пакетов не меняются: `service -> marketplaces -> parser`, `parser -> marketplaces` лениво (уже существует). **Новых ленивых импортов, новых вызовов `get_rule`, новых ветвлений по имени магазина в общем коде нет** (долги 450, 451 не усугубляются); `KNOWN_STORES` не меняется.

### Паттерны и обоснование

- **Strategy/Registry + always-on встроенное правило** (как 410/411): внешний файл правил заменяет базовые правила, `ConfiguredMarketplaceRule` не умеет ни точный хост, ни специальную очистку; правило Temu не пропадает при `marketplace_rules_path`.
- **Декларативные хуки вместо ветвлений** в экстракторе и сервисе; `KNOWN_STORES` не расширяется (суффиксное сопоставление отдавало бы «Temu» всем поддоменам и доменам-двойникам, нарушая DoD п. 1/4).
- **Allowlist** (`sku_id`), не blocklist.
- **Пропорциональность**: ни рефакторинга 410/411, ни новой общей логики; если Шаг 4 обнаружит, что нужна правка общего кода, это сигнал вернуться на Шаг 2.

### `TemuRule` (`marketplaces.py`)

```python
class TemuRule(BaseMarketplaceRule):
    domains = ("temu.com",)
    store_name = "Temu"
    store_name_overrides_page = True
    strict_pricing = True
    requires_product_url = True

    def matches(self, domain) -> bool       # после среза www.: ровно "temu.com"
    def matches_host(self, host) -> bool    # host.lower().strip() in {temu.com, www.temu.com}
    def product_identity(self, url) -> str | None
    def clean_url(self, url) -> str
```

- `_TEMU_HOSTS = frozenset({"temu.com", "www.temu.com"})`.
- `_TEMU_LOCALE = r"(?:[a-z]{2}(?:-[a-z]{2,3})?/)?"` (необязательный первый сегмент).
- `_TEMU_SLUG_PATH_RE = re.compile(rf"^/{_TEMU_LOCALE}(?P<slug>[^/]*)-g-(?P<pid>[0-9]{{8,20}})\.html/?\Z", re.IGNORECASE)`; `_TEMU_GOODS_PATH_RE = re.compile(rf"^/{_TEMU_LOCALE}goods\.html/?\Z", re.IGNORECASE)`; значения `goods_id` и `sku_id` проверяются `fullmatch` по `[0-9]{8,20}` / `[0-9]{1,20}` (только ASCII-цифры; `\Z`, а не `$`, чтобы `%0A` не проходил).
- Безопасный slug: `_TEMU_SLUG_RE = [A-Za-z0-9_.~%-]{0,200}` + функция `_temu_slug_is_safe` (без `..`, корректные `%XX`, декодированные байты — валидный UTF-8 с неприкосновенными ASCII-байтами). Все регэкспы линейны (slug `[^/]*` привязан к `^` и к хвосту `-g-<id>.html`, без вложенных квантификаторов); проверено на состязательных входах 100k символов.
- `_TEMU_VARIANT_KEYS = ("sku_id", "skuid")`.
- `product_identity(url)`: `urlparse` (отделяет `;params` от пути); `ValueError` (в т.ч. `_ = parts.port`), credentials или хост вне `_TEMU_HOSTS` -> `None`; путь по `_TEMU_SLUG_PATH_RE` и безопасный slug -> `pid` (небезопасный slug -> `None`); путь по `_TEMU_GOODS_PATH_RE` -> первое валидное `goods_id` из query (регистр ключа не важен) или `None`; иначе `None`. Форма `goods.html` поддерживает локаль для единообразия (допущение).
- `clean_url(url)`: если `product_identity(url)` не `None` -> слаговая форма `https://www.temu.com/<slug>-g-<pid>.html`, query-форма `https://www.temu.com/goods.html?goods_id=<pid>`, плюс `sku_id=<n>` для первого валидного значения варианта (в query-форме после `goods_id`); fragment/локаль/`;params`/хвостовой `/`/остальные параметры (включая `goods_id` в слаговой форме) удаляются, slug сохраняется; иначе `super().clean_url(url)`. Логирование как у `AliExpressRule.clean_url`: `marketplace_url_cleaned`, `url_domain="temu"` (константа), **только имена** удалённых ключей. `goods_id` в goods-форме СОХРАНЯЕТСЯ и не попадает в `removed_keys` (повторные/конфликтующие `goods_id` попадают); значения в логи не пишутся.
- `_BUILTIN_RULES = (AmazonEsRule(), AliExpressRule(), TemuRule())`; сопоставление правил взаимно исключающее по хостам, порядок значения не имеет.
- Различение `www.www.temu.com` обеспечивает существующая проверка `matches_host` по сырому хосту в `get_rule` (`marketplaces.py:388-391`, `:446`); новый механизм не нужен.

Условие осуществимости (проверено по реальным местам вызова): `service.py:177-181` берёт правило `get_rule(target_url)` для канонической ссылки и читает `requires_product_url` у `BaseMarketplaceRule`; `parser.py:638` читает `strict_pricing`; `derive_store_name` (`parser.py:402-404`) читает `store_name_overrides_page`; `MarketplaceRegistry.get_rule` вызывается как раньше (`marketplaces.py:442`). Каноническая ссылка (`https://www.temu.com/<slug>-g-<pid>.html` или `.../goods.html?goods_id=<pid>`) снова даёт `get_rule(...) is TemuRule` и `product_identity` равный `pid`, поэтому цепочка сервиса (сверка источника и итогового URL) согласована.

### Парсер, сервис, anti-bot

Не меняются. Цена/валюта: `strict_pricing=True` включает режим 411 (неоднозначное или без явной валюты => оба поля пусты; `$`/`¥` без кода неоднозначны; несколько разных цен => пусто). Сервис: `not_a_product_link` до сети; `redirected_off_product` на свежем и кеш-пути; деградировавшие ответы не кэшируются. Anti-bot: только существующие сигнатуры и статусы, новых сигнатур Temu нет (см. Research).

### Безопасность и ограничения (без ослабления)

Не меняются: SSRF-политика, DNS-проверки, таймауты, лимит размера, отказ от cookies/authorization, `PreviewCache`, `sanitize_link`. Каноническая ссылка всегда `https://www.temu.com/...`, а slug в ней проходит проверку безопасного алфавита (п. 28); чужой хост -> общая очистка, и `get_rule` его не отдаёт. В логах только имена ключей и константный `url_domain`, без query, ссылок и идентификаторов. `pid` строится только из `[0-9]{8,20}`.

### Интерфейсы

Публичные контракты `MarketplaceRule` Protocol, `MarketplaceRegistry.get_rule/clean_url/derive_store_name`, `ItemPreviewService.fetch_preview`, `HtmlMetadataExtractor.extract`, формат внешних правил, REST-схемы, UI, модель данных и миграции — **без изменений**. Добавляется только `TemuRule` (в `__all__`). Новых значений `fallback_reason` нет (используются `not_a_product_link`, `redirected_off_product` из 411).

### Влияние на другие магазины и риски

| Риск | Митигация |
| ---- | --------- |
| Влияние на другие магазины | Общий код не меняется; правило узко матчит два хоста; guard-тесты п. 2, 24; AliExpress/Amazon.es тесты без правок |
| Поддомены/другие хосты Temu | `matches` + `matches_host` (в т.ч. `www.www.temu.com`); `KNOWN_STORES` не трогаем; литералы п. 2 |
| Потеря варианта | `sku_id`/`skuId` сохраняется; иные формы выбора вариантов не поддерживаются (accepted, долг) |
| Неверная цена | Строгий режим (п. 11-14) |
| Валюта «по умолчанию» | В строгом режиме нет подстановки; на деградированном DTO `currency == DEFAULT_CURRENCY` при `price is None` (accepted, как 411, п. 26) |
| Редирект на постороннюю страницу | Сверка идентичности (п. 19); off-list цель скачивается и отбрасывается — **как в WISHENKA-411**, долг 457 |
| Кэш | Деградировавшие ответы не кэшируются; кэш-путь проходит сверку по `cached.urls[-1]` |

### Остаточные риски и решения (для Шага 7 — записи техдолга)

Принятые решения (автономный прогон; на ревью подтвердить). Каждый — **accepted**, запись техдолга Шага 7 обязательна:

1. **Структура ссылок и разметка Temu не проверены на реальных данных** (защита, обход вне области; источники — сторонние скраперы): формы `/<slug>-g-<id>.html`, `goods.html?goods_id=`, необязательная локаль, `sku_id` как вариант — допущения, закрепляемые синтетическими тестами. Долг: проверить на реальных ссылках/ответах, заменить синтетические cassettes; смежно с 445, 456.
2. **Риск «пустой slug» СНЯТ дизайном (blocker-fix TD-1)**: пользовательский slug сохраняется, сохранённая/запрашиваемая ссылка — рабочий путь пользователя без трекинга, а не непроверенная перезапись. Остаются непроверенными: ключ варианта `sku_id`, форма сегмента локали, форма `goods.html?goods_id=`. Принятое сужение: разные slug одного `id` не схлопываются (slug — косметика, не регион). Долг: проверка на живом Temu до релиза (смежно с 454).
3. **Варианты кроме `sku_id`** (`spec_gallery_id` и пр.), короткие ссылки «Поделиться», `m.` и региональные хосты — вне поддержки; долг по образцу 460/446.
4. **Сигнатуры anti-bot Temu не добавлены** (токены неизвестны): долг собрать реальные сигнатуры (смежно с 455, 444); 200 OK-защита без известных токенов и без редиректа не распознаётся.
5. **Валюта на деградированных DTO** — то же принятое отклонение, что в WISHENKA-411 (п. 4 там): `price is None`, `currency == DEFAULT_CURRENCY`; единообразное выражение «валюта пуста» — долг 459.
6. **Off-list редирект скачивается и отбрасывается** — как в WISHENKA-411, долг 457, не пересматривается.
7. **Строгая политика цены только у AliExpress и Temu** (и Amazon.es с собственной логикой) — долг 458; **хард-кодированные allowlist/хосты** — 452; **множественный поиск правила** — 451 (Temu новых вызовов `get_rule` не добавляет); **ленивые импорты/Amazon-ветки** — 450 (не наращиваются); **INFO-лог цены** — 448 (новых логов цены нет); **cassette tooling `clean_url`** — 453 (наши URI канонические); **тестовые пробелы** — 461.

## Q&A

- **Q: Подтвердилось ли допущение Шага 1, что отдельных правил Temu нет?**
  A: Да. Temu нет ни в `KNOWN_STORES`, ни в реестре; `get_rule` -> `None`, `derive_store_name` -> сырой домен (`temu.com`); очистка общая; валюта по умолчанию RUB (Research).
- **Q: Достаточно ли `KNOWN_STORES`/`ConfiguredMarketplaceRule`?**
  A: Нет: оба матчат поддомены, `ConfiguredMarketplaceRule` не умеет канонизацию и пропадает при внешнем файле. Нужен always-on встроенный `TemuRule`.
- **Q: Нужны ли изменения общего кода (парсер, сервис, модели)?**
  A: Нет. Все хуки (`strict_pricing`, `requires_product_url`, `matches_host`, `product_identity`, `store_name_overrides_page`), сервисные проверки, тип `currency: str | None` уже есть с 411 и читаются обобщённо.
- **Q: Какие данные ссылки несут товар и вариант?**
  A: Товар — число в `<slug>-g-<id>` либо `goods_id`; вариант — `sku_id` (алиас `skuId`), допущение без реальных ответов, закрепляется тестами.
- **Q: Как схлопнуть локаль/регион?**
  A: Срезать необязательный первый сегмент-локаль, СОХРАНИТЬ безопасный slug (и query-форму `goods.html?goods_id=`), оставить из параметров только `sku_id`, хост `www.temu.com`; результат один для обоих хостов и локаль-вариантов; разные slug одного `id` остаются разными (принятое сужение); идемпотентно.
- **Q: Почему slug сохраняется, а не заменяется пустым (blocker-fix TD-1)?**
  A: Очищенная ссылка и запрашивается, и сохраняется как ссылка желания; пустой slug подтверждён лишь сторонними скраперами, и при ошибке мёртвыми стали бы все ссылки Temu. Сохранение рабочего пути пользователя безопасно по построению; цена — slug-варианты одного товара не схлопываются (принято, TD-1). Небезопасный slug -> нетоварная ссылка, общая очистка.
- **Q: Как извлекаются метаданные? Нужен ли слой разметки или рендеринг?**
  A: Общий каскад JSON-LD/OG/Microdata; слой разметки не добавляется, рендеринга нет (причины в Research).
- **Q: Как обрабатываются редиректы?**
  A: Штатный `follow_redirects=True` с SSRF-проверкой каждого шага + сверка `product_identity` исходной и итоговой ссылки (`redirected_off_product`); поведение off-list цели — как в WISHENKA-411 (долг 457).
- **Q: Добавляются ли сигнатуры anti-bot Temu?**
  A: Нет (токены неизвестны); деградация по статусам 403/429/503, общим сигнатурам и редиректу на нетоварную страницу; долг на сбор реальных сигнатур (455-стиль).
- **Q: Что с валютой на деградированных DTO?**
  A: Принятое отклонение 411: `price is None`, `currency == DEFAULT_CURRENCY`; закреплено п. 26; долг 459.
- **Q: Есть ли открытые вопросы?**
  A: Нет; все решены как решения выше (допущения помечены как требующие подтверждения на реальных данных и ведут к долгу Шага 7).
- Ссылки: `ai-tasks/WISHENKA-412/10-requirements.md`, `ai-tasks/WISHENKA-411/20-architecture.md`, `ai-tasks/WISHENKA-410/20-architecture.md`, `doc/dev/items.md`, `wishenka/items/{marketplaces,parser,service,fetcher,cassettes}.py`; открытые источники о формах ссылок Temu (вторичные): `apify.com/hypebridge/temu-scraper`, `apify.com/yugenox/temu-scraper`, `brightdata.com/products/insights/sku-tracker/temu`, `help.netnut.io/.../ecommerce-scraper-api/temu/product-page`.
