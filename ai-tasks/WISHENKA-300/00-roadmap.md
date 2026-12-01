# Roadmap: WISHENKA-300

## Task Metadata

- **Implementation language**: JavaScript (тесты на Python)

## Step Status

- [x] **STEP 1: Requirements Gathering and Documentation**
  - `ai-tasks/WISHENKA-300/10-requirements.md`
  - Утверждения из Jira проверены по коду, уточнения записаны в `10-requirements.md`
  - Базовый прогон `tests/test_personal_settings_browser.py` до изменений: 39 passed
    (один прогон, `-n 0`)
- [x] **STEP 2: High-Level Architecture Design**
  - `ai-tasks/WISHENKA-300/20-architecture.md`
  - Один файл `settings.js`: функции по секциям и общая `createChange`; подключение не меняется
  - Шаг 3: предложено `N/A — no behavioral change`; характеризационные тесты (DoD 6) пишутся
    первой итерацией шага 4
- [x] **STEP 3: Failing Repro Test**
  - [x] N/A — no behavioral change (rationale reviewed with Step 2)
- [x] **STEP 4: Development**
  - [x] Итерация 1: `tests/test_settings_characterization_browser.py` (112 тестов, 20 сценариев)
  - [x] Базовый прогон на неизмененном `settings.js` (`b6348fb`, до первой правки кода):
    новый модуль 112 passed (три прогона `-n 4` и один `-n 0`); настройки, CSP и статика
    (4 модуля из DoD 4, 5) 93 passed; sha256 тестового модуля
    `669cdeb8081057f6ea84c30a27d031e61b15a5c655ef7c79182cdfbba57ce09f`
  - [x] Итерация 2: `wishenka/web/static/settings.js` разделен на секции по `20-architecture.md`
    (`createUi`, `createChange`, `singleFlight`, `createNotificationLink`, `init*`); тела
    обработчиков удаления перенесены без правок; запасные тексты не менялись (WISHENKA-392)
  - [x] После переработки: тот же тестовый модуль (sha256 совпадает) 112 passed (три прогона
    `-n 4` и один `-n 0`); 4 модуля настроек, CSP и статики 93 passed; `node --check` и
    `make analyze` без замечаний
  - [x] Проверка чувствительности: 5 временных дефектов (без повторного включения кнопок даты
    и языка, повтор отправляет изменение, нет очереди, повтор очищает сообщение) пойманы тестами;
    файл восстановлен
  - [x] `make test` (через `td-log`): 3059 passed, 2 skipped, 2 failed. Оба отказа известны
    (`reminder_outbox`, WISHENKA-372):
    `test_wishenka_60_repro.py::test_purge_finished_cleans_terminal_reminder_outbox_rows`,
    `test_wishenka_181_observability.py::test_retention_purge_and_cleanup_cycle_structured_logging`.
    Нестабильные WISHENKA-391/395/396 в этом прогоне не проявились
- [x] **STEP 5: Code Cleanup**
  - `ai-tasks/WISHENKA-300/40-code-cleanup.md`
  - Код и тесты не менялись; `make analyze` и `node --check` без замечаний
  - `make test` (через `td-log`): 3059 passed, 2 skipped, 2 failed (известные, WISHENKA-372)
- [x] **STEP 6: Observability**
  - `ai-tasks/WISHENKA-300/50-observability.md`
  - Журналы и метрики не добавлены (поведение не меняется), код не менялся; существующие
    серверные записи описаны в артефакте
  - `tests/test_personal_settings_observability.py` и `tests/test_observability.py`: 6 passed
- [x] **STEP 7: Technical Debt Analysis**
  - `ai-tasks/WISHENKA-300/60-tech-debt.md`
  - Блокеров нет; один кандидат на новый тикет (потеря повтора в общей области сообщений),
    дополнения для WISHENKA-299 и WISHENKA-315, остальное принято
  - Характеризационный модуль: 112 passed (`-n 0` 45,8 с, `-n 4` 32,8 с); два отказа
    WISHENKA-372 воспроизведены отдельным прогоном
- [x] **STEP 8: Dev Docs**
  - `doc/dev/miniapp.md`: устройство `settings.js` по секциям, `createChange`, блокировки,
    поведение повтора и его потеря в общих областях сообщений (WISHENKA-401), список тестов
  - `doc/dev/testing.md`: модуль `tests/test_settings_characterization_browser.py`
- [x] **COMMIT: Commit Changes**

## Status Legend

- `[ ]` — step not started
- `[/]` — step in progress
- `[x]` — step completed and accepted (acceptance gate passed)

See the `td-roadmap` skill for who writes which mark and when.

## Artifacts

### STEP 1: Requirements

- `ai-tasks/WISHENKA-300/10-requirements.md`

### STEP 2: Architecture

- `ai-tasks/WISHENKA-300/20-architecture.md`

### STEP 3: Failing Repro

- Automated red test(s) under `tests/` (or N/A note in roadmap)

### STEP 4: Development

- Source code
- Tests
- Documentation updates

### STEP 5: Code Cleanup

- `ai-tasks/WISHENKA-300/40-code-cleanup.md`

### STEP 6: Observability

- `ai-tasks/WISHENKA-300/50-observability.md`

### STEP 7: Technical Debt

- `ai-tasks/WISHENKA-300/60-tech-debt.md`

### STEP 8: Dev Docs

- `doc/dev/`

### COMMIT

- No artifact recorded here beyond the `[x]` mark above. Branch name and commit hash are reported
  in chat only, never written to this file.
