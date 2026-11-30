# WISHENKA-360: Повышение надёжности извлечения URL внешних скриптов в `test_browser_cdp_urls_match_base_template`

## Research

1. **Текущая реализация (`tests/test_browser_prerequisites.py`, строки 553–565):**
   Функция `test_browser_cdp_urls_match_base_template()` читает `wishenka/web/templates/base.html` и извлекает внешние URL скриптов регулярным выражением:
   ```python
   template_urls = set(re.findall(r'<script\s+src="(https://[^"]+)"', base_html))
   ```
   Затем сравнивает полученное множество с `{TELEGRAM_URL, HTMX_URL, JSON_ENC_URL}` из `tests/browser_cdp.py`.

2. **Текущее содержимое `wishenka/web/templates/base.html` (строки 8–13):**
   - Внешние скрипты:
     - `<script src="https://telegram.org/js/telegram-web-app.js"></script>`
     - `<script src="https://unpkg.com/htmx.org@1.9.12"></script>`
     - `<script src="https://unpkg.com/htmx.org@1.9.12/dist/ext/json-enc.js"></script>`
   - Локальные скрипты (уже используют `defer` после `src`):
     - `<script src="/static/app.js" defer></script>`
     - `<script src="/static/wishlist.js" defer></script>`
     - `<script src="/static/receipt.js" defer></script>`

3. **Выявленные уязвимости текущего regex:**
   - Шаблон `r'<script\s+src="(https://[^"]+)"'` требует, чтобы `src` шёл строго первым атрибутом после `<script`. Добавление `defer`, `async`, `crossorigin` или `integrity` перед `src` (например, `<script defer src="https://...">`) приводит к пропуску URL и ложному падению теста.
   - Более широкий regex (например, `r'<script\b[^>]*\bsrc="(https://[^"]+)"'`) устраняет проблему порядка атрибутов, но остаётся чувствительным к одинарным кавычкам (`src='...'`), пробелам вокруг `=`, символу `>` внутри значений предшествующих атрибутов и закомментированным блокам `<!-- <script ...> -->`.
   - Стандартный парсер `html.parser.HTMLParser` (stdlib Python) не требует внешних зависимостей, корректно разбирает атрибуты тегов в любом порядке, в любых кавычках и с произвольными переносами строк, игнорирует HTML-комментарии и непарсируемое содержимое внутри `<script>...</script>`, а также спокойно переносит Jinja2-выражения (`{{ ... }}`, `{% ... %}`), присутствующие в `base.html`.

## Implementation Plan

1. Добавить в `tests/test_browser_prerequisites.py` внутренний парсер `_HttpsScriptParser(html.parser.HTMLParser)` и публичную в рамках модуля вспомогательную функцию `_extract_https_script_srcs(html: str) -> list[str]`.
2. Обновить `test_browser_cdp_urls_match_base_template()` в `tests/test_browser_prerequisites.py`, заменив `re.findall(...)` на `set(_extract_https_script_srcs(base_html))`.
3. Добавить модульные тесты для `_extract_https_script_srcs` (атрибуты до и после `src`, многострочное форматирование, одинарные кавычки, фильтрация локальных скриптов и HTML-комментариев).

**Mandatory — Failing Repro (next Step 3):**
- **Что проверяет:** добавить в `tests/test_browser_prerequisites.py` тест `test_extract_https_script_srcs_handles_attributes_before_src`, который вызывает `_extract_https_script_srcs(...)` на синтетических HTML-фрагментах с `<script defer src="https://...">`, `<script async crossorigin="anonymous" src="https://...">`, многострочным `<script\n  defer\n  src="https://...">`, одинарными кавычками `src='https://...'`, а также негативными случаями (локальный `/static/app.js`, inline `<script>`, закомментированный `<!-- <script src="https://..."> -->`).
- **Где находится:** `tests/test_browser_prerequisites.py` (рядом с `test_browser_cdp_urls_match_base_template`), с наследованием модульного `pytestmark = pytest.mark.timeout(30)`.
- **Как гарантируется падение без внешних зависимостей:** тест полностью офлайн и работает на строковых литералах; до реализации `_extract_https_script_srcs` в Шаге 4 вызов функции падает (RED) с `NameError`/`AssertionError`.
- **Последовательность:** исследование (Шаг 2) → красный тест (Шаг 3) → реализация `_HttpsScriptParser` + `_extract_https_script_srcs` и перевод `test_browser_cdp_urls_match_base_template` на новый хелпер до зелёного прогона (Шаг 4).

## Architecture

### Компоненты и зависимости

```
tests/test_browser_prerequisites.py
  ├── _HttpsScriptParser(html.parser.HTMLParser)   [stdlib: html.parser]
  │     └── handle_starttag(tag, attrs) -> собирает src, начинающиеся с "https://"
  ├── _extract_https_script_srcs(html: str) -> list[str]
  ├── test_browser_cdp_urls_match_base_template()
  │     ├── читает wishenka/web/templates/base.html
  │     ├── вызывает set(_extract_https_script_srcs(base_html))
  │     └── сравнивает с {TELEGRAM_URL, HTMX_URL, JSON_ENC_URL} из tests/browser_cdp.py
  └── test_extract_https_script_srcs_handles_attributes_before_src()
        └── проверяет _extract_https_script_srcs на синтетических HTML-фрагментах
```

### Выбор паттерна и обоснование

- **Выбран `html.parser.HTMLParser` вместо regex:**
  - Стандартная библиотека Python (`html.parser`), ноль новых зависимостей.
  - Токенизация на уровне HTML-парсера полностью устраняет класс ошибок порядка атрибутов, форматирования, кавычек и HTML-комментариев.
  - Инкапсуляция в `_extract_https_script_srcs(html: str) -> list[str]` изолирует деталь разбора HTML от самой проверки согласованности URL в `test_browser_cdp_urls_match_base_template()` и делает логику напрямую тестируемой.
- **Продуктовый код (`wishenka/`) и `tests/browser_cdp.py` не изменяются.**

### Интерфейсы

```python
class _HttpsScriptParser(HTMLParser):
    """Collect ``https://`` ``src`` attribute values from ``<script>`` start tags."""

    def __init__(self) -> None: ...
    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None: ...


def _extract_https_script_srcs(html: str) -> list[str]:
    """Return ``https://`` ``src`` URLs from ``<script>`` tags in *html*."""
    ...
```

Поведение контракта:
- Учитываются только теги `<script>` (в `HTMLParser` имя тега и имена атрибутов приводятся к нижнему регистру автоматически).
- Извлекаются только значения атрибута `src`, которые не `None` и начинаются с `"https://"`.
- Локальные скрипты (`/static/...`), inline-скрипты без `src` и закомментированные теги игнорируются.

## Q&A

- **Почему выбрано `html.parser.HTMLParser`, а не расширенный regex `r'<script\b[^>]*\bsrc="(https://[^"]+)"'`?**
  Оба варианта допустимы по описанию задачи, но `HTMLParser` из stdlib надёжнее: он не ломается на одинарных кавычках, пробелах вокруг `=`, символе `>` в предшествующих атрибутах и HTML-комментариях, при этом оставаясь столь же компактным и быстрым.
- **Нужно ли возвращать `set[str]` или `list[str]` из `_extract_https_script_srcs`?**
  `list[str]` сохраняет порядок появления тегов в документе (удобно для отладки и юнит-тестов), а `test_browser_cdp_urls_match_base_template` при необходимости преобразует результат в `set(...)`.
