# WISHENKA-245: Исправить pre-existing падение проверки устойчивости фоновой очистки при сбое удаления уведомлений

## Research

В ходе анализа кодовой базы на текущем `HEAD` изучены:

- `wishenka/wishlists/cleanup.py` (`run_cleanup_cycle`, `_purge_notices`);
- `wishenka/notices/store.py` (`NoticeStore.purge_finished`);
- `tests/test_receipt_notices_extra.py` (`test_cleanup_cycle_survives_a_failing_notice_purge`);
- коммит `5df3877` (`git show 5df3877 -- tests/test_receipt_notices_extra.py`).

### Причина падения на базовом коммите `9b8bfaa`

1. В `wishenka/notices/store.py` метод `NoticeStore.purge_finished` имеет сигнатуру:
   ```python
   async def purge_finished(
       self,
       threshold: datetime,
       *,
       now: datetime | None = None,
       reminder_threshold: datetime | None = None,
       batch_size: int = DEFAULT_PURGE_BATCH_SIZE,
   ) -> int:
   ```
2. В `wishenka/wishlists/cleanup.py` вспомогательная функция `_purge_notices` вызывает `notice_store.purge_finished` с именованными параметрами `now=now` и `reminder_threshold=reminder_threshold`:
   ```python
   rows = await notice_store.purge_finished(
       threshold,
       now=now,
       reminder_threshold=reminder_threshold,
   )
   ```
3. На коммите `9b8bfaa` тестовый дублёр `_Broken` в `tests/test_receipt_notices_extra.py` определял метод только с одним позиционным/именованным аргументом:
   ```python
   async def purge_finished(self, threshold: datetime) -> int:
       raise RuntimeError("secret detail")
   ```
4. При вызове `run_cleanup_cycle(..., notice_store=broken)` Python выбрасывал `TypeError` на этапе связывания аргументов (`unexpected keyword argument 'now'`) **до** входа в тело `_Broken.purge_finished`. Блок `except Exception as err:` в `_purge_notices` перехватывал `TypeError` и записывал в структурированный лог `error_class="TypeError"`, из-за чего проверка `assert getattr(failed, "error_class", None) == "RuntimeError"` в `test_cleanup_cycle_survives_a_failing_notice_purge` падала.

### Решение в коммите `5df3877`

В коммите `5df3877` сигнатура `_Broken.purge_finished` в `tests/test_receipt_notices_extra.py` была обновлена:

```python
class _Broken:
    async def purge_finished(self, threshold: datetime, **_extra: object) -> int:
        raise RuntimeError("secret detail")
```

Добавление `**_extra: object` позволило дублёру принимать передаваемые `now` и `reminder_threshold`, благодаря чему тело метода выполняется и выбрасывает ожидаемое `RuntimeError("secret detail")`.

## Implementation Plan

- Изменения в production-коде и тестах не требуются, так как исправление уже присутствует в `HEAD` (коммит `5df3877`), а `tests/test_receipt_notices_extra.py` проходит (9/9).
- Дальнейшие шаги сводятся к верификации (проверка качества кода, наблюдаемости, технического долга и документации без модификации бизнес-логики).

**Mandatory — Failing Repro (next Step 3):** `N/A — verification-only`. Шаги 3 (Failing Repro Test) и 4 (Development) не выполняются (`N/A — verification-only`), поскольку причина падения уже устранена в коммите `5df3877`, на актуальном `HEAD` воспроизводимой регрессии нет, а задача не предполагает изменений runtime-поведения.

## Architecture

### Схема взаимодействия модулей

```mermaid
flowchart LR
    Runner["run_cleanup_cycle (wishenka/wishlists/cleanup.py)"] -->|"cleanup_expired_tokens / purge_archived_wishlists / ..."| WStore["WishlistStore"]
    Runner -->|"_purge_notices(notice_store, settings, effective_now)"| PurgeHelper["_purge_notices (cleanup.py)"]
    PurgeHelper -->|"purge_finished(threshold, now=now, reminder_threshold=reminder_threshold)"| NStore["NoticeStore (wishenka/notices/store.py)"]
    PurgeHelper -->|"purge_retention_records(...)"| NStore
    Test["test_cleanup_cycle_survives_a_failing_notice_purge (tests/test_receipt_notices_extra.py)"] -->|"notice_store=_Broken()"| Runner
```

### Модули и ответственность

| Модуль | Ответственность |
|---|---|
| `wishenka/wishlists/cleanup.py` | Оркестрация фонового цикла очистки (`run_cleanup_cycle`), изоляция сбоев очистки уведомлений в `_purge_notices`, формирование `CleanupStats` и структурированных логов (`background_cleanup_completed`, `receipt_notice_purge_failed`, `receipt_notice_rows_purged`). |
| `wishenka/notices/store.py` | Хранилище уведомлений (`NoticeStore`). Метод `purge_finished` выполняет пакетное удаление завершённых записей outbox для чеков и напоминаний по порогам `threshold` и `reminder_threshold`. |
| `tests/test_receipt_notices_extra.py` | Интеграционные и unit-проверки подсистемы уведомлений, включая тест устойчивости цикла очистки `test_cleanup_cycle_survives_a_failing_notice_purge` с тестовым дублёром `_Broken`. |

### Ключевые интерфейсы и контракты

- `run_cleanup_cycle(store: WishlistStore, settings: Settings, now: datetime | None = None, notice_store: NoticeStore | None = None) -> CleanupStats`
- `NoticeStore.purge_finished(self, threshold: datetime, *, now: datetime | None = None, reminder_threshold: datetime | None = None, batch_size: int = DEFAULT_PURGE_BATCH_SIZE) -> int`
- `_Broken.purge_finished(self, threshold: datetime, **_extra: object) -> int` — минимальный тестовый дублёр, совместимый с актуальным контрактом вызова в `_purge_notices`.

### Архитектурные паттерны и обоснование

- **Fault Isolation / Graceful Degradation**: `_purge_notices` перехватывает `Exception` при обращении к `notice_store`, логирует событие `receipt_notice_purge_failed` с уровнем `WARNING` и только именем класса исключения (`error_class=type(err).__name__`), не прерывая цикл `run_cleanup_cycle` и не допуская утечки текста исключения в структурированные поля лога.
- **Контрактная совместимость тестового дублёра**: использование `**_extra: object` в `_Broken.purge_finished` защищает тест от ложных падений с `TypeError` при наличии дополнительных именованных параметров у `NoticeStore.purge_finished`, сохраняя фокус проверки на обработке бизнес-сбоя (`RuntimeError`).

## Q&A

- **Вопрос:** Почему Шаги 3 и 4 помечены как `N/A — verification-only`?
  - **Ответ:** Целевое исправление сигнатуры `_Broken.purge_finished` уже внесено в репозиторий коммитом `5df3877`, и на текущем `HEAD` тест проходит. Повторное воспроизведение красного теста или изменение кода не требуется; остаётся верификация и оформление артефактов процесса.
- **Вопрос:** Достаточно ли `**_extra: object` в `_Broken.purge_finished` без дублирования всех именованных параметров `NoticeStore.purge_finished`?
  - **Ответ:** Да, для целей теста устойчивости (`test_cleanup_cycle_survives_a_failing_notice_purge`) достаточно принять `threshold` и любые keyword-аргументы через `**_extra: object`, чтобы гарантированно войти в тело метода и возбудить `RuntimeError`.
