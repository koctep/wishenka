# WISHENKA-257: Индексная оптимизация батчевой очистки очередей уведомлений

## Research

### 1. Текущее состояние `NoticeStore._purge_batch` (`wishenka/notices/store.py`)

Батчевая очистка в `NoticeStore._purge_batch` (строки 396–446) выполняет два запроса в транзакции `BEGIN IMMEDIATE`:

1. **`notification_outbox`**:
   ```sql
   DELETE FROM notification_outbox
   WHERE id IN (
       SELECT id FROM notification_outbox
       WHERE updated_at <= :threshold
         AND status IN ('sent', 'skipped', 'failed')
       ORDER BY id LIMIT :batch_size
   )
   ```
   - Колонка `updated_at` имеет тип `TEXT NOT NULL` (формат ISO-8601 UTC, см. `add_notice_outbox.py`, `add_notice_uncertain.py`).
   - Единственный индекс на таблице — `idx_notice_outbox_due ON notification_outbox(status, next_attempt_at)`. Индекса по `(status, updated_at)` нет, поэтому подзапрос вынужден сканировать все строки с `status IN ('sent', 'skipped', 'failed')`, включая неистёкшие.

2. **`reminder_outbox`**:
   ```sql
   DELETE FROM reminder_outbox
   WHERE id IN (
       SELECT id FROM reminder_outbox
       WHERE COALESCE(updated_at, next_attempt_at) <= :threshold_epoch
         AND status IN ('sent', 'skipped', 'failed')
         AND (kind NOT IN ('list', 'birthday') OR event_date < :today_utc)
       ORDER BY id LIMIT :batch_size
   )
   ```
   - Миграция `add_reminder_outbox_updated_at.py` (и последующая пересборка таблицы в `unify_user_keys_and_cascades.py`) уже добавила `updated_at INTEGER` (nullable) и индекс `idx_reminder_outbox_status_updated ON reminder_outbox(status, updated_at)`.
   - Однако обёртка `COALESCE(updated_at, next_attempt_at) <= :threshold_epoch` блокирует использование `updated_at` как range-предиката в `idx_reminder_outbox_status_updated`: планировщик SQLite может использовать индекс только по равенству `status = ?`, перебирая все удержанные терминальные строки.

### 2. Схема и миграции (`wishenka/wishlists/alembic/versions/`)

- В проекте нет отдельных SQLAlchemy ORM-моделей для `notification_outbox` / `reminder_outbox` (`models.py` / `schema.py` отсутствуют); DDL полностью управляется сырыми SQL-миграциями Alembic.
- Текущая голова (head) цепочки миграций: `add_view_history_recorded_seq` (`down_revision = "purge_legacy_non_member_view_history"`).
- `notification_outbox.updated_at` уже объявлена как `TEXT NOT NULL`.
- `reminder_outbox.updated_at` объявлена как `INTEGER` (nullable), с первичным backfill в `add_reminder_outbox_updated_at.py`: `SET updated_at = COALESCE(claimed_at, next_attempt_at) WHERE updated_at IS NULL`.

### 3. Аудит всех источников записи в `notification_outbox` и `reminder_outbox`

- **Production writers (`wishenka/`)**:
  - `wishenka/notices/scheduler.py`: оба `INSERT OR IGNORE INTO reminder_outbox` (строки 88, 144) явно задают `updated_at = :now`.
  - `wishenka/notices/events.py`: `INSERT OR IGNORE INTO reminder_outbox` (строка 79) явно задаёт `updated_at = :now`.
  - `wishenka/notices/reminders.py`: все `UPDATE reminder_outbox` (`claim_reminder` строки 266, 295, 330, 343, 352; `settle_reminder` строка 447) обновляют `updated_at`.
  - `wishenka/notices/operator.py`: `resolve()` для `reminder` добавляет `,updated_at=:now`.
  - `wishenka/notices/store.py`: все `UPDATE notification_outbox` обновляют `updated_at`.
  - `wishenka/wishlists/store.py`:
    - строка 1091 (`INSERT INTO notification_outbox`): задаёт `created_at` и `updated_at`.
    - строки 1678 и 1686 (`UPDATE notification_outbox SET status='skipped'...` и `UPDATE reminder_outbox SET status='skipped'...` при подавлении уведомлений после завершения обещания): не обновляют `updated_at` (при этом у существующей строки `updated_at` уже заполнен при `INSERT`, но обновление `updated_at` при переходе в терминальный статус `'skipped'` корректно фиксирует момент начала окна хранения).
- **Test fixtures (`tests/`)**:
  - Ряд тестов вставляет строки напрямую через `INSERT INTO reminder_outbox` без `updated_at`: `tests/test_wishenka_183_repro.py` (строки 108–140 и 228–242 с явным `NULL`), `tests/test_wishenka_219_fence.py`, `tests/test_wishenka_181_observability.py`, `tests/test_wishenka_34_preferences.py`, `tests/test_wishenka_60_repro.py`, `tests/test_notice_wishlist_events.py`, `tests/test_notice_retention.py`, `tests/test_account_deletion.py`, `tests/test_i18n_unit.py`, `tests/test_wishenka_181_repro.py`, `tests/test_wishenka_34_repro.py`.

### 4. Проверка планов выполнения SQLite (`EXPLAIN QUERY PLAN`, SQLite 3.46.1)

Эксперимент на SQLite 3.46.1 показал:
- `notification_outbox` с индексом `idx_notification_outbox_status_updated(status, updated_at)` и условием `updated_at <= :threshold AND status IN ('sent', 'skipped', 'failed')`:
  ```
  SEARCH notification_outbox USING COVERING INDEX idx_notification_outbox_status_updated (status=? AND updated_at<?)
  ```
  (индекс является покрывающим, так как `id` — `INTEGER PRIMARY KEY` / rowid).
- `reminder_outbox` с существующим индексом `idx_reminder_outbox_status_updated(status, updated_at)` и прямым условием `updated_at <= :threshold_epoch AND status IN ('sent', 'skipped', 'failed')`:
  ```
  SEARCH reminder_outbox USING INDEX idx_reminder_outbox_status_updated (status=? AND updated_at<?)
  ```

## Implementation Plan

1. **Миграция Alembic (`wishenka/wishlists/alembic/versions/add_outbox_retention_indexes.py`, `down_revision = "add_view_history_recorded_seq"`, `ROLLBACK_POLICY = "reversible"`):**
   - `upgrade()`:
     - `CREATE INDEX IF NOT EXISTS idx_notification_outbox_status_updated ON notification_outbox(status, updated_at)`
     - Backfill любых оставшихся строк `reminder_outbox` с `updated_at IS NULL`:
       `UPDATE reminder_outbox SET updated_at = COALESCE(claimed_at, next_attempt_at) WHERE updated_at IS NULL`
   - `downgrade()`:
     - `DROP INDEX IF EXISTS idx_notification_outbox_status_updated`
2. **Оптимизация запроса очистки (`wishenka/notices/store.py`):**
   - В `NoticeStore._purge_batch` заменить `COALESCE(updated_at, next_attempt_at) <= :threshold_epoch` на `updated_at <= :threshold_epoch`.
3. **Согласованность `updated_at` в production и тестах:**
   - В `wishenka/wishlists/store.py` (строки 1678, 1686) при переводе строк `notification_outbox` и `reminder_outbox` в `status = 'skipped'` обновлять `updated_at` (ISO UTC для `notification_outbox`, epoch seconds для `reminder_outbox`).
   - В тестах очистки (`tests/test_wishenka_183_repro.py` и релевантных фикстурах прямого `INSERT INTO reminder_outbox` для терминальных/очищаемых строк) указывать `updated_at` явно и обновить сценарий `test_purge_finished_uses_updated_at_instead_of_next_attempt_at` (убрать ветку с `updated_at = NULL` после отказа от `COALESCE`, сохранив проверку приоритета `updated_at` над `next_attempt_at`).
4. **Проверка:**
   - Интеграционные и repro-тесты очистки + проверка `EXPLAIN QUERY PLAN` + полный `make check`.

**Mandatory — Failing Repro (next Step 3):**
- **Файл:** `tests/test_wishenka_257_repro.py` (с модульным `pytestmark = pytest.mark.timeout(30)` по требованиям `do-testing`).
- **Что проверяет red-тест (до внесения изменений):**
  1. `test_notification_outbox_purge_uses_status_updated_index`: открывает БД через `open_store(db)`, выполняет `EXPLAIN QUERY PLAN` для точного подзапроса `SELECT id FROM notification_outbox WHERE updated_at <= ? AND status IN ('sent', 'skipped', 'failed') ORDER BY id LIMIT ?` и проверяет наличие `USING COVERING INDEX idx_notification_outbox_status_updated` (или `USING INDEX idx_notification_outbox_status_updated` с `updated_at<?`). На текущей схеме падает, так как индекса нет и используется `idx_notice_outbox_due` / scan без `updated_at<?`.
  2. `test_reminder_outbox_purge_uses_status_updated_range_seek`: проверяет `EXPLAIN QUERY PLAN` для запроса очистки `reminder_outbox` (или инспектирует SQL `NoticeStore._purge_batch` / фактический план с `idx_reminder_outbox_status_updated`), утверждая использование range-условия `updated_at<?` по `idx_reminder_outbox_status_updated` без `COALESCE(updated_at, next_attempt_at)`. На текущей реализации падает, так как `COALESCE` не даёт range-seek по `updated_at`.
  3. `test_purge_finished_drains_expired_rows_with_indexed_queries`: функциональная проверка батчевой очистки на обеих очередях при наличии большого числа удержанных (неистёкших) терминальных записей и защищённых будущих `list`/`birthday` напоминаний (без внешних зависимостей, полностью in-process SQLite).
- **Последовательность:** исследование (выполнено) → red-тест в Step 3 (фиксируем падение обоих план-тестов) → реализация миграции, `_purge_batch` и согласованности `updated_at` в Step 4 до зелёного состояния.

## Architecture

### Схема взаимодействия компонентов

```mermaid
flowchart LR
    Cleanup["wishenka/wishlists/cleanup.py"] -->|calls| Purge["NoticeStore.purge_finished / _purge_batch"]
    Purge -->|"DELETE ... status IN (...) AND updated_at <= :threshold"| NotifTable[("notification_outbox")]
    Purge -->|"DELETE ... status IN (...) AND updated_at <= :threshold_epoch"| RemTable[("reminder_outbox")]
    NotifIdx["idx_notification_outbox_status_updated(status, updated_at)"] -.->|covering index seek| NotifTable
    RemIdx["idx_reminder_outbox_status_updated(status, updated_at)"] -.->|index range seek| RemTable
    Writers["Writers (scheduler, events, reminders, operator, wishlists.store)"] -->|"always stamp updated_at"| RemTable
    Writers -->|"always stamp updated_at"| NotifTable
    Alembic["Alembic: add_outbox_retention_indexes"] -->|creates index & backfills NULLs| NotifIdx
```

### Модули и ответственности

1. **Alembic Migration (`wishenka/wishlists/alembic/versions/add_outbox_retention_indexes.py`)**
   - Создаёт композитный индекс `idx_notification_outbox_status_updated` на `notification_outbox(status, updated_at)`.
   - Выполняет идемпотентный backfill `reminder_outbox.updated_at = COALESCE(claimed_at, next_attempt_at)` для всех строк, где `updated_at IS NULL`.
   - Обеспечивает обратимый `downgrade()` (удаление `idx_notification_outbox_status_updated`).
2. **Outbox Retention Purge (`wishenka/notices/store.py` — `NoticeStore._purge_batch`)**
   - Использует прямой предикат `updated_at <= :threshold_epoch` для `reminder_outbox` и `updated_at <= :threshold` для `notification_outbox`.
   - Сохраняет все инварианты: батчевое удаление (`ORDER BY id LIMIT :batch_size`), фильтр терминальных статусов `('sent', 'skipped', 'failed')`, защиту активных `list` / `birthday` напоминаний (`event_date < :today_utc`).
3. **Outbox Writers (`wishenka/wishlists/store.py`, `wishenka/notices/*`)**
   - Гарантируют заполнение `updated_at` при создании и при любом переходе в терминальный статус (включая подавление в `wishenka/wishlists/store.py` при завершении обещания).

### Выбор архитектурного паттерна и обоснование альтернатив

Для устранения `COALESCE(updated_at, next_attempt_at)` в `reminder_outbox` рассмотрены два варианта:

1. **Вариант 1 (Выбран): Прямой предикат `updated_at <= :threshold_epoch` + существующий индекс `idx_reminder_outbox_status_updated(status, updated_at)` + backfill + консистентные writers/фикстуры.**
   - *Преимущества:* переиспользует уже существующий индекс `idx_reminder_outbox_status_updated` без дублирования индексов и лишней нагрузки на запись; запрос становится простым и прозрачным; исключается причина техдолга (`WISHENKA-183`), а не маскируется.
   - *Условие корректности:* все production writers уже пишут `updated_at` (за исключением одного `UPDATE` на уже существующей строке в `wishenka/wishlists/store.py`, который также будет обновлён), а Alembic-миграция дозаполнит исторические `NULL`. В тестовых фикстурах для сценариев очистки `updated_at` задаётся явно.
2. **Вариант 2 (Отклонён): Выраженный индекс `ON reminder_outbox(status, COALESCE(updated_at, next_attempt_at))` при сохранении `COALESCE` в запросе.**
   - *Причина отказа:* оставляет существующий `idx_reminder_outbox_status_updated(status, updated_at)` неиспользуемым (либо требует его удаления и замены), усложняет DDL выраженным индексом и не устраняет `COALESCE` из SQL-запроса (явное требование `FR-2`).

### Интерфейсы и контракты

- Публичный Python API `NoticeStore.purge_finished(threshold, *, now=None, batch_size=DEFAULT_PURGE_BATCH_SIZE) -> int` и внутренний `NoticeStore._purge_batch(...) -> tuple[int, int]` **не меняют сигнатуру**.
- Индексный контракт:
  - `notification_outbox`: индекс `idx_notification_outbox_status_updated(status, updated_at)`.
  - `reminder_outbox`: существующий индекс `idx_reminder_outbox_status_updated(status, updated_at)`.
  - Оба подзапроса в `_purge_batch` используют индексный поиск по `(status=? AND updated_at<?)`.

## Q&A

- **Вопрос:** Нужно ли менять `reminder_outbox.updated_at` на `NOT NULL` через пересборку таблицы в Alembic?
  **Ответ:** Нет. Пересборка таблицы в SQLite с внешними ключами (`PRAGMA foreign_keys`) избыточно рискованна для этой задачи. Достаточно backfill `WHERE updated_at IS NULL` в миграции и гарантии заполнения `updated_at` во всех writers.
- **Вопрос:** Что будет с тестом `test_purge_finished_uses_updated_at_instead_of_next_attempt_at` в `tests/test_wishenka_183_repro.py`?
  **Ответ:** В Step 4 кейсы `rem:null-old` / `rem:null-fresh` (проверявшие старый `COALESCE`-фолбэк) будут скорректированы под новый контракт (прямой `updated_at`), а проверка приоритета `updated_at` над `next_attempt_at` сохранится полностью.
