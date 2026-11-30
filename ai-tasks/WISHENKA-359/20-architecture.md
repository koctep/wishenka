# WISHENKA-359: Передача языка интерфейса в режиме cookie-аутентификации и чтение имени cookie из конфигурации в браузерных тестах

## Research

В ходе анализа кодовой базы и тестовой инфраструктуры изучены следующие модули:

1. **`tests/conftest.py` (`_open_page`, `wishlist_server`, `wishlist_page`, `share_page`, строки 224–410)**:
   - Фикстура `wishlist_server` создаёт `Settings(database_url=..., secret_key=..., application_origin=...)` из `wishenka.config.Settings` и запускает локальный `uvicorn.Server` с `create_app(settings)`.
   - Функция `_open_page(browser, pages, url, token, viewport, *, accept_language=None, auth_mode="bearer", use_real_htmx=False) -> CdpPage`:
     - В ветке `auth_mode == "cookie"` вызывает только `page.set_cookie("session_id", token, url)` — имя cookie захардкожено строкой `"session_id"`, а параметр `accept_language` полностью игнорируется.
     - В ветке `auth_mode == "bearer"` (else) вызывает `page.set_bearer(token, accept_language=accept_language)`.
     - При `token is None` параметр `accept_language` также не передаётся.
   - Фикстура `wishlist_page` пробрасывает `accept_language` и `auth_mode` в `_open_page`.
   - Единственный текущий вызов `auth_mode="cookie"` через `wishlist_page` находится в `tests/test_wishlist_htmx_smoke_browser.py:32` (без `accept_language`).

2. **`tests/browser_cdp.py` (`CdpPage`, строки 161–205)**:
   - `CdpPage.set_bearer(self, token: str, *, accept_language: str | None = None)` вызывает `self._send("Network.enable")` и `self._send("Network.setExtraHTTPHeaders", {"headers": headers})`, где `headers` содержит `Authorization` и (если задан `accept_language`) `Accept-Language`.
   - `CdpPage.set_cookie(self, name: str, value: str, url: str)` вызывает `self._send("Network.enable")` и `self._send("Network.setCookie", ...)`.
   - В протоколе CDP (Chrome DevTools Protocol) команда `Network.setExtraHTTPHeaders` полностью заменяет набор дополнительных заголовков для вкладки (а не дополняет его). Поэтому при наличии только `Accept-Language` (в cookie-режиме или для анонимного пользователя) нужен отдельный вызов или общий helper для `Network.setExtraHTTPHeaders`, а в bearer-режиме оба заголовка должны передаваться в одном словаре.

3. **`wishenka/config.py` (`Settings`, строка 83)**:
   - `Settings.session_cookie_name: str = "session_id"` (класс `BaseSettings` из `pydantic_settings`, читает переменные окружения, в т.ч. `SESSION_COOKIE_NAME`).
   - Продуктовый код (`wishenka/auth/session.py`, `wishenka/auth/dependencies.py`, `wishenka/web/security.py`, `wishenka/web/routes/auth.py`) и API-тесты (`tests/test_account_deletion_repro.py`, `tests/test_favorites_access_control.py`) уже используют `settings.session_cookie_name` как единый источник правды.

4. **Конвенции тестирования (`lsr-python`, `do-testing`)**:
   - Каждый тестовый модуль/тест в `tests/` должен объявлять `@pytest.mark.timeout(...)` или `pytestmark = pytest.mark.timeout(...)`.
   - Офлайн-тесты не должны обращаться к внешним ресурсам.

## Implementation Plan

1. **Расширить `CdpPage` в `tests/browser_cdp.py`**:
   - Выделить общий метод `set_extra_headers(self, headers: dict[str, str]) -> None`, который включает `Network.enable` и отправляет `Network.setExtraHTTPHeaders` с переданным словарём заголовков.
   - Обновить `set_bearer(self, token: str, *, accept_language: str | None = None)` так, чтобы он формировал словарь `headers` и делегировал отправку методу `set_extra_headers` (исключая дублирование CDP-вызовов).

2. **Обновить `_open_page` в `tests/conftest.py`**:
   - Импортировать `Settings` из `wishenka.config` (локально или на уровне модуля, аналогично `wishlist_server`).
   - В ветке `auth_mode == "cookie"` читать имя cookie динамически при вызове: `cookie_name = Settings().session_cookie_name` и передавать его в `page.set_cookie(cookie_name, token, url)`.
   - Если `accept_language` задан (не `None` и не пустая строка), вызывать `page.set_extra_headers({"Accept-Language": accept_language})` — как в ветке `auth_mode == "cookie"`, так и при `token is None` (единообразная обработка `accept_language` во всех режимах).
   - В ветке `auth_mode == "bearer"` сохранить вызов `page.set_bearer(token, accept_language=accept_language)`.
   - Обновить docstring фикстуры `wishlist_page`, если в нём упоминается захардкоженное имя `session_id`, заменив на описание с `Settings.session_cookie_name`.

3. **Добавить/довести до зелёного состояния тесты**:
   - Юнит-тесты для `_open_page` (`tests/test_conftest_open_page.py`), проверяющие оба режима аутентификации, передачу `Accept-Language` и чтение `SESSION_COOKIE_NAME` из `Settings`.
   - Проверить прохождение существующих браузерных и юнит-тестов (включая `tests/test_wishlist_htmx_smoke_browser.py`).

**Mandatory — Failing Repro (next Step 3):**
- **Где будет жить тест**: новый файл `tests/test_conftest_open_page.py` с `pytestmark = pytest.mark.timeout(10)`.
- **Как воспроизвести падение без внешних зависимостей**:
  - Использовать лёгкий in-memory fake/stub для `CdpBrowser` и `CdpPage` (перехватывающий вызовы `set_cookie` и CDP-команду `Network.setExtraHTTPHeaders` / `_send`), а также `monkeypatch.setenv("SESSION_COOKIE_NAME", "custom_wishenka_session")`.
  - **Кейс 1 (`test_open_page_cookie_mode_forwards_accept_language`)**: вызывает `_open_page(fake_browser, pages, "http://127.0.0.1:8000/web/wishlists/1", "tok", (412, 800), accept_language="ru", auth_mode="cookie")` и проверяет, что была отправлена команда `Network.setExtraHTTPHeaders` с `{"Accept-Language": "ru"}`. До исправления падает (red), так как в ветке `auth_mode == "cookie"` заголовок не выставляется.
  - **Кейс 2 (`test_open_page_cookie_mode_uses_settings_session_cookie_name`)**: задаёт `SESSION_COOKIE_NAME=custom_wishenka_session` через `monkeypatch.setenv`, вызывает `_open_page(..., auth_mode="cookie")` и проверяет, что `set_cookie` вызван с именем `"custom_wishenka_session"`, а не `"session_id"`. До исправления падает (red), так как `"session_id"` захардкожен.
  - Дополнительно в том же файле фиксируются регрессионные проверки: `accept_language=None` в cookie-режиме не отправляет `Network.setExtraHTTPHeaders`, а `auth_mode="bearer"` отправляет `Authorization` и `Accept-Language`.
- **Последовательность**: Step 2 (архитектура) → Step 3 (написать red-тесты в `tests/test_conftest_open_page.py` и зафиксировать их падение) → Step 4 (реализовать изменения в `tests/browser_cdp.py` и `tests/conftest.py` до зелёного прохождения всех тестов).

## Architecture

### Схема взаимодействия модулей

```mermaid
flowchart LR
    Test["Browser / Unit Test"] -->|wishlist_page / _open_page| Conftest["tests/conftest.py (_open_page)"]
    Conftest -->|Settings().session_cookie_name| Config["wishenka/config.py (Settings)"]
    Conftest -->|auth_mode == 'cookie': set_cookie + set_extra_headers| CdpPage["tests/browser_cdp.py (CdpPage)"]
    Conftest -->|auth_mode == 'bearer': set_bearer| CdpPage
    CdpPage -->|Network.setCookie / Network.setExtraHTTPHeaders| CDP["Chromium CDP Session"]
```

### Модули и ответственности

1. **`wishenka/config.py` (`Settings`)** *(без изменений)*:
   - Единый источник правды для имени сессионной cookie (`session_cookie_name`, по умолчанию `"session_id"`, переопределяется через переменную окружения `SESSION_COOKIE_NAME`).

2. **`tests/browser_cdp.py` (`CdpPage`)**:
   - Инкапсулирует низкоуровневые CDP-команды для одной вкладки браузера.
   - Предоставляет `set_extra_headers(headers: dict[str, str]) -> None` как единую точку вызова `Network.enable` + `Network.setExtraHTTPHeaders`.
   - `set_bearer(token: str, *, accept_language: str | None = None) -> None` формирует словарь заголовков и переиспользует `set_extra_headers`.
   - `set_cookie(name: str, value: str, url: str) -> None` устанавливает cookie через `Network.setCookie`.

3. **`tests/conftest.py` (`_open_page`)**:
   - Оркестрирует подготовку вкладки перед навигацией: выбор режима аутентификации (`"bearer"` или `"cookie"`), чтение `Settings().session_cookie_name`, установку cookie/заголовков и переход на `url`.

### Интерфейсы между модулями

- `CdpPage.set_extra_headers(self, headers: dict[str, str]) -> None`
  - Предусловие: активное WebSocket-соединение CDP.
  - Постусловие: отправлены `Network.enable` и `Network.setExtraHTTPHeaders` с `{"headers": headers}`.
- `_open_page(browser, pages, url, token, viewport, *, accept_language=None, auth_mode="bearer", use_real_htmx=False) -> CdpPage`
  - Сигнатура полностью обратно совместима со всеми существующими вызовами (`wishlist_page`, `share_page`, `tests/test_bot_entry_repro.py`).
  - При `auth_mode == "cookie"` и `token is not None`: читает `Settings().session_cookie_name`, вызывает `page.set_cookie(cookie_name, token, url)` и при наличии `accept_language` вызывает `page.set_extra_headers({"Accept-Language": accept_language})`.
  - При `auth_mode == "bearer"` и `token is not None`: вызывает `page.set_bearer(token, accept_language=accept_language)`.
  - При `token is None` и наличии `accept_language`: вызывает `page.set_extra_headers({"Accept-Language": accept_language})`.

### Выбранные паттерны и обоснование

- **Single Source of Truth (единый источник правды)**: чтение `Settings().session_cookie_name` непосредственно в `_open_page` при каждом вызове устраняет дублирование строки `"session_id"` и автоматически поддерживает переопределение `SESSION_COOKIE_NAME` в окружении (включая `monkeypatch.setenv` в тестах).
- **Единый helper для CDP-заголовков (`set_extra_headers`)**: устраняет дублирование логики `Network.enable` + `Network.setExtraHTTPHeaders` между `set_bearer` и cookie-веткой `_open_page`, а также явно учитывает семантику CDP (`Network.setExtraHTTPHeaders` перезаписывает все extra-заголовки вкладки).

## Q&A

- **Почему `Settings().session_cookie_name` вызывается внутри `_open_page`, а не на уровне модуля `tests/conftest.py`?**
  Вызов внутри `_open_page` гарантирует, что при изменении переменной окружения `SESSION_COOKIE_NAME` (например, через `monkeypatch.setenv` в конкретном тесте или фикстуре) `_open_page` получит актуальное значение, согласованное с `wishlist_server`.
- **Зачем добавлять `set_extra_headers` на `CdpPage`, а не вызывать `page._send(...)` напрямую из `tests/conftest.py`?**
  `_send` является приватным методом `CdpPage`. Публичный метод `set_extra_headers` сохраняет инкапсуляцию `CdpPage` и переиспользуется в `set_bearer`, что соответствует требованиям к качеству кода (отсутствие дублирования).
