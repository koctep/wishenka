# Roadmap: WISHENKA-279

## Task Metadata

- **Implementation language**: Python

## Step Status

- [x] **STEP 1: Requirements Gathering and Documentation**
  - `ai-tasks/WISHENKA-279/10-requirements.md`
  - Пункт 3 из Jira (защита от отмены лидера) включён в объём: дефект подтверждён
    воспроизведением на текущем коде
- [x] **STEP 2: High-Level Architecture Design**
  - `ai-tasks/WISHENKA-279/20-architecture.md`
  - Общая проверка в отдельной задаче со счётчиком ожидающих; изменения только в
    `wishenka/items/ssrf.py`; схема проверена прототипом вне репозитория
- [x] **STEP 3: Failing Repro Test**
  - Красные тесты: `tests/test_dns_cache.py`, класс `TestSharedCheckLeaderCancellation`
    (AC-5 с отменой лидера, AC-8 — AC-11, AC-12 «сначала лидер», AC-13)
  - На текущем коде 9 failed, 6 passed: ожидающие, которых никто не отменял, получают
    `CancelledError`; падения по утверждению, не по тайм-ауту; production-код не менялся
- [x] **STEP 4: Development**
  - [x] Итерация 1: в `wishenka/items/ssrf.py` общий `Future` заменён общей задачей со
    счётчиком ожидающих (`_Flight`, `_run_shared_resolution`, `_join_flight`,
    `_on_flight_done`); красные тесты Step 3 зелёные
  - [x] Итерация 2: добавлены тесты AC-1 — AC-7, AC-14 — AC-17, получение исключения при отмене
    всех до пробуждения и наследование контекста приватного лидера; чувствительность проверена
    временными мутациями (код восстановлен)
- [x] **STEP 5: Code Cleanup**
  - `ai-tasks/WISHENKA-279/40-code-cleanup.md`
  - Код и тесты не менялись; `make analyze` без замечаний; `make test`: 3123 passed, 2 skipped,
    2 failed (известные `reminder_outbox`, WISHENKA-372)
- [x] **STEP 6: Observability**
  - `ai-tasks/WISHENKA-279/50-observability.md`
  - Логи и метрики не добавлялись, production-код не менялся; событие прекращения проверки не
    вводится (запись из `_join_flight` обошла бы фильтр приватности по контексту создателя)
  - По замечанию ревью добавлен тест
    `TestSharedCheckLogPrivacy::test_public_leader_logs_ssrf_block_once_for_all_waiters` в
    `tests/test_dns_cache.py` (чувствительность проверена временной мутацией, код восстановлен);
    уточнено описание диагностики на уровне `DEBUG`
  - `tests/test_dns_cache.py` и `tests/test_ssrf_and_response_limits.py`: 69 passed
  - `make analyze` без замечаний; `make test`: 3124 passed, 2 skipped, 2 failed (известные
    `reminder_outbox`, WISHENKA-372)
- [x] **STEP 7: Technical Debt Analysis**
  - `ai-tasks/WISHENKA-279/60-tech-debt.md`
  - Блокеров по коду и тестам не найдено; предложена одна задача `LOW` (тесты), не заведена
  - Приватность журнала: поведение предварительно принято оркестратором, ожидает решения
    пользователя
- [x] **STEP 8: Dev Docs**
  - `doc/dev/items.md`: описание single-flight заменено на общую задачу со счётчиком ожидающих
    (отмена, приватность журнала, ограничения, WISHENKA-403); поправлено событие `dns_cache_miss`
  - Все 43 ссылки на строки `ssrf.py` в `doc/` пересчитаны скриптом за один проход
  - Приватность журнала описана как ожидающая решения пользователя; код и тесты не менялись
- [x] **COMMIT: Commit Changes**

## Status Legend

- `[ ]` — step not started
- `[/]` — step in progress
- `[x]` — step completed and accepted (acceptance gate passed)

See the `td-roadmap` skill for who writes which mark and when.

## Artifacts

### STEP 1: Requirements

- `ai-tasks/WISHENKA-279/10-requirements.md`

### STEP 2: Architecture

- `ai-tasks/WISHENKA-279/20-architecture.md`

### STEP 3: Failing Repro

- Automated red test(s) under `tests/` (or N/A note in roadmap)

### STEP 4: Development

- Source code
- Tests
- Documentation updates

### STEP 5: Code Cleanup

- `ai-tasks/WISHENKA-279/40-code-cleanup.md`

### STEP 6: Observability

- `ai-tasks/WISHENKA-279/50-observability.md`

### STEP 7: Technical Debt

- `ai-tasks/WISHENKA-279/60-tech-debt.md`

### STEP 8: Dev Docs

- `doc/dev/`

### COMMIT

- No artifact recorded here beyond the `[x]` mark above. Branch name and commit hash are reported
  in chat only, never written to this file.
