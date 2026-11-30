# WISHENKA-354: Восстановление сценария повторной попытки при занятости сервиса во время фиксации получения подарка

## Research

1. **Воспроизведение и текущее состояние**:
   - Запуск целевого теста `make test-serial PYTEST_ARGS="tests/test_receipt_modal_browser.py::test_busy_keeps_dialog_and_chosen_quantity"` завершился успешно (`1 passed in 3.58s`).
   - Запуск всего файла `.venv/bin/pytest tests/test_receipt_modal_browser.py -v` также завершился успешно (`9 passed in 10.39s`).
2. **Первопричина расхождения (по истории git и коду)**:
   - В ранней версии теста (`tests/test_receipt_modal_browser.py`) инъекция `InventoryBusyError` выполнялась через `monkeypatch.setattr(module, "_execute", flaky)` на `wishenka.web.routes.receipts_ui._execute`.
   - После добавления идемпотентности в клиент (`wishenka/web/static/receipt.js`, заголовок `Idempotency-Key` в `submitReceipt`) обработчик `record_receipt_ui` (`wishenka/web/routes/receipts_ui.py`, строки 487–513) при наличии `idempotency_key` идёт через `request.app.state.wishlist_store.execute_wish_idempotent(...)`, а не через `receipts_ui._execute`. Из-за этого патч `_execute` перестал срабатывать при POST из модального окна, запрос завершался со статусом `201`, и ожидание текста занятости (`SENTENCES["busy"]`) падало по таймауту 5s.
   - В коммите `5df3877` (`fix(auth): break the wishlist store import cycle`) тест `test_busy_keeps_dialog_and_chosen_quantity` уже был переключён на патч `WishlistService.record_item_fulfillment` (строки 335–357 в `tests/test_receipt_modal_browser.py`), который вызывается внутри `mutate(svc)` как в идемпотентной, так и в неидемпотентной ветке `record_receipt_ui`.
3. **Проверка продакшн-цепочки при `InventoryBusyError`**:
   - В `wishenka/web/routes/receipts_ui.py` (строки 529–533) `except InventoryBusyError:` перехватывает исключение из `execute_wish_idempotent` и возвращает `_refusal_fragment(status.HTTP_503_SERVICE_UNAVAILABLE, BUSY, _sentence(BUSY, locale=locale))` с заголовком `X-Receipt-Refusal: busy` и OOB-фрагментом `#receipt-feedback`.
   - В `wishenka/wishlists/store.py` (`execute_wish_idempotent`, строки 1240–1310+) при исключении `InventoryBusyError` запись в `wl_idempotency_records` не сохраняется, поэтому повторный запрос с тем же `Idempotency-Key` не воспроизводит ошибку, а выполняет мутацию заново.
   - В `wishenka/web/static/receipt.js`:
     - `htmx:beforeSwap` (строки 419–433) распознаёт `X-Receipt-Refusal: busy` (`REFUSAL_REASONS`), устанавливает `detail.skipSharedDialog = true`, `detail.shouldSwap = true`, `detail.isError = false`, позволяя OOB-обновление `#receipt-feedback`.
     - `htmx:afterRequest` (строки 393–404) при `status === 503` сохраняет `form.dataset.idempotencyKey` и `form.dataset.idempotencyQty` для повторной попытки.
     - `finishAttempt` (строки 306–335) при оставшемся в DOM `#item-receipt-modal` оставляет фон `inert`, снимает `aria-busy`, разблокирует `.btn-receipt-confirm`, сохраняет выбранное количество в `[data-receipt-quantity]` и возвращает фокус в диалог.

## Implementation Plan

Поскольку первопричина падения (несогласованный seam в `test_busy_keeps_dialog_and_chosen_quantity`) уже устранена в коммите `5df3877`, а продакшн-поток обработки `InventoryBusyError` и повторной попытки с `Idempotency-Key` работает корректно и подтверждён прохождением всех 9 браузерных тестов в `tests/test_receipt_modal_browser.py`, изменения в исходном коде или тестах не требуются.

**Mandatory — Failing Repro (next Step 3):** `N/A — no behavioral change`. Ошибка, описанная в задаче, уже отсутствует на текущей ветке (`5df3877` заменил патч `receipts_ui._execute` на `WishlistService.record_item_fulfillment`), и целевой тест `tests/test_receipt_modal_browser.py::test_busy_keeps_dialog_and_chosen_quantity` уже проходит зелёным без модификации кода.

## Architecture

### System Module Diagram

```mermaid
flowchart LR
    JS["wishenka/web/static/receipt.js<br/>(submitReceipt, beforeSwap, afterRequest, finishAttempt)"]
    Route["wishenka/web/routes/receipts_ui.py<br/>(record_receipt_ui, _refusal_fragment)"]
    Store["wishenka/wishlists/store.py<br/>(WishlistStore.execute_wish_idempotent)"]
    Service["wishenka/wishlists/service.py<br/>(WishlistService.record_item_fulfillment)"]
    Test["tests/test_receipt_modal_browser.py<br/>(test_busy_keeps_dialog_and_chosen_quantity)"]

    JS -->|"POST .../receipt + Idempotency-Key"| Route
    Route -->|"execute_wish_idempotent(mutate)"| Store
    Store -->|"mutate(svc)"| Service
    Service -.->|"InventoryBusyError"| Route
    Route -.->|"503 + X-Receipt-Refusal: busy + OOB #receipt-feedback"| JS
    Test -.->|"monkeypatch.setattr"| Service
```

### Module Responsibilities & Interfaces

| Модуль | Ответственность | Ключевой интерфейс |
| ------ | --------------- | ------------------ |
| `wishenka/web/static/receipt.js` | Генерация/сохранение `Idempotency-Key`, блокировка формы на время запроса, обработка `X-Receipt-Refusal: busy`, сохранение диалога и количества | `htmx.ajax('POST', action, { headers: { 'Idempotency-Key': idemKey }, swap: 'none' })` |
| `wishenka/web/routes/receipts_ui.py` | Приём формы, маршрутизация идемпотентной мутации, маппинг `InventoryBusyError` в 503 OOB-фрагмент | `record_receipt_ui(...) -> Response`; `_refusal_fragment(503, BUSY, sentence)` |
| `wishenka/wishlists/store.py` | Атомарная проверка/запись `wl_idempotency_records`, сериализация записи по `item_id` | `WishlistStore.execute_wish_idempotent(...) -> IdempotentResult` |
| `wishenka/wishlists/service.py` | Бизнес-логика фиксации получения подарка | `WishlistService.record_item_fulfillment(item_id, actor, received_quantity, *, wishlist_id=...)` |
| `tests/test_receipt_modal_browser.py` | End-to-end браузерная проверка сценария занятости и повторного подтверждения | `test_busy_keeps_dialog_and_chosen_quantity` (патч `WishlistService.record_item_fulfillment`) |

### Selected Patterns & Justification

- **Single Seam for Fault Injection**: тест патчит доменный метод `WishlistService.record_item_fulfillment` вместо внутреннего хелпера роута `_execute`, что делает проверку независимой от выбора между `execute_wish` и `execute_wish_idempotent`.
- **Idempotency-Preserving Retry on 503**: сервер не сохраняет `wl_idempotency_records` при `InventoryBusyError`, а клиент сохраняет `Idempotency-Key` при статусе `503`, обеспечивая безопасный повтор тем же ключом.

## Q&A

- **Вопрос**: Почему тест `test_busy_keeps_dialog_and_chosen_quantity` уже проходит на текущей кодовой базе?
  **Ответ**: Коммит `5df3877` обновил тест, заменив патч `receipts_ui._execute` на патч `WishlistService.record_item_fulfillment`, который вызывается внутри `execute_wish_idempotent`.
- **Вопрос**: Требуются ли изменения в продакшн-коде `receipts_ui.py`, `receipt.js` или шаблонах?
  **Ответ**: Нет. Проверка кода и прогон `tests/test_receipt_modal_browser.py` (9/9 passed) подтверждают корректную обработку `InventoryBusyError` и повторной попытки.
