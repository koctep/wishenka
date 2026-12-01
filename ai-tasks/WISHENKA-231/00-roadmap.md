# Roadmap: WISHENKA-231

## Task Metadata

- **Implementation language**: Python

## Step Status

- [x] **STEP 1: Requirements Gathering and Documentation**
  - `ai-tasks/WISHENKA-231/10-requirements.md`
  - Утверждения из Jira и техдолга WISHENKA-92 проверены по коду, расхождения записаны в
    `10-requirements.md`
- [x] **STEP 2: High-Level Architecture Design**
  - `ai-tasks/WISHENKA-231/20-architecture.md`
  - Выбран планировщик ступенчатых попыток с общим бюджетом (`wishenka/items/dialer.py`);
    виртуальные часы для тестов проверены прототипом
- [x] **STEP 3: Failing Repro Test**
  - Красный тест: `tests/test_ssrf_connect_budget.py` (виртуальные часы, без сети)
  - На текущем коде 3 падения по утверждению о времени: 4 и 10 зависших адресов - 8,0 и 20,0 с;
    зависший и рабочий - 2,4 с (бюджет 2,0 с)
- [x] **STEP 4: Development**
  - [x] Планировщик `wishenka/items/dialer.py`: общий бюджет, ступенчатые попытки (0,25 с, не
    более 4), очистка попыток и лишних потоков
  - [x] `SSRFSafeNetworkBackend.connect_tcp` использует планировщик; событие
    `ssrf_all_pinned_connects_failed` получило `budget_exhausted`
  - [x] Замечание ревью: попытка, отменившая сама себя, считается непредвиденной ошибкой и
    выходит как `RuntimeError`, а не `CancelledError`
  - [x] Тесты `tests/test_ssrf_connect_race.py` (37); красные тесты шага 3 зеленые
  - [x] `make analyze` чисто; `make test`: 3099 passed, 2 skipped, 2 failed (известные
    `reminder_outbox`, WISHENKA-372)
- [x] **STEP 5: Code Cleanup**
  - `ai-tasks/WISHENKA-231/40-code-cleanup.md`
  - `make analyze` чисто; поправлены только тесты (docstring, лишний параметр)
  - `make test`: 3098 passed, 2 skipped, 3 failed (2 известных `reminder_outbox`,
    WISHENKA-372; 1 нестабильный браузерный, при повторе прошел)
- [x] **STEP 6: Observability**
  - `ai-tasks/WISHENKA-231/50-observability.md`
  - Событий шага 4 достаточно; код и тесты не менялись, метрики не применимы
  - Тесты подключения SSRF: 53 passed; `make analyze` чисто
- [x] **STEP 7: Technical Debt Analysis**
  - `ai-tasks/WISHENKA-231/60-tech-debt.md`
  - Блокеров нет; предложена одна задача `MEDIUM` (адреса за четырьмя зависшими, чередование
    IPv6/IPv4), заведена как WISHENKA-402; остальное принято
  - Новые тесты подключения: 40 passed; код не менялся; ждет приемки
- [x] **STEP 8: Dev Docs**
  - `doc/dev/items.md`: `connect_tcp`, планировщик `dialer.py`, общий бюджет, ограничения,
    события журнала, тайм-ауты, новые тесты; обновлены 43 якоря на строки `ssrf.py`
  - Код и тесты не менялись; ждет приемки
- [x] **COMMIT: Commit Changes**

## Status Legend

- `[ ]` — step not started
- `[/]` — step in progress
- `[x]` — step completed and accepted (acceptance gate passed)

See the `td-roadmap` skill for who writes which mark and when.

## Artifacts

### STEP 1: Requirements

- `ai-tasks/WISHENKA-231/10-requirements.md`

### STEP 2: Architecture

- `ai-tasks/WISHENKA-231/20-architecture.md`

### STEP 3: Failing Repro

- Automated red test(s) under `tests/` (or N/A note in roadmap)

### STEP 4: Development

- Source code
- Tests
- Documentation updates

### STEP 5: Code Cleanup

- `ai-tasks/WISHENKA-231/40-code-cleanup.md`

### STEP 6: Observability

- `ai-tasks/WISHENKA-231/50-observability.md`

### STEP 7: Technical Debt

- `ai-tasks/WISHENKA-231/60-tech-debt.md`

### STEP 8: Dev Docs

- `doc/dev/`

### COMMIT

- No artifact recorded here beyond the `[x]` mark above. Branch name and commit hash are reported
  in chat only, never written to this file.
