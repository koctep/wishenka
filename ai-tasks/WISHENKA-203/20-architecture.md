# WISHENKA-203: Обработка ошибок загрузки и DOM-тесты UI для удаленных списков в Mini App

## Research

### 1. Клиентская логика (`wishenka/web/static/miniapp.js`)
- В `renderHome()` (строки 634–638) загрузка данных главного экрана выполняется через `Promise.all`:
  ```javascript
  const [lists, favs, deletedLists] = await Promise.all([
    api('/api/wishlists'),
    api('/api/favorites').catch(() => []),
    api('/api/wishlists/deleted').catch(() => [])
  ]);
  ```
  Любая сетевая или серверная ошибка `GET /api/wishlists/deleted` молча преобразуется в `[]`.
- Далее (строки 739–784) при `Array.isArray(deletedLists) && deletedLists.length > 0` создается секция `section.wishlist-section.deleted-section.wishlist-section--deleted` с заголовком `renderSectionHeader(deletedSection, deletedTitle, deletedLists.length, t('miniapp.home.deleted_sub'))` и карточками `div.wishlist-card.deleted-wishlist-card`.
- Кнопка восстановления `.wishlist-card-restore` обернута в `pending(async () => { ... }, t('miniapp.deleted.restoring'))`. Хелпер `withPending` (строки 179–193) выставляет `control.disabled = true`, `aria-busy="true"`, класс `is-pending`, а в `finally` сбрасывает блокировку. При `err.status === 410` вызывается `await showHome()` и `status(t('miniapp.deleted.expired'), 'error')`; при прочих ошибках — `status(t('miniapp.deleted.restore_failed'), 'error')`.
- Хелпер `renderSectionHeader(section, title, count, subtitle)` (строки 284–294) безусловно добавляет `<span class="section-count">{count}</span>`. Для состояния ошибки показа секции без числового счетчика необходимо поддерживать `count == null` (не рендерить `.section-count`).
- Аналогичный паттерн inline-ошибки с кнопкой повтора уже используется в `showHistory()` (строки 441–452): `p.history-error[role="alert"]` + `button(..., 'history-retry')`.

### 2. Стилизация (`wishenka/web/static/miniapp.css`)
- Сейчас для удаленных списков определены только `.wishlist-section--deleted` (строки 202–204: `border-style: dashed; border-color: var(--muted-border); border-left: 4px solid var(--muted);`) и `.deleted-meta` (строка 305: `margin-left: 0; flex-shrink: 0;`).
- Выделенные стили для `.deleted-section`, `.deleted-wishlist-card`, `#app button.wishlist-card-restore`, `.deleted-error` и `#app button.deleted-retry` отсутствуют — карточки удаленных списков наследуют только общие правила `.wishlist-card`.
- Базовые токены в `:root` (строки 1–29): `--touch-target: 44px`, `--surface`, `--surface-subtle`, `--border-subtle`, `--muted-border`, `--ink`, `--muted`, `--accent`, `--accent-soft`, `--accent-dark`, `--danger`.

### 3. Локализация (`wishenka/i18n/catalog.py`)
- В каталогах `en` (строки 436–444) и `ru` (строки 1105–1111) уже определены ключи:
  - `miniapp.deleted.heading`, `days_left`, `restore`, `restoring`, `restored`, `expired`, `restore_failed`.
- Отсутствуют ключи для состояния ошибки загрузки и повторной попытки:
  - `miniapp.deleted.load_failed`
  - `miniapp.deleted.retry`
  - `miniapp.deleted.retrying` (для `pending`-сообщения при повторной загрузке).

### 4. Автоматизированные тесты (`tests/`)
- В `tests/test_wishlist_deleted_restore.py` (`test_deleted_i18n_keys_and_miniapp_ui_wiring`, строки 361–383) выполняется только статическая проверка наличия строк в `miniapp.js` и ключей в `catalog.py`.
- В репозитории есть полноценный браузерный тестовый контур на базе Chrome DevTools Protocol: `tests/browser_cdp.py` (`CdpBrowser`, `CdpPage`), `tests/browser_screens.py` (`open_miniapp`, `provision_user`), `tests/conftest.py` (`BrowserServer`).
- Существующие браузерные тесты (`tests/test_history_screen_browser.py`, `tests/test_wishlist_delete_browser.py`) используют `page.preload(...)` с оберткой `window.fetch` для детерминированного воспроизведения `500`, `410`, сетевых отказов (`TypeError`) и удержания запроса (`hold`) с проверкой `disabled` и `aria-busy="true"` без внешних зависимостей.

## Implementation Plan

1. **Локализация (`wishenka/i18n/catalog.py`):**
   - Добавить ключи `miniapp.deleted.load_failed`, `miniapp.deleted.retry`, `miniapp.deleted.retrying` в `en` и `ru` каталоги.
   - Обновить набор ожидаемых ключей в `tests/test_wishlist_deleted_restore.py::test_deleted_i18n_keys_and_miniapp_ui_wiring`.
2. **Обработка ошибок и рефакторинг секции удаленных списков (`wishenka/web/static/miniapp.js`):**
   - Убрать молчаливый `.catch(() => [])` для `GET /api/wishlists/deleted`; вместо этого преобразовывать результат в дискриминированный объект `{ok: true, items}` / `{ok: false, error}`.
   - Расширить `renderSectionHeader(section, title, count, subtitle)` так, чтобы при `count == null` бейдж `.section-count` не добавлялся.
   - Вынести рендеринг содержимого `.deleted-section` в отдельную функцию (`renderDeletedSectionContent`) и создание карточки в `deletedWishlistCard`, чтобы начальная загрузка и повторная попытка (`retryDeletedSection`) использовали единый путь рендеринга.
   - При ошибке загрузки отображать `.deleted-section.deleted-section--error` с сообщением `p.deleted-error[role="alert"]` и кнопкой `button.deleted-retry`, обернутой в `pending(..., t('miniapp.deleted.retrying'))`.
   - При клике на `.deleted-retry` выполнять повторный запрос `GET /api/wishlists/deleted` in-place (без перезагрузки остальных секций экрана), с проверкой `homeRenderToken` против гонок навигации. Если после повтора список пуст (`ok: true, items.length === 0`), удалять `.deleted-section` из DOM; если есть элементы — отобразить карточки; если снова ошибка — оставить блок ошибки и разблокировать кнопку.
3. **Выделенные стили (`wishenka/web/static/miniapp.css`):**
   - Добавить правила для `.deleted-section`, `.deleted-section--error`, `.deleted-wishlist-card`, `.deleted-wishlist-card .wishlist-card-title`, `.deleted-error`, `#app button.deleted-retry`, `#app button.wishlist-card-restore` с использованием существующих CSS-переменных, touch-target `>= 44px`, переноса длинных строк (`overflow-wrap: anywhere`) и корректной адаптации на узких мобильных и широких экранах.
4. **Поведенческие браузерные тесты (`tests/test_deleted_wishlists_browser.py`):**
   - Реализовать полный набор CDP-тестов для `en` и `ru` локалей.

**Mandatory — Failing Repro (next Step 3):**
- **Где живет:** `tests/test_deleted_wishlists_browser.py` (`pytestmark = [pytest.mark.timeout(45), pytest.mark.browser]`).
- **Как форсируются сбои без внешних зависимостей:** локальный `BrowserServer` + `CdpBrowser` из `tests/browser_cdp.py`, предзагруженный `window.fetch` wrapper (`page.preload(...)`), управляющий ответами на `GET /api/wishlists/deleted` и `POST /api/wishlists/{id}/restore-deleted` (`real`, `500`, `410`, `reject`, `hold`).
- **Что проверяет (желаемое поведение, которое должно падать до Шага 4):**
  1. При `500` или сетевом отказе `GET /api/wishlists/deleted` активные/совместные/избранные списки отображаются нормально, а на экране присутствует `.deleted-section` с `.deleted-error[role="alert"]` и кнопкой `.deleted-retry`. При нажатии `.deleted-retry` в режиме `hold` кнопка получает `disabled=true` и `aria-busy="true"`, после чего при `real` блок ошибки заменяется на `.deleted-wishlist-card` (или скрывается, если удаленных списков нет).
  2. При нажатии `.wishlist-card-restore` в режиме `hold` кнопка блокируется (`disabled=true`, `aria-busy="true"`), при ответе `500` появляется статус ошибки `miniapp.deleted.restore_failed`, кнопка разблокируется (`disabled=false`) и карточка остается для повтора; при последующем `real` список восстанавливается и исчезает из `.deleted-section`.
  3. При ответе `410` на `POST /api/wishlists/{id}/restore-deleted` статус показывает `miniapp.deleted.expired`, а экран обновляется и удаляет просроченный список из `.deleted-section`.
- **Последовательность:** исследование (Шаг 2) → красный тест в Шаге 3 (`pytest tests/test_deleted_wishlists_browser.py` падает на отсутствии `.deleted-error`/`.deleted-retry`) → реализация в `miniapp.js`, `miniapp.css`, `catalog.py` в Шаге 4 до зеленого прогона.

## Architecture

### Модульная схема

```mermaid
flowchart TD
    Home["renderHome() (miniapp.js)"] -->|"Promise.all"| FetchActive["api('/api/wishlists') & api('/api/favorites')"]
    Home -->|"Promise.all"| FetchDeleted["loadDeletedWishlists() -> {ok, items | error}"]
    FetchDeleted --> DeletedSection["renderDeletedSection(root, result, token)"]
    DeletedSection -->|"ok && items.length === 0"| Hidden["Секция не рендерится / удаляется"]
    DeletedSection -->|"ok && items.length > 0"| Cards["deletedWishlistCard(item)"]
    DeletedSection -->|"!ok"| ErrorState["deletedErrorState(onRetry)"]
    ErrorState -->|"click .deleted-retry (withPending)"| Retry["retryDeletedSection(section, token)"]
    Retry --> FetchDeleted
    Cards -->|"click .wishlist-card-restore (withPending)"| Restore["POST /api/wishlists/{id}/restore-deleted"]
    Restore -->|"200 OK"| ShowHomeOk["showHome() + status(restored, 'success')"]
    Restore -->|"410 Gone"| ShowHomeExp["showHome() + status(expired, 'error')"]
    Restore -->|"5xx / Network"| KeepCardErr["status(restore_failed, 'error'), кнопка разблокирована"]
```

### Ответственность модулей и интерфейсы

1. **`wishenka/web/static/miniapp.js` (Client UI Controller):**
   - `loadDeletedWishlists()`: возвращает `Promise<{ok: true, items: Array} | {ok: false, error: Error}>` вместо `.catch(() => [])`. Не пробрасывает исключение в `Promise.all`, гарантируя независимость загрузки основных секций (`FR-3`).
   - `renderSectionHeader(section, title, count, subtitle)`: при `count !== null && count !== undefined` отображает `.section-count`; при `null`/`undefined` пропускает бейдж.
   - `renderDeletedSectionContent(section, result, token)`: единая точка заполнения `section.wishlist-section.deleted-section.wishlist-section--deleted`:
     - При `!result.ok`: добавляет класс `deleted-section--error`, рендерит заголовок без счетчика, `p.deleted-error[role="alert"]` (`t('miniapp.deleted.load_failed')`) и `button.deleted-retry` (`t('miniapp.deleted.retry')`), обернутую в `pending(..., t('miniapp.deleted.retrying'))`.
     - При `result.ok && result.items.length > 0`: снимает `deleted-section--error`, рендерит заголовок со счетчиком `result.items.length` и список `deletedWishlistCard(l)`.
     - При `result.ok && result.items.length === 0`: удаляет `section` из DOM (`section.remove?.()`).
   - `deletedWishlistCard(l)`: строит `div.wishlist-card.deleted-wishlist-card` с `.wishlist-card-title`, `.history-time.deleted-meta` и `.wishlist-card-actions > button.wishlist-card-restore`. Использует существующий `pending(..., t('miniapp.deleted.restoring'))` для блокировки кнопки на время запроса и автоматической разблокировки в `finally`.

2. **`wishenka/web/static/miniapp.css` (Presentation / Styling):**
   - `.deleted-section`: приглушенная пунктирная граница (`var(--muted-border)`), левый акцент `var(--muted)`, согласованные отступы.
   - `.deleted-section--error`: визуальный акцент состояния ошибки без блокировки остального интерфейса.
   - `.deleted-wishlist-card`: приглушенный фон (`var(--surface-subtle)`), пунктирная рамка (`1px dashed var(--muted-border)`), четкое выравнивание заголовка и `.deleted-meta`.
   - `#app button.wishlist-card-restore` и `#app button.deleted-retry`: минимальный размер цели нажатия `var(--touch-target)` (44px), корректный перенос текста (`overflow-wrap: anywhere`), явная стилизация состояний `:hover:not(:disabled)` и `:disabled`.
   - `.deleted-error`: `color: var(--danger); font-weight: 600; margin: 0 0 .5rem;`.

3. **`wishenka/i18n/catalog.py` (Localization):**
   - Новые ключи в `en` и `ru`:
     - `miniapp.deleted.load_failed`
     - `miniapp.deleted.retry`
     - `miniapp.deleted.retrying`

4. **`tests/test_deleted_wishlists_browser.py` & `tests/test_wishlist_deleted_restore.py` (Automated Verification):**
   - Браузерные тесты на базе `CdpBrowser` проверяют реальные DOM-состояния, блокировку/разблокировку кнопок, локализацию `en`/`ru`, восстановление после сбоя и обработку `410 Gone`.
   - Контрактный тест `test_deleted_i18n_keys_and_miniapp_ui_wiring` дополняется новыми ключами `miniapp.deleted.*`.

### Выбранные архитектурные паттерны и обоснование
- **Result-объект (`{ok, items | error}`) вместо подавления исключений:** позволяет изолировать ошибку необязательной секции от `Promise.all` (не ломая основной экран) и при этом явно отличать «удаленных списков нет» от «произошел сбой загрузки».
- **Единый идемпотентный рендерер секции (`renderDeletedSectionContent`):** исключает дублирование DOM-кода между первоначальной загрузкой и повторной попыткой.
- **Переиспользование `withPending` / `pending`:** стандартный механизм Mini App уже гарантирует `disabled = true`, `aria-busy = "true"`, защиту от повторных кликов через `WeakSet` и гарантированный сброс в `finally`.

## Q&A

- **В:** Нужно ли при нажатии на кнопку «Повторить» перезагружать весь главный экран (`showHome()`) или только секцию удаленных списков?\
  **О:** Лучше обновлять только секцию удаленных списков in-place: это быстрее, не вызывает мерцания активных и избранных списков и предотвращает лишние запросы к `/api/wishlists` и `/api/favorites`. При этом токен `homeRenderToken` защищает от устаревшего обновления, если пользователь успел перейти на другой экран.
- **В:** Нужно ли менять серверный API `GET /api/wishlists/deleted` или `POST /api/wishlists/{id}/restore-deleted`?\
  **О:** Нет, серверные эндпоинты и возвращаемые ими коды (`200`, `410`, `409`, `404`) уже реализованы и покрыты тестами; изменения ограничены клиентской частью, локализацией и браузерными тестами.
