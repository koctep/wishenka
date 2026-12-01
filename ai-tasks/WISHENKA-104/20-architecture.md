# WISHENKA-104: Поддержка строгого CSP, единый источник представлений и адаптация под экранную клавиатуру в интерфейсе желаний

## Research

В ходе инспекции кодовой базы `wishenka/web/` и существующих тестов (`tests/test_csp_inline_removal_repro.py`) установлено текущее состояние компонентов:

1. **Inline-обработчики и строгий CSP (`script-src 'self'`)**:
   - Шаблоны `wishenka/web/templates/partials/item_edit_modal.html`, `item_preview_card.html` и `item_archive_modal.html` уже очищены от inline-атрибутов `onclick` и используют декларативные `data-*` атрибуты (`data-clear-target`, `data-qty-step`, `data-qty-target`).
   - Делегированные обработчики кликов для `[data-clear-target]` и `[data-qty-step][data-qty-target]` (с проверкой границ `min`/`max`) уже реализованы в `wishenka/web/static/app.js` (`handleDelegatedClick`), который подключается с `defer` в `wishenka/web/templates/base.html` (используемом `wishlist_detail.html`).
   - Файл `wishenka/web/static/miniapp.js` обслуживает только оболочку Telegram Mini App (`GET /` в `wishenka/web/routes/miniapp.py`, где уже задан заголовок `Content-Security-Policy: default-src 'self'; script-src 'self' https://telegram.org; style-src 'self'; ...`), тогда как серверно-рендеримые страницы вишлистов (`wishlist_detail.html`) используют `app.js`, `wishlist.js` и `receipt.js`.

2. **Дублирование HTML-разметки OOB-фрагментов в `wishenka/web/routes/items_ui.py`**:
   - `_render_created_item_response` (строки 228–243) формирует строковый литерал с четырьмя `hx-swap-oob` элементами:
     - `<div id="quick-add-preview-target" hx-swap-oob="innerHTML"></div>`
     - `<input type="text" id="quick-add-input" ... hx-swap-oob="true" />` — дублирует разметку `<input>` из `wishenka/web/templates/partials/item_quick_add.html` (строки 9–17), включая `hx-post`, `hx-trigger`, `hx-target`, `hx-swap`, `placeholder`, `autocomplete`.
     - `<div id="empty-items-placeholder" hx-swap-oob="delete"></div>`
     - `<div id="item-modal-container" hx-swap-oob="innerHTML"></div>`
   - `edit_item_ui` (строка 1220): строковый литерал `close_modal_oob = '<div id="item-modal-container" hx-swap-oob="innerHTML"></div>'`.
   - `archive_item_ui` (строки 1581–1585): строковый литерал с `<div id="item-card-{item_id}" hx-swap-oob="delete"></div>` и `<div id="item-modal-container" hx-swap-oob="innerHTML"></div>`.
   - `restore_item_ui` (строка 1649): строковый литерал `'<div id="empty-items-placeholder" hx-swap-oob="delete"></div>'`.
   - В `wishenka/web/gifted_view.py` уже существует `oob_text(element_id, text="") -> Markup`, но для удаления элементов (`hx-swap-oob="delete"`) и сброса `#quick-add-input` единый механизм шаблонов/парциалов не используется.

3. **Тактильный отклик (Telegram WebApp HapticFeedback)**:
   - В `wishenka/web/static/wishlist.js` (строки 188–202) уже реализована функция `haptic(kind)` с проверкой `webApp.isVersionAtLeast('6.1')` и `webApp.HapticFeedback`, но она используется только при drag-and-drop сортировке.
   - В `wishenka/web/static/app.js` при обработке степпера (`[data-qty-step]`) и закрытии модальных окон/превью (`[data-clear-target]`) вызов `HapticFeedback` отсутствует.

4. **Адаптация панели быстрого добавления под виртуальную клавиатуру (`visualViewport`)**:
   - В `wishenka/web/static/miniapp.css` (строки 313–340) `#quick-add-bar` (`.quick-add-container`) зафиксирован через `position: fixed; bottom: 0;`, а отступ `main` задаётся через `--quick-add-clearance`.
   - В `wishenka/web/static/app.js` функция `trackQuickAddClearance()` отслеживает только высоту панели через `ResizeObserver`, но ни один скрипт не подписывается на `window.visualViewport` (`resize` / `scroll`) для смещения `#quick-add-bar` над экранной клавиатурой.

## Implementation Plan

1. **Единый источник разметки для Quick Add и OOB-фрагментов (Python + Jinja2)**:
   - Вынести `<input id="quick-add-input" ...>` в отдельный переиспользуемый Jinja2-парциал `wishenka/web/templates/partials/item_quick_add_input.html` с поддержкой флага `oob` (`value=""` и `hx-swap-oob="true"` при `oob=true`).
   - Подключить `partials/item_quick_add_input.html` в `wishenka/web/templates/partials/item_quick_add.html` (`oob=false`).
   - Создать переиспользуемый Jinja2-парциал `wishenka/web/templates/partials/item_oob_resets.html` для OOB-операций (`clear_preview`, `reset_quick_add`, `delete_empty_placeholder`, `close_modal`, `delete_card_id`), который включает `partials/item_quick_add_input.html` при `reset_quick_add=true`.
   - Заменить все строковые HTML-литералы `hx-swap-oob` в `wishenka/web/routes/items_ui.py` (`_render_created_item_response`, `edit_item_ui`, `archive_item_ui`, `restore_item_ui`) на рендер `partials/item_oob_resets.html` через единую вспомогательную функцию `_render_item_oob_resets(...)`.

2. **Тактильный отклик (`HapticFeedback`) и адаптация к клавиатуре (`visualViewport`) в `wishenka/web/static/app.js` и `miniapp.css`**:
   - Добавить в `app.js` безопасный хелпер `triggerHaptic(kind)` (`selection` для `[data-qty-step]`, `impact` для `[data-clear-target]`) с проверкой `window.Telegram?.WebApp?.isVersionAtLeast?.('6.1')` и `try/catch` для бесшовной деградации в обычном браузере.
   - Добавить в `app.js` функцию `trackQuickAddViewport()`, подписывающуюся на `window.visualViewport` (`resize` и `scroll`) при наличии `#quick-add-bar` и обновляющую CSS-переменную `--quick-add-keyboard-offset` на `document.documentElement` (без inline `style` атрибутов в HTML, совместимо со строгим `style-src 'self'`).
   - Обновить `.quick-add-container` и `main:has(#quick-add-bar)` в `wishenka/web/static/miniapp.css` для использования `var(--quick-add-keyboard-offset, 0px)`.

3. **Верификация строгого CSP и отсутствия регрессий**:
   - Убедиться, что ни один изменённый шаблон или серверный OOB-ответ не содержит inline-скриптов, inline-обработчиков `on*` или inline-атрибутов `style`.

**Mandatory — Failing Repro (next Step 3):**
- **Файл тестов**: `tests/test_wishenka_104_csp_oob_repro.py` (новый модуль с `pytestmark = pytest.mark.timeout(30)`).
- **Что проверяют red-тесты до правки продакшн-кода**:
  1. **Единый источник разметки `#quick-add-input` и отсутствие OOB-литералов в `items_ui.py`**:
     - Существование парциалов `wishenka/web/templates/partials/item_quick_add_input.html` и `wishenka/web/templates/partials/item_oob_resets.html`, а также включение `item_quick_add_input.html` в `item_quick_add.html` (текущее состояние: парциалы отсутствуют → падает).
     - Статическая проверка `wishenka/web/routes/items_ui.py` (AST / поиск строковых литералов): отсутствие захардкоженных HTML-фрагментов `<input ... id="quick-add-input"`, `<div id="item-modal-container" hx-swap-oob`, `<div id="empty-items-placeholder" hx-swap-oob`, `<div id="quick-add-preview-target" hx-swap-oob` и `<div id="item-card-` в Python-коде роутов (текущее состояние: присутствуют → падает).
     - Контрактная проверка HTTP-ответов `POST /web/wishlists/{id}/items/quick`, `POST .../edit`, `POST .../archive`, `POST .../restore`: атрибуты `#quick-add-input` в OOB-ответе полностью совпадают с исходным рендером `item_quick_add.html`, и в ответах нет inline `on*` / `<script>`.
  2. **Тактильный отклик и `visualViewport` в `wishenka/web/static/app.js` и `miniapp.css`**:
     - Проверка наличия в `app.js` вызова `HapticFeedback` (`impactOccurred` / `selectionChanged` с проверкой `isVersionAtLeast('6.1')`) в обработчике делегированных кликов и подписки на `visualViewport` с обновлением `--quick-add-keyboard-offset` (текущее состояние: отсутствуют в `app.js` → падает).
     - Проверка наличия `--quick-add-keyboard-offset` в `miniapp.css` для `.quick-add-container` (текущее состояние: отсутствует → падает).
- **Изоляция от внешних зависимостей**: тесты используют локальный `app_env(tmp_path)` (SQLite) и статический анализ шаблонов/JS/CSS без живого Telegram API или браузера (при наличии Node.js опционально или через парсинг/юнит-проверку; основной репро работает в чистом `pytest` без внешних сервисов).
- **Последовательность**: исследование (Step 2) → написание red-тестов и подтверждение их падения (Step 3) → реализация парциалов, рефакторинг `items_ui.py`, доработка `app.js` и `miniapp.css` до прохождения всех тестов (Step 4).

## Architecture

### System Module Diagram

```mermaid
flowchart TD
    subgraph Client ["Browser / Telegram WebView (Strict CSP)"]
        DOM["Wishlist DOM (#items-list, #quick-add-bar, #item-modal-container)"]
        APPJS["wishenka/web/static/app.js\n- handleDelegatedClick (clear, qty stepper)\n- triggerHaptic (Telegram HapticFeedback)\n- trackQuickAddViewport (visualViewport)\n- trackQuickAddClearance (ResizeObserver)"]
        CSS["wishenka/web/static/miniapp.css\n- --quick-add-keyboard-offset\n- --quick-add-clearance"]
        HTMX["HTMX 1.9.12"]
    end

    subgraph Server ["FastAPI Web Layer (wishenka/web)"]
        ROUTES["wishenka/web/routes/items_ui.py\n(quick_add, create, edit, archive, restore)"]
        HELPER["_render_item_oob_resets()"]
        OOB_TPL["partials/item_oob_resets.html"]
        INPUT_TPL["partials/item_quick_add_input.html"]
        QUICK_TPL["partials/item_quick_add.html"]
        CARD_TPL["partials/item_card.html"]
    end

    DOM -->|click / input / visualViewport| APPJS
    APPJS -->|CSSOM setProperty| CSS
    DOM -->|hx-post / hx-get| HTMX
    HTMX -->|HTTP Request| ROUTES
    ROUTES --> CARD_TPL
    ROUTES --> HELPER
    HELPER --> OOB_TPL
    OOB_TPL -->|when reset_quick_add| INPUT_TPL
    QUICK_TPL -->|include| INPUT_TPL
    ROUTES -->|HTML + hx-swap-oob| HTMX
    HTMX -->|OOB DOM swap| DOM
```

### Module Responsibilities

1. **`wishenka/web/templates/partials/item_quick_add_input.html`** *(новый)*:
   - Единый источник разметки поля быстрого ввода `#quick-add-input` (`name="raw_input"`, `hx-post`, `hx-trigger`, `hx-target="#quick-add-preview-target"`, `hx-swap="innerHTML"`, локализованный `placeholder`, `autocomplete="off"`).
   - Принимает опциональный параметр контекста `oob` (по умолчанию `false`). При `oob=true` добавляет `value=""` и `hx-swap-oob="true"`.
2. **`wishenka/web/templates/partials/item_quick_add.html`** *(обновление)*:
   - Включает `partials/item_quick_add_input.html` с `oob=false` вместо дублирования разметки `<input>`.
3. **`wishenka/web/templates/partials/item_oob_resets.html`** *(новый)*:
   - Централизованный Jinja2-шаблон для генерации OOB-фрагментов операций над желаниями:
     - `clear_preview`: `<div id="quick-add-preview-target" hx-swap-oob="innerHTML"></div>`
     - `reset_quick_add`: включает `partials/item_quick_add_input.html` с `oob=true`
     - `delete_empty_placeholder`: `<div id="empty-items-placeholder" hx-swap-oob="delete"></div>`
     - `close_modal`: `<div id="item-modal-container" hx-swap-oob="innerHTML"></div>`
     - `delete_card_id`: `<div id="item-card-{{ delete_card_id }}" hx-swap-oob="delete"></div>`
4. **`wishenka/web/routes/items_ui.py`** *(обновление)*:
   - Удаляет строковые HTML-литералы OOB-фрагментов в `_render_created_item_response`, `edit_item_ui`, `archive_item_ui`, `restore_item_ui`.
   - Использует `_render_item_oob_resets(...)`, вызывающий `templates.get_template("partials/item_oob_resets.html").render(...)`.
5. **`wishenka/web/static/app.js`** *(обновление)*:
   - Расширяет `handleDelegatedClick(evt)` вызовом `triggerHaptic('selection')` при нажатии `[data-qty-step][data-qty-target]` и `triggerHaptic('impact')` при нажатии `[data-clear-target]`.
   - Добавляет `triggerHaptic(kind)` с безопасной проверкой `window.Telegram?.WebApp` и `isVersionAtLeast('6.1')`.
   - Добавляет `trackQuickAddViewport()`: при наличии `#quick-add-bar` и `window.visualViewport` вычисляет смещение клавиатуры `Math.max(0, Math.round(window.innerHeight - (vv.offsetTop + vv.height)))` и записывает `--quick-add-keyboard-offset` в `document.documentElement.style`.
6. **`wishenka/web/static/miniapp.css`** *(обновление)*:
   - Обновляет `.quick-add-container`: `bottom: var(--quick-add-keyboard-offset, 0px);`.
   - Обновляет `main:has(#quick-add-bar)`: `padding-bottom: calc(max(var(--quick-add-clearance), 9rem) + var(--quick-add-keyboard-offset, 0px));` для сохранения доступности прокрутки списка при открытой клавиатуре.

### Architectural Patterns and Justification

- **Single Source of Truth (Template Partial Composition)**: Вынесение `#quick-add-input` и OOB-фрагментов в Jinja2-парциалы исключает расхождение HTML-атрибутов, HTMX-конфигурации и локализации между начальной страницей и OOB-ответами сервера.
- **Delegated Event Handling**: Все клики по динамически подгружаемым HTMX-фрагментам (`item_edit_modal.html`, `item_preview_card.html`, `item_archive_modal.html`) обрабатываются единым слушателем на `document` в `app.js` без inline-скриптов и без повторной привязки после `htmx:afterSwap`.
- **Progressive Enhancement / Graceful Degradation**: `triggerHaptic` и `trackQuickAddViewport` проверяют наличие `Telegram.WebApp` / `HapticFeedback` / `window.visualViewport` и изолированы в `try/catch`, благодаря чему обычный браузер или устаревший WebView продолжают работать без ошибок.
- **CSSOM Custom Properties for CSP Compliance**: Позиционирование `#quick-add-bar` при открытии клавиатуры выполняется через CSS-переменную `--quick-add-keyboard-offset`, а не через inline `style` в HTML, что полностью совместимо со строгим CSP (`style-src 'self'`, `script-src 'self'`).

### Main Interfaces

- **Jinja2 Partial `partials/item_quick_add_input.html`**:
  - Контекст: `wishlist_id: int` (или `wishlist.id`), `locale: SupportedLocale`, `oob: bool = false`.
- **Jinja2 Partial `partials/item_oob_resets.html`**:
  - Контекст:
    - `wishlist_id: int | None = None` (обязателен при `reset_quick_add=true`)
    - `locale: SupportedLocale = DEFAULT_LOCALE`
    - `clear_preview: bool = false`
    - `reset_quick_add: bool = false`
    - `delete_empty_placeholder: bool = false`
    - `close_modal: bool = false`
    - `delete_card_id: int | None = None`
- **Python Helper `_render_item_oob_resets(...) -> str`** в `wishenka/web/routes/items_ui.py`:
  - Параметры: `request: Request`, `locale: SupportedLocale`, `wishlist_id: int | None = None`, `clear_preview: bool = False`, `reset_quick_add: bool = False`, `delete_empty_placeholder: bool = False`, `close_modal: bool = False`, `delete_card_id: int | None = None`.
  - Возвращает отрендеренную HTML-строку OOB-фрагментов.
- **Client-side CSS Custom Property Contract**:
  - `--quick-add-keyboard-offset`: задаётся в `document.documentElement.style` из `app.js` (`"<N>px"`), читается в `miniapp.css` для `.quick-add-container` и `main:has(#quick-add-bar)`.

## Q&A

- **Вопрос**: Нужно ли переносить обработчики степпера и закрытия модалки в `wishenka/web/static/miniapp.js`?
  **Ответ**: Нет. В ходе исследования подтверждено, что `miniapp.js` используется только на корневой странице `GET /` (оболочка Mini App), тогда как интерфейс списка желаний (`wishlist_detail.html`, `item_edit_modal.html`, `item_preview_card.html`) использует `wishenka/web/static/app.js`, где делегированные обработчики `[data-clear-target]` и `[data-qty-step]` уже реализованы. В `app.js` необходимо добавить недостающие `HapticFeedback` и `visualViewport`-адаптацию.
- **Вопрос**: Почему используется CSS-переменная `--quick-add-keyboard-offset` вместо прямого изменения `bar.style.bottom`?
  **Ответ**: Использование CSS-переменной на `:root` согласовано с уже существующим механизмом `--quick-add-clearance` в `app.js` и `miniapp.css`, позволяет одновременно смещать панель ввода и увеличивать `padding-bottom` у `main`, и не требует inline `style`-атрибутов в HTML.
