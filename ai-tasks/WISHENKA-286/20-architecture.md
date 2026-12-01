# WISHENKA-286: Домен ссылки и защита учетных данных в URL

## Research

Проверено по коду на `8d2c9a0`, Python 3.13.5, локальными пробами без обращений в сеть.

- `urlsplit(url).hostname` отбрасывает учетные данные (по последнему `@`), порт и скобки IPv6
  и приводит имя к нижнему регистру. Порт проверяется только при чтении `.port`
  (`ValueError`); о ленивой проверке см.
  [bpo-33034](https://bugs.python.org/issue33034).
- Одной замены `netloc` на `hostname` недостаточно:

| Ввод | Что происходит |
| ---- | -------------- |
| `https://u:p@/x` | `hostname` пуст; `clean_url` берет запасным значением `netloc` и пишет `u:p@` |
| `https://u:p/w@host` | `hostname` равен `u`, но чтение `.port` дает `ValueError` |
| `https://user:pa ss@host/x` | классификатор отрезает до `https://user:pa`, остаток `ss@host/x` |
| `https://user:12 34@host` | отрезается до формально верной `https://user:12`, узел `user` |
| `https://o'brien@host.com/x` | отрезается на `'` (так же `"`, `<`, `>`) до `https://o` |

- `redact_url_credentials` возвращает `[invalid-url]` для неразбираемых адресов, а для
  `https://u:p@/x` возвращает `https:/x` (без узла). Ни то ни другое не является ссылкой.
- Найдена действующая утечка: для `https://u:SECRET/w@host` предпросмотр пытается загрузить
  адрес и пишет в `item_preview_network_error` текст `Invalid port: 'SECRET'`. В ответе
  `url` равен исходной строке с паролем.
- Найден риск, который создаст сама замена: `MarketplaceRegistry.get_rule` при `None` от
  `extract_domain` берет всю строку как домен. Тогда `https://u:p@/x.ozon.ru` даст «Ozon»,
  а `marketplace_rule_matched` запишет строку с паролем в `url_domain`.

## Implementation Plan

1. `items/parser.py`, `extract_domain`: разбор через `urlsplit`, чтение `.port` для проверки,
   результат из `.hostname` без `www.`; любая ошибка или пустой узел дают `None`.
2. `items/marketplaces.py`:
   - `clean_url`: убрать запасное значение `parts.netloc`; `url_domain` может быть `None`;
   - `get_rule`: брать строку как домен только если в ней нет `://` и `@`; иначе при
     `None` вернуть `None`.
3. `items/ssrf.py`: добавить `sanitize_link` (см. интерфейсы). `redact_url_credentials`
   не меняется.
4. `items/models.py`, `items/classifier.py`: признак `url_truncated`; при нем
   `residual_text=None`, а `url_domain` в `input_classified` равен `None`.
5. `items/service.py`, `fetch_preview`: ранний выход для неочищаемой ссылки; во всех
   остальных исходах `url=safe_target_url`.
6. `items/fetcher.py`, `fetch_and_extract`: название магазина и журнал по очищенной ссылке.
7. `web/routes/items_ui.py`: домен события предпросмотра только из `preview.url`; быстрое
   добавление не берет исходный ввод в название при обрезанной ссылке.
8. `tests/test_ssrf_configurable_settings.py`: убрать исключение для `input_classified`.
9. `doc/dev/items.md` (Шаг 8): абзац «Credential handling», новое событие и причина.

### Mandatory — Failing Repro (Step 3)

Новый файл `tests/test_url_credentials_domain.py`, у всех тестов
`pytest.mark.timeout`. Порядок: исследование, красный тест, исправление до зеленого.

Тест проверяет желаемое поведение:

- `extract_domain`: `user:pass@`, `user@`, `:pass@`, `WWW.` с портом и регистром дают узел;
  `https://[::1]:8080/item` и без порта дают `::1`; `https://u:p@/x`,
  `https://u:p/w@host`, `https://user:pa`, `https://[::1` дают `None`.
- `classify`, обрезанные формы (`url_truncated=True`, `residual_text is None`,
  `url_domain=None`): `https://user:pa ss@host.invalid/x`,
  `https://user:12 34@host.invalid`, `https://user:1234 @host.invalid/x`,
  `https://o'brien@host.invalid/x`, то же с `"`, `<`, `>` вместо `'`,
  `https://u:pa"ss word@host.invalid`.
- `classify`, обычные ссылки (`url_truncated=False`, `residual_text` как до исправления):
  - `https://shop.ru почта: vasya@mail.ru`;
  - `https://www.ozon.ru Подарок: кружка, пиши me@mail.ru`;
  - `https://shop.ru Для мамы: пиши на anna@mail.ru`;
  - `https://localhost:8000 a:b@c`;
  - `https://shop.ru подарок для @vasya`;
  - `https://shop.ru: пиши me@mail.ru`;
  - `(https://shop.ru:443), пиши me@mail.ru`;
  - `https://[::1] a@b.ru`;
  - `<https://shop.ru> почта vasya@mail.ru`.
- Название магазина (`derive_store_name`, `MarketplaceRegistry.derive_store_name`):
  `https://ozon.ru:x@evil.example.com/` не «Ozon»; `https://u:p@/x.ozon.ru` не дает
  магазина; в названии нет учетных данных.
- `fetch_preview`:
  - `user:pass@` и `user@`: `url` без учетных данных, причина `ssrf_blocked`;
  - `https://u:p/w@host.invalid`, `https://u:p@/x`, `https://user:pa ss@host.invalid/x`,
    `https://user:12 34@host.invalid/x`, `https://user:1234 @host.invalid/x`,
    `https://o'brien@host.invalid/x`: `url is None`, `store_name is None`, причина
    `invalid_url`, загрузка не вызывается; для обрезанных еще `title is None`.
- Названия при обрезанной ссылке: черновик бота (`bot/capture`) и форма с подробностями
  (`web/routes/items_ui`) не берут в название хвост после обрыва.
- `clean_url("https://u:p@/x?utm_source=a")`: в записях нет `u:p`.
- `fetch_and_extract` с `https://u:SECRET/w@host.invalid`: в записях нет `SECRET`.
- `caplog` на `DEBUG` по всем записям, без исключений по событиям: в сообщении и
  `record.__dict__` нет маркеров имени и пароля. Событие `ui_item_quick_add_preview`
  проверяется через веб-маршрут на тех же фикстурах, что в `test_wish_items_tma_ui.py`.

Без сети: ссылки с учетными данными блокируются до DNS; для остальных случаев подменить
`UrlMetadataService._fetch_html` (шпион, бросающий ошибку) либо DNS-разрешение. Маркеры
выбирать длинными и уникальными (`alice-secret-user`), чтобы проверка не совпадала случайно.

## Architecture

### Модули

```mermaid
flowchart TD
    UI[web/routes/items_ui] --> S[items/service: fetch_preview]
    B[bot/capture] --> S
    S --> C[items/classifier]
    S --> SL[items/ssrf: sanitize_link]
    S --> M[items/marketplaces: clean_url, registry]
    S --> F[items/fetcher: _fetch_html]
    C --> P[items/parser: extract_domain]
    SL --> R[items/ssrf: redact_url_credentials]
    SL --> P
    M --> P
    UI --> P
```

| Модуль | Ответственность в задаче |
| ------ | ------------------------ |
| `parser` | единственное правило «какой узел у ссылки»; не очищает ссылки |
| `ssrf` | единственное правило «какую ссылку можно показать и сохранить» |
| `classifier` | сообщает, что ссылка обрезана посреди учетных данных, и не отдает хвост |
| `service` | не выпускает наружу ссылку, не прошедшую очистку |
| `marketplaces` | не подставляет сырую строку вместо неопределенного домена |

Новая зависимость одна: `ssrf` импортирует `extract_domain` из `parser` (цикла нет).

### Интерфейсы

```python
def extract_domain(url: str | None) -> str | None:
    """Host without userinfo, port, brackets and www; None if undetermined."""


def sanitize_link(url: str) -> str | None:
    """Credential-free link, or None if the link cannot be cleaned safely."""
    safe = redact_url_credentials(url)
    return safe if extract_domain(safe) else None


@dataclass
class InputClassificationResult:
    ...
    url_truncated: bool = False
```

`sanitize_link` отвергает и `[invalid-url]`, и `https:/x`: у обоих нет узла.

### Обрезанная ссылка (пункт (b))

Классификатор ставит `url_truncated=True` только для явной ссылки (`https?://`), у
которой в найденной части после `//` нет `/`, `?`, `#` (обрыв внутри сетевой части), и
выполнено хотя бы одно из условий для текста сразу после совпадения (`re.match`):

1. **Обрыв на кавычке или угловой скобке**: подходит `["'<>][^\s/?#@]*@`, то есть
   слитный текст доходит до `@`. Двоеточие не требуется.
2. **Двоеточие в самой найденной ссылке**: сетевая часть содержит `:` и не является
   записью «узел:порт», а дальше подходит `[^/?#@]*@`. Двоеточие в тексте после ссылки
   не учитывается.

Записью «узел:порт» (это не учетные данные) считается полное совпадение без учета регистра:

```python
HOST_PORT = (
    r"(?:\[[0-9a-f:.]+\](?::\d{0,5})?"
    r"|(?:localhost|[^:@\[\]]+\.[^:@\[\]]+):\d{0,5})"
    r"[.,;:!)]*"
)
```

Это IPv6 в скобках с портом или без, а также `localhost` или имя с точкой с портом из
цифр (возможно, пустым). Знаки препинания в конце допускаются.

При `url_truncated=True` классификатор ставит `residual_text=None`: в остатке лежит хвост
имени или пароля, а его берут в название предпросмотр (`items/service`), черновик бота
(`bot/capture`) и форма с подробностями (`web/routes/items_ui`). Правка в одном месте
закрывает всех трех потребителей. Цена: пропадает и текст перед ссылкой. `normalized_url`
и `input_type` не меняются.

Правило проверено отдельной пробой (регулярное выражение ссылки из `classifier`, Python,
без сети) на примерах из Step 3 и из остаточных ограничений.

Только проверки порта мало: `https://user:12` формально верна. Расширять регулярное
выражение ссылки не стали: это меняет разбор обычных сообщений.

### Поток предпросмотра (пункт (c))

1. Классификация. Обычный текст обрабатывается как раньше.
2. `raw_link = classification.normalized_url or raw_input`.
3. Если `url_truncated` или `sanitize_link(raw_link) is None`, сразу вернуть запасной
   результат **до** `clean_url`, кэша и загрузки:

| Поле | Значение |
| ---- | -------- |
| `url` | `None` (никогда не `[invalid-url]` и не исходная строка) |
| `store_name` | `None` |
| `title` | `residual_text` (при `url_truncated` уже `None`) |
| `is_fallback` | `True` |
| `fallback_reason` | `invalid_url` (новое значение; потребителей причины вне сервиса нет) |

   Журнал: `WARNING`, `event=item_preview_invalid_url`, только `input_type`,
   `duration_ms`, `fallback_reason`. Ни ссылки, ни текста исключения.
4. Иначе `target_url = clean_url(raw_link)`, `safe_target_url = sanitize_link(target_url)`.
   Загрузка и ключ кэша по-прежнему используют `target_url`, поэтому ссылка с учетными
   данными блокируется как раньше (DoD 7). Все `ItemPreviewDTO.url`, включая успешный
   исход, получают `safe_target_url`.
5. Пустое название магазина превращается в `None` (`... or None`).

Карточка при `url=None` не создает скрытое поле `link`, шаблон менять не нужно.

### Прочие места

- `fetch_and_extract`: `safe = sanitize_link(url)`; `derive_store_name(safe)` только при
  `safe`, иначе `store_name=None`. При `safe is None` ни текст сообщения, ни `extra` не
  содержат `exc` (его текст цитирует часть пароля): вместо ссылки пишется
  `[invalid-url]`, вместо `exc` и в сообщении, и в `error` только имя класса исключения.
  `exc_info` не добавляется. При непустом `safe` в сообщении и `url` стоит `safe`.
- `items_ui`: `domain = extract_domain(preview.url)`. Запасной `normalized_url` убрать:
  для `https://user:12 34@host` он вернул бы `user`.
- `clean_url` (пункт (a)): для неопределенного домена `url_domain=None`.
- `quick_add_item` (исправление блокера после Step 7): если `title` пуст и
  `classify(raw_input).url_truncated`, исходный ввод не становится названием. Срабатывает
  существующий отказ `empty_title`: 400, локализованное `web.item.empty_title` в
  `#list-notice`, желание не создается. Поле быстрого добавления не сбрасывается, поэтому
  набранный текст остается в форме; название можно ввести в карточке предпросмотра.
  Без этой правки `residual_text=None` приводил к сохранению всей строки с именем и
  паролем (на `8d2c9a0` при отправке после предпросмотра названием был только хвост; прямая отправка
  без карточки предпросмотра сохраняла всю строку).

### Паттерны и обоснование

- **Одна граница очистки** (`sanitize_link`) с типом `str | None`: служебное значение не
  может случайно стать ссылкой.
- **Отказ по умолчанию**: не очистили, значит не показываем, не загружаем, не цитируем.
- Новых зависимостей и сетевых обращений нет; политика SSRF не меняется.

### Изменения поведения

- Любая неочищаемая ссылка, даже без учетных данных (`https://host:abc/x`), теперь дает
  `url=None` и `invalid_url` вместо исходной строки и `http_error`.
- Сюда же попадает ссылка с портом без пути, к которой вплотную приписан знак препинания
  (`(https://shop.ru:443),`): классификатор захватывает знак в порт.
- Быстрое добавление с обрезанной ссылкой и пустым названием отклоняется (`empty_title`),
  в том числе при ложном срабатывании `url_truncated`.
- Для остальных обычных ссылок поведение не меняется, кроме ложных срабатываний
  `url_truncated`, перечисленных ниже.

### Остаточные ограничения

Формально верные ссылки, неотличимые от обычных:

- `https://u:12/w@host`, `https://u:12#w@host`, `https://u:12?w@host`,
  `https://u/w:p@host`, `https://u:/w@host`: узел `u`, остальное путь, якорь или запрос.
  Они считаются обычными ссылками: имя `u` попадет в домен, пароль останется в ссылке.
  FR-4 говорит о некорректных ссылках; запрет `@` после узла сломал бы обычные адреса
  (DoD 10).

Обрезанные формы, которые правило не ловит (найденное начало считается ссылкой, если оно
формально верно; хвост остается в `residual_text` и может попасть в название):

- пробел в имени без двоеточия до него: `https://john smith@host`,
  `https://user :secret@host`;
- `/`, `?`, `#` между обрывом и `@`: `https://u:12 3/4@host`, `https://u:12 3#4@host`,
  `https://u:pa'ss?w@host` (здесь начало неверно и `url` равен `None`, но хвост остается
  в названии);
- начало пароля, похожее на «узел:порт»: `https://john.doe:12 34@host`,
  `https://john.doe: secret@host`;
- пробел после кавычки в имени без двоеточия: `https://o' brien@host`;
- кавычка или `<`, `>` сразу после `//` (`https://'brien@host.com/x`): явная ссылка не
  находится, ссылкой становится `host.com`, а `https://'brien@` остается в названии.

Ложные срабатывания (обычная ссылка дает `url=None`, `invalid_url` и пустое название):

- кавычка или скобка и слитно с ней адрес почты: `<a href="https://shop.ru">mail@x.ru</a>`;
- имя без точки (кроме `localhost`) с портом, а дальше `@`:
  `https://intranet:8080 пиши a@mail.ru`;
- ссылка, уже содержащая учетные данные с паролем, а дальше `@`:
  `https://u:p@shop.ru пиши a@mail.ru` (отказ по умолчанию вместо очищенной ссылки).

### Вне объема (утечки, не закрываемые дизайном)

Из требований:

- исходный ввод как название при быстром добавлении в веб-интерфейсе (кроме обрезанной
  ссылки, см. «Прочие места»);
- ссылка из исходного ввода в черновике бота (при обрезанной ссылке это найденное
  начало, например `https://user:pa`);
- форма с подробностями берет ссылку из ввода, если готовая не передана (при `url=None`
  это относится и к неочищаемым ссылкам, включая начало обрезанной);
- секреты в параметрах запроса;
- ранее сохраненные ссылки и названия.

Дополнительно, не покрыто:

- ссылка без схемы `u:p@host.com/x` (и с чужой схемой, `ftp://u:p@host.com`): ссылка
  предпросмотра чистая, но `u:p@` остается в `residual_text` и попадает в `title`
  предпросмотра и черновика бота;
- то же без схемы с именем, похожим на домен (`john.de:pass@host.com`): имя становится
  ссылкой, доменом в журнале и названием магазина.

## Q&A

**Почему не сделать `url` равным `[invalid-url]`?** Значение попало бы в скрытое поле
`link` и сохранилось как ссылка подарка.

**Почему не вырезать учетные данные из неразбираемой строки регулярным выражением?** Для
нее неизвестно, где кончается пароль; ошибка означает утечку.

**Открытые вопросы**: блокирующих нет. На усмотрение ревью: приемлемы ли остаточные
ограничения для формально верных ссылок.
