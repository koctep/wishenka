# WISHENKA-359: Technical Debt Analysis

## Shortcuts Taken

1. **Другие браузерные тесты и хелперы по-прежнему хардкодят `"session_id"`** *(Priority: Low, Severity: NON-BLOCKER — out of scope for WISHENKA-359)*:
   - В рамках `WISHENKA-359` чтение `Settings().session_cookie_name` внедрено в `_open_page` (`tests/conftest.py:340`), однако ряд других браузерных тестов и вспомогательных функций всё ещё используют литерал `"session_id"` напрямую:
     - `tests/browser_screens.py:96, 277` (`page.set_cookie("session_id", ...)`)
     - `tests/test_personal_settings_browser.py:37, 834` (`page.set_cookie("session_id", ...)`)
     - `tests/test_bot_menu_miniapp_e2e_browser.py:152` (`page.set_cookie("session_id", ...)`)
     - `tests/test_visual_identity_browser.py:27` (`page.set_cookie("session_id", ...)`)
     - `tests/test_giver_csrf_repro_browser.py:131, 280, 372, 429` (`Network.setCookie` / `Network.deleteCookies` с `"name": "session_id"`)
     - `tests/test_bot_entry_repro.py:23` (`page._send("Network.setCookie", {"name": "session_id", ...})`)
   - При переопределении `WISHENKA_SESSION_COOKIE_NAME` в окружении эти тесты будут отправлять/удалять cookie с именем по умолчанию вместо настроенного.

2. **Отсутствие явной runtime-валидации `auth_mode` в `_open_page`** *(Priority: Low, Severity: NON-BLOCKER)*:
   - В `tests/conftest.py:339-344` используется конструкция `if auth_mode == "cookie": ... else: page.set_bearer(...)`. Статический анализ (`mypy`) защищает вызовы через `Literal["bearer", "cookie"]`, однако при передаче некорректного строкового значения в runtime ветка молча попадёт в `bearer` вместо явного `ValueError`.

## Code Quality Issues

1. **Дублирование логики `set_extra_headers` / `set_bearer` в тестовом стабе `_FakeCdpPage`** *(Priority: Low, Severity: NON-BLOCKER)*:
   - В `tests/test_conftest_open_page.py:30-38` класс `_FakeCdpPage` заново реализует `set_extra_headers` и `set_bearer` вместо того, чтобы тестировать реальную реализацию `CdpPage.set_extra_headers` / `CdpPage.set_bearer` из `tests/browser_cdp.py` через подмену `_send`.
   - При изменении логики формирования заголовков в `CdpPage.set_bearer` стаб в `test_conftest_open_page.py` может разойтись с реальным кодом.

## Missing Tests

1. **Прямые юнит-тесты для `CdpPage.set_extra_headers` и `CdpPage.set_bearer`** *(Priority: Low, Severity: NON-BLOCKER)*:
   - `tests/test_conftest_open_page.py` проверяет поведение `_open_page` на стабе `_FakeCdpPage`, но не содержит отдельного юнит-теста непосредственно для `CdpPage.set_extra_headers` и `CdpPage.set_bearer` в `tests/browser_cdp.py` (косвенно они проверяются реальными браузерными тестами, например `tests/test_wishlist_htmx_smoke_browser.py`).
   - Все тесты в `tests/test_conftest_open_page.py` имеют явный таймаут `pytestmark = pytest.mark.timeout(10)` (требование `do-testing` выполнено, блокеров нет).

## Performance Concerns

- **Инстанцирование `Settings()` при каждом вызове `_open_page(..., auth_mode="cookie")`** (`tests/conftest.py:340`):
  - Осознанный компромисс, зафиксированный в `ai-tasks/WISHENKA-359/20-architecture.md`: чтение `Settings().session_cookie_name` внутри `_open_page` (а не на уровне модуля) необходимо, чтобы `monkeypatch.setenv("WISHENKA_SESSION_COOKIE_NAME", ...)` в тестах корректно подхватывался без перезагрузки модуля. Накладные расходы для тестовой инфраструктуры пренебрежимо малы.

## Follow-up Tasks

- [ ] **NON-BLOCKER (`Priority: Low`)**: Унифицировать чтение `Settings().session_cookie_name` в оставшихся браузерных тестах и хелперах (`tests/browser_screens.py`, `tests/test_personal_settings_browser.py`, `tests/test_bot_menu_miniapp_e2e_browser.py`, `tests/test_visual_identity_browser.py`, `tests/test_giver_csrf_repro_browser.py`, `tests/test_bot_entry_repro.py`).
- [ ] **NON-BLOCKER (`Priority: Low`)**: Добавить прямой юнит-тест для `CdpPage.set_extra_headers` и `CdpPage.set_bearer` (с подменой `_send` у реального `CdpPage`), чтобы исключить расхождение между `_FakeCdpPage` и `tests/browser_cdp.py`.
